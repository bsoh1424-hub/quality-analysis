import LotList from "@/components/LotList";

// /lots = LOT 목록 화면
// 대시보드 카드 링크용 ?result=PASS/FAIL을 받아 초기 필터로 쓴다.
// (클라이언트에서 useSearchParams를 쓰지 않고 서버 페이지에서 읽어 prop으로 넘긴다.
//  PASS/FAIL 외의 값은 무시하고 전체 목록을 보여준다.)
export default async function LotsPage({
  searchParams,
}: {
  searchParams: Promise<{ result?: string }>;
}) {
  const params = await searchParams;
  // DB에 저장된 값은 대문자 PASS/FAIL이라, URL이 소문자(pass)여도 대문자로 바꿔서 쓴다.
  // 그래서 /lots?result=pass와 /lots?result=PASS 둘 다 PASS 목록으로 간다.
  const r = (params.result ?? "").toUpperCase();
  const initialFilter = r === "PASS" || r === "FAIL" ? r : "";
  return <LotList initialFilter={initialFilter} />;
}
