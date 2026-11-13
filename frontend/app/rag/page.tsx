import RagQa from "@/components/RagQa";

// /rag = 양극재 Q&A (RAG, 가벼운 방식 — 벡터 DB 없음).
// 질문 → 상위 3개 청크 검색 → Ollama 생성. 답 + 출처 표시.
export const instant = false;

export default function RagPage() {
  return <RagQa />;
}
