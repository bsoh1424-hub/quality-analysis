"use client";

import { useEffect, useState } from "react";
import {
  getLotFeatures,
  DOE_SET_VALUES,
  type LotFeatures,
} from "@/lib/api";

// 상세 페이지 공정 파라미터 섹션: 실측 집계 특징 26개 + DOE 설정값 12개.
// 원인 추정 카드와 달리 PASS LOT에도 나온다
// (원인추정은 지원 FAIL 불량 유형에만 표시된다).
// "영향 큰 근거만 보기" 토글은 화면 표시만 접는다 (|z| 1 미만 숨김).
// 점수·모형은 안 건드린다 (CauseEstimate와 같은 패턴).
// 토글 상태는 localStorage에 남겨 다음 방문에도 유지한다.
const IMPACT_ONLY_KEY = "mes_params_impact_only";
export default function LotParameters({ lotId }: { lotId: string }) {
  const [data, setData] = useState<LotFeatures | null>(null);
  const [error, setError] = useState("");
  const [impactOnly, setImpactOnly] = useState(false);

  useEffect(() => {
    setImpactOnly(localStorage.getItem(IMPACT_ONLY_KEY) === "1");
  }, []);

  const toggleImpactOnly = (v: boolean) => {
    setImpactOnly(v);
    localStorage.setItem(IMPACT_ONLY_KEY, v ? "1" : "0");
  };

  useEffect(() => {
    getLotFeatures(lotId)
      .then(setData)
      .catch(() => setError("공정 파라미터를 불러올 수 없습니다."));
  }, [lotId]);

  if (error) return <div className="alert alert-danger">{error}</div>;
  if (!data) return <p className="text-muted">공정 파라미터 불러오는 중…</p>;

  const shown = impactOnly
    ? data.evidence.filter((e) => Math.abs(e.z) >= 1)
    : data.evidence;

  return (
    <div className="card mb-4">
      <div className="card-body">
        <h3 className="h5 card-title">공정 파라미터</h3>
        <p className="text-muted small mb-3">
          실측 집계값 26개. PASS 집단 대비 편차(z-score)가 큰 순으로 정렬.
          DOE 설정값은 이 LOT에 들어간 레시피 설정이다.
        </p>
        <div className="form-check mb-3">
          <input
            className="form-check-input"
            type="checkbox"
            id="params-impact-only"
            checked={impactOnly}
            onChange={(e) => toggleImpactOnly(e.target.checked)}
          />
          <label className="form-check-label" htmlFor="params-impact-only">
            영향 큰 근거만 보기 (|z| 1 이상)
          </label>
        </div>
        <table className="table table-sm">
          <thead>
            <tr><th>특징</th><th>LOT 값</th><th>PASS 평균</th><th>PASS 표준편차</th><th>z</th></tr>
          </thead>
          <tbody>
            {shown.length === 0 ? (
              <tr>
                <td colSpan={5} className="text-muted">
                  영향 큰 근거가 없습니다 (|z| 1 미만).
                </td>
              </tr>
            ) : (
              shown.map((e) => (
                <tr key={e.key}>
                  <td>{e.feature}</td>
                  <td>{e.lot_value}{e.unit}</td>
                  <td>{e.pass_mean}{e.unit}</td>
                  <td>{e.pass_std}{e.unit}</td>
                  <td>{e.z > 0 ? `+${e.z}` : e.z}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
        <h4 className="h6 mt-4">DOE 설정값</h4>
        <table className="table table-sm mb-0">
          <thead>
            <tr><th>설정 항목</th><th>설정값</th></tr>
          </thead>
          <tbody>
            {DOE_SET_VALUES.map((s) => (
              <tr key={s.key}>
                <td>{s.label}</td>
                <td>{data.sets[s.key] ?? "-"}{s.unit}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
