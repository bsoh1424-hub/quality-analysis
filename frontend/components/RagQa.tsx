"use client";

import { useEffect, useState, type ReactNode } from "react";
import {
  getRagDocuments,
  postRagAsk,
  type RagAskResponse,
  type RagDocument,
} from "@/lib/api";

// 마크다운 최소 렌더러 (의존성 없이): 굵게(**...**), 제목(#), 번호·글머리 목록, 문단만 처리.
// dangerouslySetInnerHTML을 쓰지 않고 React 엘리먼트로 만들어 XSS를 피한다.
// exaone3.5가 답을 마크다운으로 쓰는데, 기존에는 pre-wrap 텍스트로 그대로
// 출력해서 ** 표시가 화면에 보였음 (2026-11-11 사용자 지적).
function renderInline(text: string, keyPrefix: string): ReactNode[] {
  if (typeof text !== "string") return [];
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return <strong key={`${keyPrefix}-${i}`}>{part.slice(2, -2)}</strong>;
    }
    return <span key={`${keyPrefix}-${i}`}>{part}</span>;
  });
}

function renderMarkdown(text: string): ReactNode[] {
  if (typeof text !== "string") return [];
  const lines = text.split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    const headingMatch = line.match(/^(#{1,3})\s+(.*)$/);
    const numMatch = line.match(/^(\d+)\.\s+(.*)$/);
    const bulletMatch = line.match(/^([-•])\s+(.*)$/);
    if (headingMatch) {
      blocks.push(
        <h6 key={`b-${blocks.length}`} className="mt-2 mb-2">
          {renderInline(headingMatch[2], `h-${i}`)}
        </h6>,
      );
      i += 1;
      continue;
    }
    if (numMatch || bulletMatch) {
      const ordered = !!numMatch;
      const items: ReactNode[] = [];
      // 번호 목록이 글머리 목록에 끊겨 다시 시작해도 원래 번호를 이어간다
      // ("1. 에너지 밀도" … "2. 안전성"이 둘 다 "1."로 보이는 문제 방지).
      let startNum = 1;
      let first = true;
      while (i < lines.length) {
        const m = ordered
          ? lines[i].match(/^(\d+)\.\s+(.*)$/)
          : lines[i].match(/^([-•])\s+(.*)$/);
        if (!m) break;
        if (ordered && first) {
          startNum = parseInt(m[1], 10) || 1;
          first = false;
        }
        items.push(<li key={i}>{renderInline(m[2], `li-${i}`)}</li>);
        i += 1;
      }
      blocks.push(
        ordered ? (
          <ol key={`b-${blocks.length}`} className="mb-2" start={startNum}>{items}</ol>
        ) : (
          <ul key={`b-${blocks.length}`} className="mb-2">{items}</ul>
        ),
      );
      continue;
    }
    if (line.trim() === "") {
      i += 1;
      continue;
    }
    blocks.push(
      <p key={`b-${blocks.length}`} className="mb-2">
        {renderInline(line, `p-${i}`)}
      </p>,
    );
    i += 1;
  }
  return blocks;
}

// 양극재 Q&A (RAG, 가벼운 방식 — 벡터 DB 없음).
// 질문 → 상위 3개 청크 검색 → Ollama(exaone3.5:2.4b) 생성. 답 + 출처 표시.
export default function RagQa() {
  const [documents, setDocuments] = useState<RagDocument[] | null>(null);
  const [docsError, setDocsError] = useState("");
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<RagAskResponse | null>(null);
  const [asking, setAsking] = useState(false);
  const [askError, setAskError] = useState("");
  // 엔진 정보: 모델명·파라미터는 backend/rag.py의 LLM_MODEL·EMBED_MODEL과
  // 같은 값이다. 문서·청크 수는 /api/rag/documents 응답에서 계산한다.
  const totalChunks = (documents ?? []).reduce((sum, d) => sum + d.chunks, 0);

  useEffect(() => {
    getRagDocuments()
      .then((res) => setDocuments(res.documents))
      .catch(() => setDocsError("문서 목록을 불러올 수 없습니다."));
  }, []);

  const onAsk = (e: React.FormEvent) => {
    e.preventDefault();
    const q = question.trim();
    if (!q || asking) return;
    setAsking(true);
    setAskError("");
    setAnswer(null);
    postRagAsk(q)
      .then(setAnswer)
      .catch(() => setAskError("질문을 처리할 수 없습니다."))
      .finally(() => setAsking(false));
  };

  return (
    <div>
      <h2 className="h5 mb-2">양극재 Q&amp;A</h2>
      <p className="text-muted">
        NCM 양극재 문서를 근거로 답합니다. 문서에 없는 내용은
        &ldquo;확인할 수 없습니다&rdquo;라고 답합니다. 로컬 Ollama
        모델(exaone3.5:2.4b)이 답변을 생성합니다.
      </p>

      {docsError && <div className="alert alert-danger">{docsError}</div>}
      {documents && (
        <div className="card mb-3">
          <div className="card-body py-2">
            <strong>엔진 정보</strong>
            <ul className="mb-0 mt-1">
              <li>생성 모델: exaone3.5:2.4b (24억 파라미터)</li>
              <li>임베딩 모델: bge-m3 (5.68억 파라미터, 1024차원)</li>
              <li>
                문서 {documents.length}개 · 청크 총 {totalChunks}개 ·
                질문당 상위 3개 청크 검색
              </li>
            </ul>
          </div>
        </div>
      )}
      {documents && (
        <div className="card mb-3">
          <div className="card-body py-2">
            <strong>인덱스된 문서 {documents.length}개</strong>
            <ul className="mb-0 mt-1">
              {documents.map((d) => (
                <li key={d.id}>
                  {d.title} — 청크 {d.chunks}개 ({d.source})
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}

      <form onSubmit={onAsk} className="mb-3">
        <label htmlFor="rag-question" className="form-label">질문</label>
        <textarea
          id="rag-question"
          className="form-control mb-2"
          rows={3}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="예: 양이온 혼합이란 무엇인가요?"
        />
        <button
          type="submit"
          className="btn btn-primary"
          disabled={asking || !question.trim()}
        >
          {asking ? "답변 생성 중…" : "질문하기"}
        </button>
      </form>

      {asking && <p className="text-muted">답변 생성 중…</p>}
      {askError && <div className="alert alert-danger">{askError}</div>}
      {answer && (
        <div className="card">
          <div className="card-body">
            <div>{renderMarkdown(answer.answer)}</div>
            <hr />
            <div className="small text-muted">
              <strong>출처</strong>
              <ul className="mb-0 mt-1">
                {answer.sources.map((s, i) => (
                  <li key={i}>
                    [{s.doc_title} &gt; {s.section}] (유사도 {s.score.toFixed(2)})
                  </li>
                ))}
              </ul>
              <div className="mt-1">모델: {answer.model}</div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
