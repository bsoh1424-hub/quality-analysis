"""RAG 인덱스 구축 (가벼운 방식, 벡터 DB 없음).
- data/rag_docs/*.html → 텍스트 추출 → h2/h3 소제목 단위 청크 → bge-m3 임베딩(정규화)
  → data/rag_index.json 저장.
- 실행: .venv/bin/python scripts/build_rag_index.py
  (Ollama가 떠 있고 bge-m3이 받아져 있어야 한다.)
- 문서가 바뀌면 이 스크립트를 다시 돌린다 (API 재인덱스 엔드포인트는 없다).
- 임베딩은 Ollama HTTP REST (/api/embeddings)로 호출한다 (ollama 패키지 없음).
"""
import argparse
import html as html_lib
import json
import re
import sys
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "data" / "rag_docs"
INDEX_PATH = ROOT / "data" / "rag_index.json"
EMBED_MODEL = "bge-m3"

# 본문이 아닌 요소 (사이드바·푸터·스크립트·스타일). 이 안의 h2/h3은 청크가 아니다.
SKIP_TAGS = {"script", "style", "nav", "header", "footer", "aside"}
# 청크 경계가 되는 소제목 (h1은 문서 제목이라 청크 경계가 아니다).
HEADING_TAGS = {"h2", "h3"}
# 너무 짧은 청크는 앞·뒤 청크에 합친다 (조각 방지).
MIN_CHUNK_CHARS = 80
# 너무 긴 청크는 문단 단위로 나눈다.
MAX_CHUNK_CHARS = 1500


class DocParser(HTMLParser):
    """HTML에서 본문 텍스트를 뽑는다. h2/h3 소제목이 나오면 새 청크를 시작한다."""

    def __init__(self):
        super().__init__()
        self.skip_depth = 0
        self.title = ""
        self.in_title = False
        self.in_h1 = False
        self.in_heading = None  # 'h2' | 'h3' | None
        self.heading_text = ""
        self.chunks = []  # [{section, text}]
        self.current = None  # {section, parts: [str]}

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self.skip_depth += 1
        if tag == "title":
            self.in_title = True
        if tag == "h1":
            self.in_h1 = True
        if tag in HEADING_TAGS and self.skip_depth == 0:
            self.in_heading = tag
            self.heading_text = ""

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS and self.skip_depth > 0:
            self.skip_depth -= 1
        if tag == "title":
            self.in_title = False
        if tag == "h1":
            self.in_h1 = False
        if tag in HEADING_TAGS and self.in_heading == tag:
            section = re.sub(r"\s+", " ", self.heading_text).strip()
            if section:
                self._start_chunk(section)
            self.in_heading = None
        if tag in ("p", "li", "tr", "div", "section", "article", "blockquote"):
            self._append("\n")

    def handle_data(self, data):
        if self.skip_depth > 0:
            return
        if self.in_title:
            self.title += data
            return
        if self.in_h1:
            return  # h1은 문서 제목이라 본문에 안 넣는다 (<title>로 이미 확보)
        if self.in_heading:
            self.heading_text += data
            return
        self._append(data)

    def _append(self, data):
        if self.current is None:
            # 소제목 전에 나오는 본문(인트로)은 첫 청크로 모은다.
            self._start_chunk("")
        self.current["parts"].append(data)

    def _start_chunk(self, section):
        self._flush()
        self.current = {"section": section, "parts": []}

    def _flush(self):
        if self.current is None:
            return
        text = "".join(self.current["parts"])
        text = html_lib.unescape(text)
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
        if text:
            self.chunks.append({"section": self.current["section"], "text": text})
        self.current = None

    def finish(self):
        self._flush()
        title = re.sub(r"\s+", " ", self.title).strip()
        return title, self.chunks


def merge_short_chunks(chunks):
    """너무 짧은 청크는 앞 청크에 합친다 (첫 청크가 짧으면 뒤 청크에 붙인다)."""
    merged = []
    pending = None
    for ch in chunks:
        if len(ch["text"]) < MIN_CHUNK_CHARS:
            if merged:
                merged[-1]["text"] += "\n\n" + ch["text"]
            elif pending is None:
                pending = ch
            else:
                pending["text"] += "\n\n" + ch["text"]
            continue
        if pending is not None:
            ch = {"section": ch["section"],
                  "text": pending["text"] + "\n\n" + ch["text"]}
            pending = None
        merged.append(ch)
    if pending is not None:
        if merged:
            merged[-1]["text"] += "\n\n" + pending["text"]
        else:
            merged.append(pending)
    return merged


