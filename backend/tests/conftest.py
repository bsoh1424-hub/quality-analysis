"""회귀 테스트 공통 설정 (Phase 8).

- FastAPI TestClient로 인프로세스 호출한다 (서버를 따로 띄울 필요 없음).
- DB는 라이브 mes_quality(MariaDB)를 읽기만 한다. MES_DB_HOST 환경변수
  (기본 localhost; VM에서는 ::1)로 연결한다.
- JWT는 앱과 같은 방식(시크릿 문자열 SHA-256 -> HS256 키)으로 직접 만든다.
"""
import hashlib
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient

# backend/app.py가 `from backend import cause`로 import하므로
# 프로젝트 루트(mes-quality-dashboard)를 sys.path에 넣는다.
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.app import app  # noqa: E402

SECRET = os.environ.get(
    "JWT_SECRET", "dev-secret-change-me-in-production-0123456789abcdef")
KEY = hashlib.sha256(SECRET.encode("utf-8")).digest()


def make_token(role: str) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": f"test-{role.lower()}", "role": role,
         "exp": now + timedelta(hours=1), "iat": now},
        KEY, algorithm="HS256")


@pytest.fixture(scope="session")
def client():
    return TestClient(app)


@pytest.fixture(scope="session")
def admin_headers():
    return {"Authorization": f"Bearer {make_token('ADMIN')}"}


@pytest.fixture(scope="session")
def operator_headers():
    return {"Authorization": f"Bearer {make_token('OPERATOR')}"}


@pytest.fixture(scope="session")
def viewer_headers():
    return {"Authorization": f"Bearer {make_token('VIEWER')}"}
