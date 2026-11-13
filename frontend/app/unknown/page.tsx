import UnknownQueue from "@/components/UnknownQueue";

// /unknown = UNKNOWN 큐 화면.
// 클라이언트 컴포넌트라 서버 페이지 + instant = false 패턴을 쓴다.
export const instant = false;

export default function UnknownPage() {
  return <UnknownQueue />;
}
