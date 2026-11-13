import PredictForm from "@/components/PredictForm";

// 폼이 마운트 시점에 데이터를 가져와 미리 만들 수 없어, LOT 상세와 같은
// 방식(instant = false)으로 요청마다 렌더링한다.
export const instant = false;

// /predict = 데이터 예측 화면
export default function PredictPage() {
  return <PredictForm />;
}
