"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { getLotDetail, getLotCause, type LotDetailData, type QualityItem, type CauseEstimate as CauseEstimateData } from "@/lib/api";
import CauseEstimate from "@/components/CauseEstimate";
import CauseFeedback from "@/components/CauseFeedback";
import LotActions from "@/components/LotActions";
import LotParameters from "@/components/LotParameters";
import PredictEstimate from "@/components/PredictEstimate";
import SimilarLots from "@/components/SimilarLots";

// LOT 상세 화면: 기본 정보 + 품질 패널 + 유지존 요약 + 이벤트 목록
// 품질 패널 판정 규칙 (사용자 원칙): 규격이 있는 항목은 규격 밖이면 불량,
// 경고 밴드(경고 상·하한) 안에만 들면 경고, 규격 안에 들면 합격.
// 규격이 없는 항목은 판정 없음. 규격·경고값은 DB quality_specs 기준
// (v11부터 잔류리튬은 Li2CO3·LiOH 분리 항목, 경고 2000ppm·불량 3000ppm).
function specVerdict(q: QualityItem): "fail" | "warn" | "pass" | "none" {
  if (q.spec_min !== null && q.value < q.spec_min) return "fail";
  if (q.spec_max !== null && q.value > q.spec_max) return "fail";
  if (q.warn_min !== null && q.value < q.warn_min) return "warn";
  if (q.warn_max !== null && q.value > q.warn_max) return "warn";
  if (q.spec_min === null && q.spec_max === null
      && q.warn_min === null && q.warn_max === null) return "none";
  return "pass";
}
export default function LotDetail({ lotId }: { lotId: string }) {
  const router = useRouter();
  const [detail, setDetail] = useState<LotDetailData | null>(null);
  const [error, setError] = useState("");
  // 원인 추정 데이터는 여기서 한 번만 불러 CauseEstimate과 불량 유형 블록이
  // 함께 쓴다 (두 번 부르지 않음). UNKNOWN이면 supported=false로 온다.
  const [cause, setCause] = useState<CauseEstimateData | null>(null);
  const [causeError, setCauseError] = useState("");

  useEffect(() => {
    getLotDetail(lotId)
      .then(setDetail)
      .catch(() => setError("LOT 정보를 불러올 수 없습니다."));
  }, [lotId]);

  useEffect(() => {
    getLotCause(lotId)
      .then(setCause)
      .catch(() => setCauseError("원인 추정을 불러올 수 없습니다."));
  }, [lotId]);

  if (error) return <div className="alert alert-danger">{error}</div>;
  if (!detail) return <p className="text-muted">불러오는 중…</p>;

  const { lot, quality, quality_defect_types, cause_estimate, hold_zone, events } = detail;
  const badge = lot.result === "FAIL" ? "bg-danger" : "bg-success";
  // 원인추정: 추정기 1위 후보 표시명 (특정 LOT) 또는 MME 요인·복합원인
  // (UNKNOWN). PASS는 표시 없음 ("-"). 상세의 CauseEstimate 카드는 전체
  // 순위를 보여주고, 이 머리말·통일 블록은 1위만 보여준다 (정정된 정의).
  const causeLabel = cause_estimate?.name ?? "-";
  // 불량 유형: 특정됐을 때는 defect_type 표시명, UNKNOWN이면 측정 유도
  // 품질 위반 유형, 비어 있으면 "규격 위반 없음".
  const defectNames = lot.defect_type_name
    ? [lot.defect_type_name]
    : quality_defect_types.map((t) => t.name);

  return (
    <section>
      <button className="btn btn-outline-secondary btn-sm mb-3"
              onClick={() => router.push("/lots")}>← 목록으로</button>
      <h2 className="h4">
        {lot.lot_id}{" "}
        <span className={`badge ${badge}`}>{lot.result}</span>
      </h2>
      <p className="text-muted">
        원인추정: {causeLabel} · 기간: {lot.started_at} ~ {lot.ended_at}
      </p>

      <CauseEstimate lotId={lotId} cause={cause} causeError={causeError} />

      {lot.result === "FAIL" && (
        <div className="card mb-4"><div className="card-body">
          <h3 className="h5 card-title">불량 유형</h3>
          <p className="mb-1">
            {defectNames.length === 0 ? (
              <span className="text-muted">규격 위반 없음</span>
            ) : (
              defectNames.map((name) => (
                <span key={name} className="badge bg-danger me-1">{name}</span>
              ))
            )}
          </p>
          <p className="mb-1">
            원인추정: {causeLabel}
          </p>
          <p className="text-muted small mb-0">
            불량 유형은 무엇이 잘못됐는지(실측 규격 위반에서 유도한 것)이고,
            원인추정은 추정기가 1위로 꼽은 공정 원인이다. UNKNOWN은 단일
            원인을 특정할 수 없어 설비 이벤트의 요인(인적 요인·작업 방법·
            환경 요인) 또는 복합원인으로 뜬다. FAIL은 공정 조건 이상으로
            판정됐으나 측정값이 규격 안에 있는 경우도 있습니다.
          </p>
        </div></div>
      )}

      <LotParameters lotId={lotId} />

      <CauseFeedback lotId={lotId} />

      <LotActions lotId={lotId} />

      <SimilarLots lotId={lotId} />

      <PredictEstimate lotId={lotId} />

      <div className="card mb-4"><div className="card-body">
        <h3 className="h5 card-title">유지존(15~22존) 요약</h3>
        <p className="mb-0">
          평균 온도 {hold_zone.temp_avg}℃ · 최고 온도 {hold_zone.temp_max}℃ ·
          평균 산소 {hold_zone.o2_avg}%
        </p>
      </div></div>

      <h3 className="h5">품질 패널</h3>
      <table className="table table-striped table-hover">
        <thead>
          <tr><th>항목</th><th>값</th><th>규격 하한</th><th>규격 상한</th><th>판정</th></tr>
        </thead>
        <tbody>
          {quality.map((q) => {
            const verdict = specVerdict(q);
            return (
              <tr key={q.test_item}>
                <td>{q.test_item}</td>
                <td className={verdict === "fail" ? "text-danger fw-bold"
                  : verdict === "warn" ? "text-warning fw-bold" : undefined}>{q.value}</td>
                <td>{q.spec_min ?? "-"}</td>
                <td>{q.spec_max ?? "-"}</td>
                <td>{verdict === "fail"
                  ? <span className="badge bg-danger">불량</span>
                  : verdict === "warn"
                    ? <span className="badge bg-warning text-dark">경고</span>
                    : verdict === "pass"
                      ? <span className="badge bg-success">합격</span>
                      : "-"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>

      <h3 className="h5 mt-4">설비 이벤트</h3>
      {events.length === 0
        ? <p className="text-muted">기록된 이벤트 없음</p>
        : <ul className="list-group">{events.map((e, i) => (
          <li key={i} className="list-group-item">
            {e.ts} [{e.equipment_id}] {e.event_type} {e.code} — {e.message}
          </li>
        ))}</ul>}
    </section>
  );
}
