"use client";

import { useEffect, useState } from "react";
import {
  getLotFeatures,
  getModelWarnings,
  getPredictMeta,
  postPredict,
  warningAccuracy,
  type PredictCustomResponse,
  type PredictMeta,
  type WarningMetrics,
} from "@/lib/api";
import WarningBadge, { WarningSummary } from "./WarningBadge";

// 입력 폼 그룹: DOE 설정 / 소성로 실측 / 외기·공급 / 원료·이물
const GROUPS: { title: string; keys: string[] }[] = [
  {
    title: "DOE 설정",
    keys: [
      "doe_li",
      "jm_pressure",
      "jm_feed",
      "jm_bed",
      "jm_rpm",
      "jm_airflow",
      "jm_time",
    ],
  },
  {
    title: "소성로 실측",
    keys: ["li_mean", "hold_t", "hold_max", "o2_mean", "hold_speed"],
  },
  { title: "외기·공급", keys: ["hum_exposure", "hum_max", "feed_std"] },
  {
    title: "원료·이물",
    keys: ["na_mean", "na_max", "fe_mean", "fe_max", "cu_mean", "cu_max"],
  },
];

// 데이터 예측 페이지: 실측 집계값 26개를 직접 입력하면 품질 22개 항목을
// 전체 학습 RandomForest 회귀 모델로 예측한다. 설정값만으로는 평균 R² 0.17이라
// 실측 집계값 입력이 필수다. 빈 칸은 PASS LOT 평균으로 채워 예측한다.
// 학습 범위 표시는 유효숫자 5자리로 다듬는다 (비교는 원본 정밀도로 한다).
function fmtRange(v: number): string {
  return Number(v.toPrecision(5)).toString();
}
// "이탈·주의만 보기" 토글은 화면 표시만 접는다 (정상 항목 숨김).
// 판정·예측값 자체는 바뀌지 않는다. 토글 상태는 localStorage에 남긴다
// (LOT 상세 예측 카드와 같은 키를 써서 두 화면이 같은 설정을 쓴다).
const ALERT_ONLY_KEY = "mes_predict_alert_only";
export default function PredictForm() {
  const [meta, setMeta] = useState<PredictMeta | null>(null);
  const [values, setValues] = useState<Record<string, string>>({});
  const [result, setResult] = useState<PredictCustomResponse | null>(null);
  const [error, setError] = useState("");
  const [running, setRunning] = useState(false);
  const [lotId, setLotId] = useState("");
  const [loadedLot, setLoadedLot] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [alertOnly, setAlertOnly] = useState(false);
  const [warnings, setWarnings] = useState<WarningMetrics | null>(null);

  useEffect(() => {
    setAlertOnly(localStorage.getItem(ALERT_ONLY_KEY) === "1");
  }, []);

  useEffect(() => {
    getModelWarnings()
      .then(setWarnings)
      .catch(() => undefined);
  }, []);

  const toggleAlertOnly = (v: boolean) => {
    setAlertOnly(v);
    localStorage.setItem(ALERT_ONLY_KEY, v ? "1" : "0");
  };

  // LOT 불러오기: Spring에서 그 LOT의 실측 집계 특징 26개를 가져와 폼에 채운다.
  const onLoadLot = async () => {
    const id = lotId.trim().toUpperCase();
    if (!id) return;
    setLoading(true);
    setError("");
    try {
      const data = await getLotFeatures(id);
      const next: Record<string, string> = {};
      for (const [k, v] of Object.entries(data.features)) next[k] = String(v);
      setValues((prev) => ({ ...prev, ...next }));
      setLoadedLot(data.lot_id);
      setResult(null);
    } catch {
      setError(`'${id}' LOT을 찾을 수 없습니다.`);
      setLoadedLot(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    getPredictMeta()
      .then((m) => {
        setMeta(m);
        const init: Record<string, string> = {};
        for (const f of m.features) init[f.key] = String(f.default);
        setValues(init);
      })
      .catch(() => setError("예측 폼 정보를 불러올 수 없습니다."));
  }, []);

  const resetDefaults = () => {
    if (!meta) return;
    const init: Record<string, string> = {};
    for (const f of meta.features) init[f.key] = String(f.default);
    setValues(init);
    setResult(null);
  };

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const features: Record<string, number> = {};
    for (const [k, v] of Object.entries(values)) {
      if (v.trim() === "") continue;
      const n = Number(v);
      if (!Number.isNaN(n)) features[k] = n;
    }
    setRunning(true);
    setError("");
    try {
      setResult(await postPredict(features));
    } catch {
      setError("예측 요청에 실패했습니다.");
    } finally {
      setRunning(false);
    }
  };

  if (error && !meta) return <div className="alert alert-danger">{error}</div>;
  if (!meta) return <p className="text-muted">예측 폼 불러오는 중…</p>;

  const byKey = new Map(meta.features.map((f) => [f.key, f]));
  const weakItems = meta.items.filter((it) => (it.r2 ?? 1) < 0.2);

  return (
    <div>
      <h2 className="h4 mb-1">데이터 예측</h2>
      <p className="text-muted small mb-4">
        {meta.model}. 실측 집계값 26개를 입력하면 품질 22개 항목을 예측한다.
        설정값만으로는 평균 R² 0.17이라 실측 집계값 입력이 필수다.
        빈 칸은 PASS LOT 평균으로 채워 예측한다. {meta.note}
        전체 평균 주요 동인(상위 3개):{" "}
        {meta.importances_mean_top5
          ?.slice(0, 3)
          .map((im) => `${im.feature} ${im.importance}`)
          .join(", ")}
        . {meta.importances_note}
      </p>
      {warnings && (
        <div className="card mb-4">
          <div className="card-body">
            <h3 className="h5 card-title">예측 경고 성능</h3>
            <p className="text-muted small mb-2">
              예측값에 경고 규칙을 적용해 LOT별 경고를 줄 때, 실제 불량을 얼마나
              잡는지 잰 값이다. 재현율 = 경고를 받은 FAIL / 전체 FAIL, 정밀도 =
              FAIL인 경고 LOT / 경고 받은 전체 LOT. 정확도 = 맞힌 LOT / 전체
              LOT. 대부분이 PASS라 정확도는 높게 나오니 경고 성능은
              재현율·정밀도로 본다.
            </p>
            <table className="table table-sm mb-0">
              <thead>
                <tr>
                  <th>집합</th>
                  <th>재현율</th>
                  <th>정밀도</th>
                  <th>정확도</th>
                  <th>거짓 경고율</th>
                  <th>TP / FP / FN / TN</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>OOF (학습용 1,600건)</td>
                  <td>{warnings.oof_train.recall}</td>
                  <td>{warnings.oof_train.precision}</td>
                  <td>{warningAccuracy(warnings.oof_train.counts)}</td>
                  <td>{warnings.oof_train.false_warning_rate}</td>
                  <td>
                    {warnings.oof_train.counts.tp} /{" "}
                    {warnings.oof_train.counts.fp} /{" "}
                    {warnings.oof_train.counts.fn} /{" "}
                    {warnings.oof_train.counts.tn}
                  </td>
                </tr>
                <tr>
                  <td>테스트 (400건)</td>
                  <td>{warnings.test.recall}</td>
                  <td>{warnings.test.precision}</td>
                  <td>{warningAccuracy(warnings.test.counts)}</td>
                  <td>{warnings.test.false_warning_rate}</td>
                  <td>
                    {warnings.test.counts.tp} / {warnings.test.counts.fp} /{" "}
                    {warnings.test.counts.fn} / {warnings.test.counts.tn}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      )}
      <div className="card mb-4">
        <div className="card-body">
          <h3 className="h5 card-title">LOT 불러오기</h3>
          <p className="text-muted small mb-3">
            LOT 번호를 입력하면 그 LOT의 실측 집계값 26개를 폼에 자동으로 채운다.
          </p>
          <div className="d-flex gap-2">
            <input
              type="text"
              className="form-control"
              style={{ maxWidth: 220 }}
              placeholder="예: LOT-1348"
              value={lotId}
              onChange={(e) => setLotId(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  void onLoadLot();
                }
              }}
            />
            <button
              type="button"
              className="btn btn-outline-primary"
              onClick={() => void onLoadLot()}
              disabled={loading || !lotId.trim()}
            >
              {loading ? "불러오는 중…" : "불러오기"}
            </button>
          </div>
          {loadedLot && (
            <div className="form-text mt-2">
              {loadedLot}의 실측값을 불러왔습니다.
            </div>
          )}
        </div>
      </div>
      <form onSubmit={onSubmit}>
        {GROUPS.map((g) => (
          <div key={g.title} className="card mb-4">
            <div className="card-body">
              <h3 className="h5 card-title">{g.title}</h3>
              <div className="row g-3">
                {g.keys.map((k) => {
                  const f = byKey.get(k);
                  if (!f) return null;
                  return (
                    <div key={k} className="col-md-4">
                      <label className="form-label" htmlFor={f.key}>
                        {f.label}
                        {f.unit ? ` (${f.unit})` : ""}
                      </label>
                      <input
                        id={f.key}
                        type="number"
                        step="any"
                        className="form-control"
                        value={values[k] ?? ""}
                        onChange={(e) =>
                          setValues((v) => ({ ...v, [k]: e.target.value }))
                        }
                      />
                      <div className="form-text">
                        학습 범위: {fmtRange(f.min)} ~ {fmtRange(f.max)} ·
                        기본값(PASS 평균): {f.default}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        ))}
        <div className="d-flex gap-2 mb-4">
          <button
            type="submit"
            className="btn btn-primary"
            disabled={running}
          >
            {running ? "예측 중…" : "예측하기"}
          </button>
          <button
            type="button"
            className="btn btn-outline-secondary"
            onClick={resetDefaults}
          >
            PASS 평균으로 되돌리기
          </button>
        </div>
      </form>
      {error && <div className="alert alert-danger">{error}</div>}
      {result && (
        <div className="card mb-4">
          <div className="card-body">
            <h3 className="h5 card-title">예측 결과</h3>
            <p className="text-muted small mb-3">
              {result.model}. OOF R²는 교차적합으로 측정한 신뢰도다.
              R²가 낮은 항목은 참고용으로만 보세요.
              {weakItems.length > 0 &&
                ` (R² 0.2 미만: ${weakItems
                  .map((it) => it.test_item)
                  .join(", ")})`}
            </p>
            {result.warnings.length > 0 && (
              <div className="alert alert-warning">
                {result.warnings.map((w) => (
                  <div key={w}>{w}</div>
                ))}
              </div>
            )}
            <WarningSummary summary={result.summary} />
            <div className="form-check mb-3">
              <input
                className="form-check-input"
                type="checkbox"
                id="predict-form-alert-only"
                checked={alertOnly}
                onChange={(e) => toggleAlertOnly(e.target.checked)}
              />
              <label className="form-check-label" htmlFor="predict-form-alert-only">
                이탈·주의만 보기
              </label>
            </div>
            {(() => {
              const shown = alertOnly
                ? result.items.filter((it) => it.status !== "ok")
                : result.items;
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
                    <tr>
                      <th>항목</th>
                      <th>예측값</th>
                      <th>판정</th>
                      <th>OOF R²</th>
                      <th>학습 R²</th>
                      <th>MAE</th>
                      <th>주요 동인</th>
                    </tr>
                  </thead>
                  <tbody>
                    {shown.map((it) => (
                      <tr key={it.test_item}>
                        <td>{it.test_item}</td>
                        <td>{it.predicted}</td>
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
      )}
    </div>
  );
}
