import QualityStatus from "@/components/QualityStatus";

// 클라이언트 컴포넌트라 서버 페이지 + instant = false 패턴을 쓴다.
// 홈(/) = 품질 현황 화면. 데이터 조회는 QualityStatus 클라이언트 컴포넌트 안에서 한다.
export const instant = false;

export default function Home() {
  return <QualityStatus />;
}
