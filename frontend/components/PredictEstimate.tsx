"use client";

import { useEffect, useState } from "react";
import { getLotPredict, type PredictResponse } from "@/lib/api";
import WarningBadge, { WarningSummary } from "./WarningBadge";

// 랩 결과 사전 예측 섹션: LOT 종료 시점의 실측 집계값으로 학습한 모델이
// 랩 결과가 나오기 전에 예측한 값과 실제 랩 값을 나란히 보여준다.
// 예측값은 5-fold OOF(학습에 쓰이지 않은 모델의 예측)라 암기가 아니다.
// R²는 1에 가까울수록 예측이 실제와 가깝고, 0이면 평균만 맞추는 것과 같다.
// "이탈·주의만 보기" 토글은 화면 표시만 접는다 (정상 항목 숨김).
// 판정·예측값 자체는 바뀌지 않는다. 토글 상태는 localStorage에 남긴다.
const ALERT_ONLY_KEY = "mes_predict_alert_only";
function fmtDiff(v: number): string {
  const s = Number(v.toPrecision(3)).toString();
  return v > 0 ? `+${s}` : s;
}

export default function PredictEstimate({ lotId }: { lotId: string }) {
  const [pred, setPred] = useState<PredictResponse | null>(null);
  const [error, setError] = useState("");
  const [alertOnly, setAlertOnly] = useState(false);

  useEffect(() => {
    setAlertOnly(localStorage.getItem(ALERT_ONLY_KEY) === "1");
  }, []);

  const toggleAlertOnly = (v: boolean) => {
    setAlertOnly(v);
    localStorage.setItem(ALERT_ONLY_KEY, v ? "1" : "0");
  };

  useEffect(() => {
    getLotPredict(lotId)
      .then(setPred)
      .catch(() => setError("랩 결과 예측을 불러올 수 없습니다."));
  }, [lotId]);

  if (error) return <div className="alert alert-danger">{error}</div>;
  if (!pred) return <p className="text-muted">랩 결과 예측 중…</p>;

  return (
    <div className="card cause-card mb-4">
      <div className="card-body">
        <h3 className="h5 card-title">랩 결과 사전 예측</h3>
        <p className="text-muted small mb-3">
          {pred.model}. LOT 종료 시점의 실측 집계값만으로 예측했고,
          랩 결과(20~30시간 소요)를 기다리지 않고 미리 본 값이다.
          평균 OOF R² {pred.mean_r2} (Fe/Cu 제외 {pred.mean_r2_excl_fe_cu}),
          평균 학습 R² {pred.mean_train_r2 ?? "-"}
          (Fe/Cu 제외 {pred.mean_train_r2_excl_fe_cu ?? "-"}) — 간격이 클수록
          모델이 학습 데이터를 외운 정도(과적합)가 크다.
          이 LOT의 예측 출처:{" "}
          {pred.items[0]?.prediction_source === "test"
            ? "테스트 1회 측정값 (학습에 쓰이지 않은 400건 중 하나)"
            : "OOF (학습에 쓰이지 않은 모델의 예측)"}
          . {pred.note}
        </p>
        <WarningSummary summary={pred.summary} />
        <div className="form-check mb-3">
          <input
            className="form-check-input"
            type="checkbox"
            id="predict-alert-only"
            checked={alertOnly}
            onChange={(e) => toggleAlertOnly(e.target.checked)}
          />
          <label className="form-check-label" htmlFor="predict-alert-only">
            이탈·주의만 보기
          </label>
        </div>
        {(() => {
          const shown = alertOnly
            ? pred.items.filter((it) => it.status !== "ok")
            : pred.items;
          if (shown.length === 0) {
            return (
              <p className="text-muted mb-0">
                이탈·주의 항목이 없습니다. 모두 정상입니다.
              </p>
            );
          }
          return (
            <table className="table table-sm mb-0">
              <thead>
                <tr><th>항목</th><th>예측값</th><th>실제 랩 값</th><th>차이</th><th>판정</th><th>OOF R²</th><th>학습 R²</th><th>MAE</th><th>주요 동인</th></tr>
              </thead>
              <tbody>
                {shown.map((it) => (
                  <tr key={it.test_item}>
                    <td>{it.test_item}</td>
                    <td>{it.predicted}</td>
                    <td>{it.actual}</td>
                    <td>{fmtDiff(it.predicted - it.actual)}</td>
                    <td>
                      <WarningBadge
                        status={it.status}
                        z={it.z}
                        reason={it.reason}
                        lowConfidence={it.low_confidence}
                      />
                    </td>
                    <td>{it.r2 ?? "-"}</td>
                    <td>{it.train_r2 ?? "-"}</td>
                    <td>{it.mae ?? "-"}</td>
                    <td className="small">
                      {it.importances?.length
                        ? it.importances
                            .map((im) => `${im.feature} ${im.importance}`)
                            .join(", ")
                        : "-"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          );
        })()}
      </div>
    </div>
  );
}
