#!/bin/bash
# VM 교체 후 환경 복구 스크립트 (~/workspace만 남으므로 이 파일이 유일한 생존자).
# 배포 때마다 VM이 바뀌면 apt 설치물(JDK·MariaDB), Gradle 프록시 설정,
# MariaDB 데이터(/var/lib/mysql)가 전부 사라진다. 이 스크립트 한 번이면 복구된다.
# 사용법: bash scripts/vm-recover.sh
set -e

echo "== 0. apt 미러를 빠른 곳으로 (azure 미러가 너무 느림, 2026-11-11) =="
# azure.archive.ubuntu.com 미러는 apt-get update가 13분 넘게 걸릴 정도로 느리다.
# archive.ubuntu.com으로 바꾸고, 느린 추가 소스(nodesource·github-cli)를 끄고
# 번역 파일 다운로드를 끄면 update가 10초 안팎으로 끝난다.
sudo sed -i 's/azure\.archive\.ubuntu\.com/archive.ubuntu.com/g' /etc/apt/sources.list.d/ubuntu.sources 2>/dev/null || true
sudo sed -i 's| http://mirror.cogentco.com/pub/linux/ubuntu||g' /etc/apt/sources.list.d/ubuntu.sources 2>/dev/null || true
sudo mv /etc/apt/sources.list.d/nodesource.sources /etc/apt/sources.list.d/nodesource.sources.disabled 2>/dev/null || true
sudo mv /etc/apt/sources.list.d/github-cli.sources /etc/apt/sources.list.d/github-cli.sources.disabled 2>/dev/null || true
echo 'Acquire::Languages "none";' | sudo tee /etc/apt/apt.conf.d/99no-translations > /dev/null

echo "== 1. 패키지 설치 (이미 있으면 건너뜀) =="
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq openjdk-21-jdk mariadb-server zstd
# Maven은 2026-11-06에 Gradle로 바꿔서 더 이상 설치하지 않는다.
# Gradle 본체는 ~/workspace/tools/gradle-9.7.1에 있어서 VM 교체에도 남는다.

# Java 신뢰 저장소가 비어 있으면 Gradle이 TLS를 못 연다
# (trustAnchors must be non-empty). cacerts를 반드시 재생성한다.
sudo update-ca-certificates -f > /dev/null 2>&1 || true

echo "== 2. Gradle 프록시 설정 (/root/.gradle/gradle.properties) =="
sudo mkdir -p /root/.gradle
sudo tee /root/.gradle/gradle.properties > /dev/null <<'EOF'
# VM에서 Gradle이 밖으로 나갈 때 쓰는 프록시. 프록시는 무인증이라 토큰을 적지 않는다.
# 사용자의 PC에서는 이 파일이 필요 없다.
systemProp.http.proxyHost=hatch-egress-proxy
systemProp.http.proxyPort=3128
systemProp.http.nonProxyHosts=localhost|127.0.0.1|::1|[::1]
systemProp.https.proxyHost=hatch-egress-proxy
systemProp.https.proxyPort=3128
systemProp.https.nonProxyHosts=localhost|127.0.0.1|::1|[::1]
EOF

echo "== 3. MariaDB bind-address를 :: 로 (Java는 IPv4 루프백이 안 됨) =="
sudo sed -i 's/^bind-address\s*= 127.0.0.1/bind-address            = ::/' /etc/mysql/mariadb.conf.d/50-server.cnf
# restart로 해야 한다: apt 설치 때 MariaDB가 이미 떠 있으면 start는
# 아무것도 안 해서 옛 설정(127.0.0.1 바인딩) 그대로 남는다.
# 그 상태면 Java(Spring)가 ::1로 접속을 못 해 기동이 실패한다 (2026-11-06 겪음).
sudo service mariadb restart
sleep 3

echo "== 4. mes_auth DB + mes 계정 생성 =="
sudo mariadb -e "CREATE DATABASE IF NOT EXISTS mes_auth CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci; CREATE USER IF NOT EXISTS 'mes'@'%' IDENTIFIED BY '1234'; CREATE USER IF NOT EXISTS 'mes'@'localhost' IDENTIFIED BY '1234'; GRANT ALL PRIVILEGES ON mes_auth.* TO 'mes'@'%'; GRANT ALL PRIVILEGES ON mes_auth.* TO 'mes'@'localhost'; FLUSH PRIVILEGES;"

echo "== 5. mes_quality DB 생성 + 덤프 복원 (Phase 6, 분석 DB도 MariaDB) =="
# 덤프(mes_quality_v12.sql)는 ~/workspace에 있어서 VM 교체에도 남는다.
# v9 덤프(mes_quality.sql)·v10 덤프(mes_quality_v10.sql)·v11 덤프(mes_quality_v11.sql)는 백업으로 남겨둔다.
# mes_auth는 Spring 기동 시 테이블·시드 계정을 자동 생성하니 덤프 복원이 필요 없다.
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
sudo mariadb -e "CREATE DATABASE IF NOT EXISTS mes_quality CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci; GRANT ALL PRIVILEGES ON mes_quality.* TO 'mes'@'%'; GRANT ALL PRIVILEGES ON mes_quality.* TO 'mes'@'localhost'; FLUSH PRIVILEGES;"
mysql -u mes -p1234 mes_quality < "$SCRIPT_DIR/../mes_quality_v12.sql"
sudo mariadb -e "SELECT COUNT(*) AS mes_quality_lots FROM mes_quality.lots;"

