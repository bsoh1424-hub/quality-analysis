"""RAG (가벼운 방식, 벡터 DB 없음).
- 인덱스: data/rag_index.json (청크 + bge-m3 임베딩, 정규화됨).
- 검색: 하이브리드 (임베딩 의미 검색 + TF-IDF 키워드 검색, RRF 결합).
  - 임베딩: 질문을 bge-m3로 임베딩하고 numpy 코사인 유사도로 전 청크 순위.
  - 키워드: TfidfVectorizer(char_wb, 2-3그램 — 한국어 조사 대응)로 청크
    텍스트를 벡터화하고 질문과 코사인 유사도로 전 청크 순위.
  - 결합: RRF (Reciprocal Rank Fusion) 1/(60+순위) 두 순위를 합산해
    상위 k개 청크를 고른다. 정확한 용어·숫자(I(003)/I(104), NCM811 등)는
    키워드 검색이, 다르게 표현된 의미는 임베딩 검색이 잡는다.
  - score는 RRF 합을 이론 최대값(2/60)으로 나눠 0~1로 정규화한 값이다.
    embed_score·keyword_score는 각 방식의 코사인 유사도 (참고용).
- 생성: Ollama exaone3.5:2.4b, /api/chat (지시 모델이라 채팅 템플릿을
  적용하는 chat 엔드포인트를 쓴다), temperature 0.2, stream false.
- Ollama 호출은 HTTP REST (urllib). ollama 패키지는 쓰지 않는다.
- 인덱스는 파일 mtime이 바뀌면 다시 읽는다 (CLI 재구축 뒤 FastAPI
  재시작 없이 반영된다). TF-IDF도 인덱스와 함께 다시 만든다.
"""
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

ROOT = Path(__file__).resolve().parent.parent
INDEX_PATH = ROOT / "data" / "rag_index.json"
OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
EMBED_MODEL = "bge-m3"
LLM_MODEL = "exaone3.5:2.4b"
TOP_K = 3
RRF_K = 60  # RRF 상수 (easy_rag HybridSearcher와 동일)

_index = None  # 지연 로딩 캐시
_index_mtime = None
_tfidf = None  # TfidfVectorizer (인덱스와 함께 갱신)
_tfidf_mat = None  # 청크 TF-IDF 행렬 (L2 정규화됨)


class RagUnavailable(Exception):
    """인덱스 없음 또는 Ollama 연결 실패 (503으로 돌린다)."""


def _ollama_post(path, payload, timeout=180):
    url = OLLAMA_BASE_URL.rstrip("/") + path
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read().decode("utf-8")).get("error", "")
        except Exception:
            detail = ""
        raise RagUnavailable(
            f"Ollama 호출 실패 (HTTP {e.code}" + (f": {detail}" if detail else "") + ")"
        ) from e
    except urllib.error.URLError as e:
        raise RagUnavailable(
            f"Ollama에 연결할 수 없습니다 ({OLLAMA_BASE_URL}): {e}") from e


def load_index():
    """인덱스 JSON을 읽는다 (mtime이 바뀌면 다시 읽는다)."""
    global _index, _index_mtime
    if not INDEX_PATH.exists():
        raise RagUnavailable("RAG 인덱스가 없습니다 (data/rag_index.json)")
    mtime = INDEX_PATH.stat().st_mtime
    if _index is None or mtime != _index_mtime:
        _index = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
        _index_mtime = mtime
        _build_tfidf(_index)
    return _index


def _build_tfidf(index):
    """청크 텍스트로 TF-IDF를 만든다 (키워드 검색용, 인덱스 갱신 시 재구축).
    char_wb 2-3그램은 한국어 조사·어미를 나눠 잡는다 (easy_rag와 동일).
    TfidfVectorizer는 기본 L2 정규화라 행렬과의 내적이 코사인 유사도다."""
    global _tfidf, _tfidf_mat
    _tfidf = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 3))
    _tfidf_mat = _tfidf.fit_transform([c["text"] for c in index["chunks"]])


