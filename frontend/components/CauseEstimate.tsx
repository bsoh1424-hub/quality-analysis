"use client";

import { useEffect, useState } from "react";
import { getLotCause, type CauseEstimate } from "@/lib/api";

// 원인 추정 섹션: API가 준 점수·근거를 그대로 보여준다.
// 화면에서 별도 판정 로직을 두지 않으며, 정답키는 API가 절대 노출하지 않는다.
// "영향 큰 근거만 보기" 토글은 화면 표시만 접는다 (|z| 1 미만 근거 숨김).
// 점수·예측값 자체는 바뀌지 않는다 (Minitab의 항 제거와 달리 모형을 안 건드린다).
// 토글 상태는 localStorage에 남겨 다음 방문에도 유지한다.
const IMPACT_ONLY_KEY = "mes_cause_impact_only";
// 부모(LotDetail)가 원인 추정 데이터를 주면 그걸 쓰고, 안 주면 직접 불러온다
// (단독 사용처에서도 그대로 동작). 부모가 주면 같은 API를 두 번 부르지 않는다.
export default function CauseEstimate({ lotId, cause: causeProp, causeError: causeErrorProp }: {
  lotId: string;
  cause?: CauseEstimate | null;
  causeError?: string;
}) {
  const [cause, setCause] = useState<CauseEstimate | null>(null);
  const [error, setError] = useState("");
  const [impactOnly, setImpactOnly] = useState(false);

  const external = causeProp !== undefined || causeErrorProp !== undefined;

  useEffect(() => {
    setImpactOnly(localStorage.getItem(IMPACT_ONLY_KEY) === "1");
  }, []);

  const toggleImpactOnly = (v: boolean) => {
    setImpactOnly(v);
    localStorage.setItem(IMPACT_ONLY_KEY, v ? "1" : "0");
  };

  useEffect(() => {
    if (external) return;
    getLotCause(lotId)
      .then(setCause)
      .catch(() => setError("원인 추정을 불러올 수 없습니다."));
  }, [lotId, external]);

  const shown = external ? causeProp : cause;
  const shownError = external ? (causeErrorProp ?? "") : error;

  if (shownError) return <div className="alert alert-danger">{shownError}</div>;
  if (!shown) return <p className="text-muted">원인 추정 중…</p>;
  if (!shown.supported) {
    return <p className="text-muted">{shown.message}</p>;
  }

  const badgeByLevel: Record<string, string> = {
    strong: "bg-success",
    uncertain: "bg-warning text-dark",
    info: "bg-info text-dark",
  };
  const verdictBadge = badgeByLevel[shown.verdict_level ?? ""] ?? "bg-secondary";
  const showContribution = shown.candidates!.some((c) =>
    c.evidence.some((e) => e.contribution !== undefined));

  return (
    <div className="card cause-card mb-4">
      <div className="card-body">
        <h3 className="h5 card-title">
          원인 추정 <span className={`badge ${verdictBadge}`}>{shown.verdict}</span>
        </h3>
        <p className="text-muted small mb-3">
          MES 데이터만으로 추정. 품질 패널 수치는 입력에 쓰지 않음.
          점수는 PASS 집단 대비 편차(z-score)의 합.
          {shown.note ? <><br />{shown.note}</> : null}
        </p>
        <div className="form-check mb-3">
          <input
            className="form-check-input"
            type="checkbox"
            id="cause-impact-only"
            checked={impactOnly}
            onChange={(e) => toggleImpactOnly(e.target.checked)}
          />
          <label className="form-check-label" htmlFor="cause-impact-only">
            영향 큰 근거만 보기 (|z| 1 이상)
          </label>
        </div>
        {shown.candidates!.map((cand, rank) => {
          const shown = impactOnly
            ? cand.evidence.filter((e) => Math.abs(e.z) >= 1)
            : cand.evidence;
          const cols = showContribution ? 6 : 5;
          return (
            <div key={cand.code} className="mb-3">
              <h4 className="h6 mb-1">
                {rank + 1}위 {cand.name} ({cand.code})
                <span className="text-muted fw-normal"> — 점수 {cand.score}</span>
              </h4>
              <table className="table table-sm mb-0">
                <thead>
                  <tr><th>근거 특징</th><th>LOT 값</th><th>PASS 평균</th><th>PASS 표준편차</th><th>z</th>
                  {showContribution ? <th>기여도</th> : null}</tr>
                </thead>
                <tbody>
                  {shown.length === 0 ? (
                    <tr>
                      <td colSpan={cols} className="text-muted">
                        영향 큰 근거가 없습니다 (|z| 1 미만).
                      </td>
                    </tr>
                  ) : (
                    shown.map((e) => (
                      <tr key={e.feature}>
                        <td>{e.feature}</td>
                        <td>{e.lot_value}{e.unit}</td>
                        <td>{e.pass_mean}{e.unit}</td>
                        <td>{e.pass_std}{e.unit}</td>
                        <td>{e.z > 0 ? `+${e.z}` : e.z}</td>
                        {showContribution
                          ? <td>{e.contribution !== undefined
                              ? (e.contribution > 0 ? `+${e.contribution}` : e.contribution)
                              : "-"}</td>
                          : null}
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          );
        })}
      </div>
    </div>
  );
}
