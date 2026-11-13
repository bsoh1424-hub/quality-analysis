// 예측 경고 배지 (Phase 7: 3σ·6σ·규격 3단계).
// 정상(초록) / 주의(노랑, 3σ 초과) / 이탈 예상(빨강, 6σ 초과 또는 규격 이탈).
// z는 PASS 평균에서 몇 σ 떨어졌는지, lowConfidence는 OOF R² 0.2 미만이다.
export type WarningStatus = "ok" | "warn" | "alert";

export default function WarningBadge({
  status,
  z,
  reason,
  lowConfidence,
}: {
  status: WarningStatus;
  z: number;
  reason: string | null;
  lowConfidence: boolean;
}) {
  const cls =
    status === "alert"
      ? "bg-danger"
      : status === "warn"
        ? "bg-warning text-dark"
        : "bg-success";
  const label =
    status === "alert" ? "이탈 예상" : status === "warn" ? "주의" : "정상";
  return (
    <span>
      <span className={`badge ${cls}`}>{label}</span>
      <span className="text-muted small ms-1">z {z > 0 ? `+${z}` : z}</span>
      {reason && <span className="text-muted small ms-1">{reason}</span>}
      {lowConfidence && (
        <span className="text-muted small ms-1">(신뢰도 낮음)</span>
      )}
    </span>
  );
}

export function WarningSummary({
  summary,
}: {
  summary: { ok: number; warn: number; alert: number };
}) {
  return (
    <p className="small mb-3">
      22개 항목 중{" "}
      <span className="text-danger fw-bold">이탈 예상 {summary.alert}개</span>
      {", "}
      <span className="text-warning fw-bold">주의 {summary.warn}개</span>
      {", "}
      <span className="text-success">정상 {summary.ok}개</span>
    </p>
  );
}
