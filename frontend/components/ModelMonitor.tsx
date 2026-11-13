"use client";

import { useEffect, useRef, useState } from "react";
import {
  getMe,
  getModelMetrics,
  getModelMonitoring,
  getModelRetrainStatus,
  getModelVersions,
  postModelRetrain,
  postModelRollback,
  warningAccuracy,
  type ModelMetrics,
  type ModelMonitoring,
  type ModelVersions,
  type RetrainJob,
} from "@/lib/api";

// 모델 관리 화면 (v13 MLOps).
// - 모니터링: 최근 LOT 100건 드리프트(학습 범위 밖 비율), 커버리지, OOF 경고율.
// - 성능: OOF(학습용 1,600건)·테스트 1회 측정·학습 R²·간격·경고 재현율/정밀도.
// - 버전 이력: Spring DB의 재학습 기록 + FastAPI 백업 목록.
// - 재학습(ADMIN): 트리거 → 폴링 → 게이트 통과 시 교체, 거부 시 현행 유지.
// - 롤백(ADMIN): 백업된 이전 버전으로 복원.
export default function ModelMonitor() {
  const [metrics, setMetrics] = useState<ModelMetrics | null>(null);
  const [monitoring, setMonitoring] = useState<ModelMonitoring | null>(null);
  const [versions, setVersions] = useState<ModelVersions | null>(null);
  const [isAdmin, setIsAdmin] = useState(false);
  const [error, setError] = useState("");
  const [loadFailed, setLoadFailed] = useState(false);
  const [job, setJob] = useState<RetrainJob | null>(null);
  const [busy, setBusy] = useState(false);
  const [rollbackMsg, setRollbackMsg] = useState("");
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const loadAll = () => {
    // 초기 로딩 실패 추적: 세 호출이 전부 실패하면 로딩 문구 대신 에러 알림을
    // 보여준다. 일부만 실패하면 로딩된 섹션은 그대로 보여준다.
    // (getMe 실패는 건드리지 않는다 — ADMIN 여부만 정하는 호출이다.)
    setLoadFailed(false);
    Promise.allSettled([
      getModelMetrics().then(setMetrics),
      getModelMonitoring().then(setMonitoring),
      getModelVersions().then(setVersions),
    ]).then((results) => {
      if (results.every((r) => r.status === "rejected")) {
        setLoadFailed(true);
      }
    });
    getMe()
      .then((me) => setIsAdmin(me.role === "ADMIN"))
      .catch(() => undefined);
  };

  useEffect(() => {
    loadAll();
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);

  const stopPolling = () => {
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  };

  const pollJob = (jobId: string) => {
    stopPolling();
    pollRef.current = setInterval(() => {
      getModelRetrainStatus(jobId)
        .then((j) => {
          setJob(j);
          if (j.status !== "RUNNING") {
            stopPolling();
            setBusy(false);
            loadAll();
          }
        })
        .catch(() => undefined);
    }, 10000);
  };

  const onRetrain = async () => {
    if (!window.confirm("재학습을 시작할까요? 현재 DB 데이터로 다시 학습하고, OOF 게이트를 통과해야 교체됩니다. 몇 분 걸립니다.")) {
      return;
    }
    setBusy(true);
    setError("");
    setRollbackMsg("");
    try {
      const j = await postModelRetrain("수동 재학습 (모델 관리 페이지)");
      setJob(j);
      pollJob(j.job_id);
    } catch {
      setError("재학습 트리거에 실패했습니다.");
      setBusy(false);
    }
  };

  const onRollback = async (version: string) => {
    if (!window.confirm(`${version}로 롤백할까요? 현행 모델이 백업 버전으로 교체됩니다.`)) {
      return;
    }
    setBusy(true);
    setError("");
    try {
      const r = await postModelRollback(version);
      setRollbackMsg(r.message);
      loadAll();
    } catch {
      setError("롤백에 실패했습니다.");
    } finally {
      setBusy(false);
    }
  };

  if (!metrics && !monitoring && !versions) {
    if (loadFailed) {
      return (
        <div className="alert alert-danger">
          모델 정보를 불러올 수 없습니다.
        </div>
      );
    }
    return <p className="text-muted">모델 정보 불러오는 중…</p>;
  }

  return (
    <div>
      <h2 className="h4 mb-1">모델 관리</h2>
      <p className="text-muted small mb-4">
        예측 모델(RandomForest) 모니터링·성능·버전 이력. 현행 버전:{" "}
        {versions?.current ?? metrics?.model_version ?? "-"}.
        재학습은 ADMIN만 트리거할 수 있고, 교체 전 OOF 게이트
        (새 OOF·테스트 평균 R²이 기존보다 0.02 이상 떨어지면 거부)를 거친다.
      </p>
      {error && <div className="alert alert-danger">{error}</div>}
      {rollbackMsg && <div className="alert alert-success">{rollbackMsg}</div>}

      {monitoring && (
        <div className="card mb-4">
          <div className="card-body">
            <h3 className="h5 card-title">모니터링</h3>
            <ul className="mb-0">
              <li>
                최근 LOT {monitoring.recent_lots}건 드리프트(학습 범위 밖 비율):{" "}
                {monitoring.drift.out_of_range_ratio}
                {monitoring.drift.top_features.length > 0
                  ? ` — ${monitoring.drift.top_features
                      .map((f) => `${f.feature} ${f.count}건`)
                      .join(", ")}`
                  : " — 범위 밖 특성 없음"}
              </li>
              <li>
                예측 커버리지: {monitoring.coverage.estimated}/
                {monitoring.coverage.failed}건 (
                {monitoring.coverage.coverage_rate}%)
              </li>
              <li>
                OOF 경고율: {monitoring.warning_rate_oof.warned_lots}/
                {monitoring.warning_rate_oof.n}건 (
                {monitoring.warning_rate_oof.rate}) — 그중 실제 FAIL{" "}
                {monitoring.warning_rate_oof.warned_fail}건
              </li>
              <li>
                OOF 평균 R² (Fe/Cu 제외): {monitoring.oof_mean_r2_excl_fe_cu} ·
                테스트 평균 R² (Fe/Cu 제외):{" "}
                {monitoring.test_mean_r2_excl_fe_cu ?? "-"}
              </li>
            </ul>
            <p className="text-muted small mb-0 mt-2">
              정적 가상 데이터라 드리프트는 0에 가깝게 나올 수밖에 없다.
              이 화면은 모니터링이 "동작하는지" 확인하는 용도다.
            </p>
          </div>
        </div>
      )}

      {metrics && (
        <div className="card mb-4">
          <div className="card-body">
            <h3 className="h5 card-title">모델 성능</h3>
            <p className="text-muted small mb-3">
              OOF 평균 R² {metrics.oof.mean_r2} (Fe/Cu 제외{" "}
              {metrics.oof.mean_r2_excl_fe_cu}), 평균 학습 R²{" "}
              {metrics.oof.mean_train_r2 ?? "-"} (Fe/Cu 제외{" "}
              {metrics.oof.mean_train_r2_excl_fe_cu ?? "-"}) — 학습 R²과 OOF
              R²의 간격이 과적합의 크기다. 테스트 1회 측정 평균 R²{" "}
              {metrics.test.mean_r2} (Fe/Cu 제외{" "}
              {metrics.test.mean_r2_excl_fe_cu}).
            </p>
            <table className="table table-sm mb-0">
              <thead>
                <tr>
                  <th>항목</th>
                  <th>OOF R²</th>
                  <th>학습 R²</th>
                  <th>간격</th>
                  <th>OOF MAE</th>
                  <th>테스트 R²</th>
                  <th>테스트 MAE</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(metrics.oof.items).map(([item, m]) => (
                  <tr key={item}>
                    <td>{item}</td>
                    <td>{m.r2 ?? "-"}</td>
                    <td>{m.train_r2 ?? "-"}</td>
                    <td>{m.gap ?? "-"}</td>
                    <td>{m.mae ?? "-"}</td>
                    <td>{metrics.test.items[item]?.r2 ?? "-"}</td>
                    <td>{metrics.test.items[item]?.mae ?? "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {metrics?.warnings && (
        <div className="card mb-4">
          <div className="card-body">
            <h3 className="h5 card-title">예측 경고 성능</h3>
            <p className="text-muted small mb-2">
              {metrics.warnings.definition}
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
                  <td>{metrics.warnings.oof_train.recall}</td>
                  <td>{metrics.warnings.oof_train.precision}</td>
                  <td>{warningAccuracy(metrics.warnings.oof_train.counts)}</td>
                  <td>{metrics.warnings.oof_train.false_warning_rate}</td>
                  <td>
                    {metrics.warnings.oof_train.counts.tp} /{" "}
                    {metrics.warnings.oof_train.counts.fp} /{" "}
                    {metrics.warnings.oof_train.counts.fn} /{" "}
                    {metrics.warnings.oof_train.counts.tn}
                  </td>
                </tr>
                <tr>
                  <td>테스트 (400건)</td>
                  <td>{metrics.warnings.test.recall}</td>
                  <td>{metrics.warnings.test.precision}</td>
                  <td>{warningAccuracy(metrics.warnings.test.counts)}</td>
                  <td>{metrics.warnings.test.false_warning_rate}</td>
                  <td>
                    {metrics.warnings.test.counts.tp} /{" "}
                    {metrics.warnings.test.counts.fp} /{" "}
                    {metrics.warnings.test.counts.fn} /{" "}
                    {metrics.warnings.test.counts.tn}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="card mb-4">
        <div className="card-body">
          <h3 className="h5 card-title">재학습 · 롤백</h3>
          {!isAdmin && (
            <p className="text-muted small mb-0">
              재학습 트리거와 롤백은 ADMIN만 할 수 있습니다. 현재 계정은
              ADMIN이 아닙니다.
            </p>
          )}
          {isAdmin && (
            <>
              <button
                type="button"
                className="btn btn-primary mb-3"
                onClick={() => void onRetrain()}
                disabled={busy}
              >
                {busy ? "재학습 진행 중…" : "재학습 시작"}
              </button>
              {job && (
                <div className="alert alert-info">
                  <div>
                    잡 {job.job_id.slice(0, 8)}… 상태: {job.status}
                    {job.new_version ? ` → 새 버전 ${job.new_version}` : ""}
                  </div>
                  {job.gate && (
                    <div>
                      게이트: OOF {job.gate.oof_excl} (기존{" "}
                      {job.gate.oof_excl_old}) · 테스트 {job.gate.test_excl}{" "}
                      (기존 {job.gate.test_excl_old ?? "-"}) —{" "}
                      {job.gate.passed ? "통과" : "거부"}
                    </div>
                  )}
                  {job.message && <div>{job.message}</div>}
                </div>
              )}
              {versions && versions.backups.length > 0 && (
                <div>
                  <p className="text-muted small mb-2">
                    백업된 이전 버전 (롤백 가능):
                  </p>
                  {versions.backups.map((v) => (
                    <button
                      key={v}
                      type="button"
                      className="btn btn-outline-secondary btn-sm me-2 mb-2"
                      onClick={() => void onRollback(v)}
                      disabled={busy || v === versions.current}
                    >
                      {v}로 롤백
                    </button>
                  ))}
                </div>
              )}
            </>
          )}
        </div>
      </div>

      {versions && versions.history.length > 0 && (
        <div className="card mb-4">
          <div className="card-body">
            <h3 className="h5 card-title">버전 이력</h3>
            <table className="table table-sm mb-0">
              <thead>
                <tr>
                  <th>버전</th>
                  <th>상태</th>
                  <th>트리거</th>
                  <th>OOF R²</th>
                  <th>테스트 R²</th>
                  <th>게이트</th>
                  <th>시간</th>
                </tr>
              </thead>
              <tbody>
                {versions.history.map((h) => (
                  <tr key={h.id}>
                    <td>{h.version ?? "-"}</td>
                    <td>{h.status}</td>
                    <td>{h.triggered_by}</td>
                    <td>{h.oof_r2_excl ?? "-"}</td>
                    <td>{h.test_r2_excl ?? "-"}</td>
                    <td>
                      {h.gate_passed === null
                        ? "-"
                        : h.gate_passed
                          ? "통과"
                          : "거부"}
                    </td>
                    <td>{h.created_at}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
