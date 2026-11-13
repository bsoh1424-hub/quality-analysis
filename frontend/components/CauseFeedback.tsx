"use client";

import { useEffect, useState } from "react";
import {
  getLotCause,
  getLotFeedback,
  getMe,
  postLotFeedback,
  type CauseEstimate,
  type CauseFeedbackItem,
  type FeedbackVerdict,
} from "@/lib/api";

// 원인 추정 피드백: 추정이 맞았는지, 실제 원인이 무엇인지 현장에서 기록한다.
// 미추정 LOT에도 남길 수 있다 (추정 없음 안내 + 실제 원인 입력).
// 작성은 OPERATOR·ADMIN만, VIEWER는 목록만 본다.
const VERDICT_LABEL: Record<FeedbackVerdict, string> = {
  AGREE: "맞다",
  DISAGREE: "틀리다",
  UNSURE: "모르겠다",
};

export default function CauseFeedback({ lotId }: { lotId: string }) {
  const [cause, setCause] = useState<CauseEstimate | null>(null);
  const [items, setItems] = useState<CauseFeedbackItem[]>([]);
  const [role, setRole] = useState<string | null>(null);
  const [verdict, setVerdict] = useState<FeedbackVerdict | "">("");
  const [actualCause, setActualCause] = useState("");
  const [customCause, setCustomCause] = useState("");
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    getLotCause(lotId).then(setCause).catch(() => {});
    getLotFeedback(lotId)
      .then(setItems)
      .catch(() => setError("피드백 목록을 불러올 수 없습니다."));
    getMe().then((m) => setRole(m.role)).catch(() => {});
  }, [lotId]);

  const canWrite = role === "OPERATOR" || role === "ADMIN";
  const candidates = cause?.candidates ?? [];

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!verdict) return;
    const actual =
      verdict === "DISAGREE"
        ? actualCause === "__custom__"
          ? customCause.trim()
          : actualCause
        : undefined;
    if (verdict === "DISAGREE" && !actual) {
      setError("틀리다고 할 때는 실제 원인을 골라주세요.");
      return;
    }
    setSaving(true);
    setError("");
    setDone("");
    try {
      const saved = await postLotFeedback(lotId, {
        verdict,
        actual_cause: actual || undefined,
        comment: comment.trim() || undefined,
      });
      setItems((prev) => [saved, ...prev]);
      setDone("피드백을 저장했습니다.");
      setVerdict("");
      setActualCause("");
      setCustomCause("");
      setComment("");
    } catch {
      setError("피드백 저장에 실패했습니다.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="card mb-4">
      <div className="card-body">
        <h3 className="h5 card-title">추정 피드백</h3>
        {cause && !cause.supported && (
          <p className="text-muted small">
            이 LOT은 원인추정을 지원하지 않습니다. 현장에서 확인한 실제 원인을 남겨주세요.
          </p>
        )}
        {role !== null && !canWrite && (
          <p className="text-muted small mb-0">
            피드백 작성은 OPERATOR 이상만 가능합니다. (현재 역할: {role})
          </p>
        )}
        {canWrite && (
          <form onSubmit={onSubmit}>
            <div className="d-flex gap-2 mb-3">
              {(Object.keys(VERDICT_LABEL) as FeedbackVerdict[]).map((v) => (
                <button
                  key={v}
                  type="button"
                  className={`btn btn-sm ${verdict === v ? "btn-primary" : "btn-outline-primary"}`}
                  onClick={() => {
                    setVerdict(v);
                    setError("");
                  }}
                >
                  {VERDICT_LABEL[v]}
                </button>
              ))}
            </div>
            {verdict === "DISAGREE" && (
              <div className="mb-3">
                <label className="form-label" htmlFor="actual-cause">
                  실제 원인
                </label>
                <select
                  id="actual-cause"
                  className="form-select"
                  value={actualCause}
                  onChange={(e) => setActualCause(e.target.value)}
                >
                  <option value="">선택하세요</option>
                  {candidates.map((c) => (
                    <option key={c.code} value={c.code}>
                      {c.name} ({c.code})
                    </option>
                  ))}
                  <option value="__custom__">직접 입력</option>
                </select>
                {actualCause === "__custom__" && (
                  <input
                    type="text"
                    className="form-control mt-2"
                    placeholder="실제 원인 코드를 입력하세요 (예: OVER_TEMP)"
                    value={customCause}
                    onChange={(e) => setCustomCause(e.target.value)}
                  />
                )}
              </div>
            )}
            <div className="mb-3">
              <label className="form-label" htmlFor="feedback-comment">
                코멘트 (선택)
              </label>
              <textarea
                id="feedback-comment"
                className="form-control"
                rows={2}
                placeholder="현장에서 확인한 내용을 적어주세요"
                value={comment}
                onChange={(e) => setComment(e.target.value)}
              />
            </div>
            <button
              type="submit"
              className="btn btn-primary btn-sm"
              disabled={saving || !verdict}
            >
              {saving ? "저장 중…" : "피드백 저장"}
            </button>
          </form>
        )}
        {error && <div className="alert alert-danger py-2 mt-3">{error}</div>}
        {done && <div className="alert alert-success py-2 mt-3">{done}</div>}
        <h4 className="h6 mt-4">기록된 피드백 ({items.length})</h4>
        {items.length === 0 ? (
          <p className="text-muted small mb-0">아직 기록된 피드백이 없습니다.</p>
        ) : (
          <ul className="list-group">
            {items.map((it) => (
              <li key={it.id} className="list-group-item">
                <strong>{VERDICT_LABEL[it.verdict]}</strong>
                {it.actual_cause ? ` · 실제 원인: ${it.actual_cause}` : ""}
                {it.estimated_cause ? ` · 추정: ${it.estimated_cause}` : ""}
                <span className="text-muted">
                  {" "}— {it.author} · {it.created_at}
                </span>
                {it.comment ? <div className="small mt-1">{it.comment}</div> : null}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
