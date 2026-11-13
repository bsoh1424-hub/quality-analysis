import ModelMonitor from "@/components/ModelMonitor";

// /model = 모델 관리 화면 (v13 MLOps).
// 모니터링·성능·버전 이력을 보고, ADMIN은 재학습 트리거·롤백을 한다.
export const instant = false;

export default function ModelPage() {
  return <ModelMonitor />;
}