echo "== 5b. mes_quality_v14 DB 생성 + 덤프 복원 (v14 서빙, 2026-11-15) =="
# v14가 현행 서빙 DB다 (FastAPI 기본값 MES_DB_NAME=mes_quality_v14).
# v13(mes_quality)은 롤백용으로 함께 복원한다.
sudo mariadb -e "CREATE DATABASE IF NOT EXISTS mes_quality_v14 CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci; GRANT ALL PRIVILEGES ON mes_quality_v14.* TO 'mes'@'%'; GRANT ALL PRIVILEGES ON mes_quality_v14.* TO 'mes'@'localhost'; FLUSH PRIVILEGES;"
mysql -u mes -p1234 mes_quality_v14 < "$SCRIPT_DIR/../mes_quality_v14.sql"
sudo mariadb -e "SELECT COUNT(*) AS mes_quality_v14_lots FROM mes_quality_v14.lots;"

echo "== 6. Ollama 설치 + 모델 받기 (RAG용, 2026-11-11 추가) =="
# Ollama 바이너리(/usr/local/bin)는 VM 교체 시 날아간다. 모델은 ~/.ollama에
# 있어 홈이 유지되니까 살아남는다 — pull은 매니페스트만 받아 블롭을
# 재사용한다 (빠름). 인덱스(data/rag_index.json)는 ~/workspace(저장소)에
# 있어서 안 날아가고, 임베딩을 다시 할 필요는 없다.
# PC에는 사용자가 이미 Ollama를 깔아둠 — 이 단계는 VM 복구용이다.
if ! command -v ollama > /dev/null 2>&1; then
  echo "Ollama 설치 중..."
  # 프록시: 셸에 이미 있으면 그대로 쓰고, 없으면 무인증 프록시를 쓴다.
  # (pull도 프록시가 필요하니 설치 뒤에 unset하지 않는다.)
  export http_proxy="${http_proxy:-http://hatch-egress-proxy:3128}"
  export https_proxy="${https_proxy:-http://hatch-egress-proxy:3128}"
  curl -fsSL https://ollama.com/install.sh | sudo sh
else
  echo "Ollama 이미 설치됨 — 건너뜀"
fi
# 설치 스크립트가 띄우는 시스템 ollama 서비스는 프록시 환경변수 없이
# 돌아서 pull이 TLS 에러로 실패하고, 모델 디렉토리도 /usr/share/ollama
# (빈 디렉토리)를 본다. 그래서 시스템 서비스를 먼저 끄고, 프록시가 있는
# 셸에서 ollama serve를 직접 띄운다 (2026-11-11 6번째 문서 작업 때 확인).
sudo systemctl stop ollama 2>/dev/null || true
# Ollama 서버를 백그라운드로 띄운다. 이미 떠 있으면 건너뛴다.
# (pull은 서버가 떠 있어야 되니까 서버를 먼저 띄운다.)
if ! curl -s -m 3 http://127.0.0.1:11434/api/tags > /dev/null 2>&1; then
  echo "Ollama 서버 시작 중..."
  nohup ollama serve > /tmp/ollama.log 2>&1 &
  for i in 1 2 3 4 5 6; do
    curl -s -m 3 http://127.0.0.1:11434/api/tags > /dev/null 2>&1 && break
    sleep 2
  done
fi
# 모델 받기. 이미 받아둔 모델이면 ollama pull이 알아서 건너뛴다.
ollama pull exaone3.5:2.4b
ollama pull bge-m3
ollama list || echo "경고: Ollama 서버가 안 떴다. /tmp/ollama.log를 확인하고 'ollama serve'를 다시 띄울 것."

echo "== 복구 완료 =="
java -version 2>&1 | head -1
mariadb --version
echo "다음: Spring 재빌드 후 서버 4개를 띄울 것 (아래 참고)."
echo "  Spring 빌드 (VM에서만 필요): export JAVA_TOOL_OPTIONS='-Djava.net.preferIPv6Addresses=true' && ./gradlew clean build"
echo "  FastAPI: 8000(127.0.0.1, 브라우저용) + 8001([::], Spring용)"
echo "  Spring: DB_URL='jdbc:mariadb://[::1]:3306/mes_auth' FASTAPI_BASE_URL='http://[::1]:8001' java -jar auth-service/build/libs/auth-service-0.0.1-SNAPSHOT.jar"
echo "  Next: npx next build && npx next start -p 3000  (VM에서는 next dev의 HMR이 안 돼 운영 빌드로 검증)"
