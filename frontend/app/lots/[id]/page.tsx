import LotDetail from "@/components/LotDetail";

// 상세 페이지는 LOT id마다 내용이 달라 빌드 시 미리 만들 수 없으니,
// Next 16 방식(instant = false)으로 요청마다 렌더링한다.
// (구 방식 dynamic = "force-dynamic"은 cacheComponents와 충돌해 빌드 실패)
export const instant = false;

// /lots/[id] = LOT 상세 화면.
// Next 16에서는 서버 컴포넌트의 params가 Promise라 await해서 꺼낸 뒤
// 클라이언트 컴포넌트에 lotId로 넘긴다.
export default async function LotDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <LotDetail lotId={id} />;
}