def split_long_text(text, max_len):
    """긴 텍스트를 문장 경계에서 나눈다 (경계가 없으면 글자 수로 자른다)."""
    if len(text) <= max_len:
        return [text]
    parts = []
    rest = text
    while len(rest) > max_len:
        cut = max_len
        # 자를 위치 앞쪽에서 문장 끝(". " 또는 "다. ")을 찾는다.
        for sep in (". ", "다. ", "\n\n"):
            idx = rest.rfind(sep, 0, max_len)
            if idx > max_len // 2:
                cut = idx + len(sep)
                break
        parts.append(rest[:cut].strip())
        rest = rest[cut:].strip()
    if rest:
        parts.append(rest)
    return parts


def split_long_chunks(chunks):
    """긴 청크는 문단 단위로 나눈다 (소제목은 유지)."""
    out = []
    for ch in chunks:
        if len(ch["text"]) <= MAX_CHUNK_CHARS:
            out.append(ch)
            continue
        buf = ""
        for para in ch["text"].split("\n\n"):
            if buf and len(buf) + len(para) + 2 > MAX_CHUNK_CHARS:
                out.extend({"section": ch["section"], "text": t}
                           for t in split_long_text(buf, MAX_CHUNK_CHARS))
                buf = para
            else:
                buf = buf + "\n\n" + para if buf else para
        if buf:
            out.extend({"section": ch["section"], "text": t}
                       for t in split_long_text(buf, MAX_CHUNK_CHARS))
    return out


def embed_texts(texts, ollama_url, model=EMBED_MODEL):
    """Ollama /api/embeddings로 임베딩. 정규화해서 반환 (내적=코사인 유사도)."""
    vecs = []
    for i, text in enumerate(texts):
        payload = json.dumps({"model": model, "prompt": text}).encode("utf-8")
        req = urllib.request.Request(
            ollama_url.rstrip("/") + "/api/embeddings",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise RuntimeError(
                f"Ollama 임베딩 호출 실패 (HTTP {e.code}, {ollama_url})") from e
        except urllib.error.URLError as e:
            raise RuntimeError(
                f"Ollama에 연결할 수 없습니다 ({ollama_url}): {e}") from e
        emb = np.array(data["embedding"], dtype=np.float64)
        norm = np.linalg.norm(emb)
        if norm > 0:
            emb = emb / norm
        vecs.append(emb)
        print(f"  임베딩 {i + 1}/{len(texts)}", flush=True)
    return vecs


def main():
    parser = argparse.ArgumentParser(description="RAG 인덱스 구축 (벡터 DB 없음)")
    parser.add_argument("--docs-dir", default=str(DOCS_DIR))
    parser.add_argument("--out", default=str(INDEX_PATH))
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    args = parser.parse_args()

    docs = []
    all_chunks = []
    for path in sorted(Path(args.docs_dir).glob("*.html")):
        doc_parser = DocParser()
        doc_parser.feed(path.read_text(encoding="utf-8"))
        title, chunks = doc_parser.finish()
        chunks = merge_short_chunks(chunks)
        chunks = split_long_chunks(chunks)
        doc_id = path.stem
        doc_title = title or path.name
        docs.append({"id": doc_id, "title": doc_title,
                     "source": path.name, "chunks": len(chunks)})
        for j, ch in enumerate(chunks):
            # 임베딩용 텍스트는 소제목을 앞에 붙여 맥락을 준다.
            full_text = (ch["section"] + "\n" + ch["text"]) if ch["section"] else ch["text"]
            all_chunks.append({
                "id": f"{doc_id}#{j}",
                "doc_id": doc_id,
                "doc_title": doc_title,
                "section": ch["section"],
                "text": full_text,
                "source": path.name,
            })
        print(f"{path.name}: 청크 {len(chunks)}개", flush=True)

    print(f"문서 {len(docs)}개, 청크 {len(all_chunks)}개 — 임베딩 시작", flush=True)
    vecs = embed_texts([c["text"] for c in all_chunks], args.ollama_url)
    for ch, v in zip(all_chunks, vecs):
        ch["embedding"] = [round(float(x), 6) for x in v]

    index = {"model": EMBED_MODEL,
             "dim": len(vecs[0]) if vecs else 0,
             "docs": docs,
             "chunks": all_chunks}
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    print(f"인덱스 저장: {out_path} ({out_path.stat().st_size} bytes)")
    print(f"문서 {len(docs)}개, 청크 {len(all_chunks)}개, 차원 {index['dim']}")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as e:
        print(f"실패: {e}", file=sys.stderr)
        sys.exit(1)