def list_documents():
    """인덱스된 문서 목록 (Ollama 호출 없음)."""
    index = load_index()
    return index["docs"]


def embed_query(question):
    """질문을 bge-m3로 임베딩하고 정규화한다 (내적=코사인 유사도)."""
    data = _ollama_post(
        "/api/embeddings", {"model": EMBED_MODEL, "prompt": question}, timeout=60)
    vec = np.array(data["embedding"], dtype=np.float64)
    norm = np.linalg.norm(vec)
    if norm > 0:
        vec = vec / norm
    return vec


def _rrf_ranks(scores):
    """점수 배열을 순위(0부터)로 바꾼다. 동점 순서는 argsort가 정한다."""
    order = np.argsort(-scores)
    ranks = np.empty(len(scores), dtype=np.int64)
    ranks[order] = np.arange(len(scores))
    return ranks


def search(question, k=TOP_K):
    """하이브리드 검색: 임베딩 순위와 키워드 순위를 RRF로 합쳐 상위 k개 청크를
    찾는다 (점수 포함). score는 RRF 합을 0~1로 정규화한 값이다."""
    index = load_index()
    chunks = index["chunks"]

    # 임베딩 의미 검색: 전 청크 코사인 유사도.
    q = embed_query(question)
    mat = np.array([c["embedding"] for c in chunks], dtype=np.float64)
    embed_scores = mat @ q  # 임베딩이 정규화돼 있어 내적이 코사인 유사도다.

    # 키워드 검색: 질문 TF-IDF와 청크 행렬의 코사인 유사도.
    q_tfidf = _tfidf.transform([question])
    keyword_scores = np.asarray((_tfidf_mat @ q_tfidf.T).todense()).ravel()

    # RRF 결합: 두 순위를 1/(60+순위)로 합산한다.
    rrf = (1.0 / (RRF_K + _rrf_ranks(embed_scores))
           + 1.0 / (RRF_K + _rrf_ranks(keyword_scores)))
    rrf_max = 2.0 / RRF_K  # 두 방식 모두 1위일 때의 이론 최대값
    top = np.argsort(-rrf)[:k]
    return [
        {"doc_id": chunks[i]["doc_id"],
         "doc_title": chunks[i]["doc_title"],
         "section": chunks[i]["section"],
         "text": chunks[i]["text"],
         "score": round(float(rrf[i] / rrf_max), 4),
         "embed_score": round(float(embed_scores[i]), 4),
         "keyword_score": round(float(keyword_scores[i]), 4)}
        for i in top
    ]


def build_messages(question, retrieved):
    """프롬프트 조립: 시스템(역할·규칙) + 사용자(문서 3개 + 질문)."""
    docs_text = ""
    for r in retrieved:
        docs_text += f"[{r['doc_title']} > {r['section']}]\n{r['text']}\n\n"
    system = (
        "당신은 NCM 양극재 전문가입니다. 주어진 문서만을 근거로 질문에 답하십시오.\n"
        "규칙:\n"
        "- 문서에 있는 내용만으로 답하십시오. 문서에 없는 내용은 지어내지 말고 "
        "\"확인할 수 없습니다\"라고 답하십시오.\n"
        "- 답의 근거가 된 문서와 항목을 [문서 > 항목] 형태로 답 끝에 표시하십시오.\n"
        "- 간결하게 답하십시오."
    )
    user = f"[문서]\n{docs_text}[/문서]\n\n질문: {question}"
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def ask(question):
    """검색 → 프롬프트 조립 → LLM 생성. 답 + 출처를 반환한다."""
    retrieved = search(question)
    messages = build_messages(question, retrieved)
    data = _ollama_post(
        "/api/chat",
        {"model": LLM_MODEL, "messages": messages,
         "stream": False, "options": {"temperature": 0.2}},
        timeout=600,
    )
    answer = ((data.get("message") or {}).get("content") or "").strip()
    sources = [
        {"doc_title": r["doc_title"], "section": r["section"], "score": r["score"]}
        for r in retrieved
    ]
    return {"answer": answer, "sources": sources, "model": LLM_MODEL}
