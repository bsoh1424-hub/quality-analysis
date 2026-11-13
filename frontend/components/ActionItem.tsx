"use client";

import { useState } from "react";
import Link from "next/link";
import {
  patchAction,
  type ActionMeta,
  type ActionStatus,
  type LotActionItem,
} from "@/lib/api";

// 조치 1건 + 상태 변경 버튼. LOT 상세와 조치 목록에서 함께 쓴다.
// meta에서 라벨을 가져온다 (범주·조치 종류·설비·상태는 서버가 정한다).
export function actionLabels(meta: ActionMeta) {
  const categoryLabel = new Map(
    meta.categories.map((c) => [c.code, c.label]),
  );
  const actionTypeLabel = new Map(
    meta.categories.flatMap((c) =>
      c.action_types.map((t) => [t.code, t.label]),
    ),
  );
  const equipmentLabel = new Map(
    meta.equipments.map((e) => [e.code, e.label]),
  );
  const statusLabel = new Map(meta.statuses.map((s) => [s.code, s.label]));
  return { categoryLabel, actionTypeLabel, equipmentLabel, statusLabel };
}

export type ActionLabelMaps = ReturnType<typeof actionLabels>;

const STATUS_BADGE: Record<ActionStatus, string> = {
  OPEN: "bg-warning text-dark",
  IN_PROGRESS: "bg-primary",
  VERIFIED: "bg-info text-dark",
  CLOSED: "bg-secondary",
};

// 다음 상태 버튼 (허용된 전이만 보여준다).
const NEXT_ACTIONS: {
  from: ActionStatus;
  to: ActionStatus;
  label: string;
  needsVerification?: boolean;
}[] = [
  { from: "OPEN", to: "IN_PROGRESS", label: "진행 중으로" },
  { from: "OPEN", to: "CLOSED", label: "닫기" },
  { from: "IN_PROGRESS", to: "VERIFIED", label: "검증 완료로", needsVerification: true },
  { from: "IN_PROGRESS", to: "OPEN", label: "열림으로 되돌리기" },
  { from: "VERIFIED", to: "CLOSED", label: "닫기" },
];

export default function ActionItem({
  action,
  labels,
  canWrite,
  onUpdated,
}: {
  action: LotActionItem;
  labels: ActionLabelMaps;
  canWrite: boolean;
  onUpdated: (updated: LotActionItem) => void;
}) {
  const [verifying, setVerifying] = useState(false);
  const [verificationText, setVerificationText] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const changeStatus = async (to: ActionStatus, verificationResult?: string) => {
    setBusy(true);
    setError("");
    try {
      const updated = await patchAction(action.id, {
        status: to,
        verification_result: verificationResult,
      });
      onUpdated(updated);
      setVerifying(false);
      setVerificationText("");
    } catch {
      setError("상태 변경에 실패했습니다.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <li className="list-group-item">
      <div className="d-flex justify-content-between align-items-start gap-2">
        <div>
          <strong>
            {labels.categoryLabel.get(action.category) ?? action.category}
            {" · "}
            {labels.actionTypeLabel.get(action.action_type) ?? action.action_type}
          </strong>{" "}
          <span className={`badge ${STATUS_BADGE[action.status]}`}>
            {labels.statusLabel.get(action.status) ?? action.status}
          </span>
          <div className="small mt-1">{action.detail}</div>
          <div className="text-muted small">
            {action.lot_id && (
              <Link href={`/lots/${action.lot_id}`}>{action.lot_id}</Link>
            )}
            {action.equipment
              ? ` · ${labels.equipmentLabel.get(action.equipment) ?? action.equipment}`
              : ""}
            {action.assignee ? ` · 담당: ${action.assignee}` : ""}
            {action.due_date ? ` · 기한: ${action.due_date}` : ""}
            {` · ${action.created_by} · ${action.created_at}`}
          </div>
          {action.verification_result && (
            <div className="small mt-1">
              검증 결과: {action.verification_result}
            </div>
          )}
          {action.estimated_cause && (
            <div className="text-muted small">추정 원인: {action.estimated_cause}</div>
          )}
        </div>
      </div>
      {canWrite && (
        <div className="d-flex gap-2 mt-2 flex-wrap">
          {NEXT_ACTIONS.filter((n) => n.from === action.status).map((n) =>
            n.needsVerification ? (
              <button
                key={n.to}
                type="button"
                className="btn btn-sm btn-outline-primary"
                disabled={busy}
                onClick={() => {
                  setVerifying(true);
                  setError("");
                }}
              >
                {n.label}
              </button>
            ) : (
              <button
                key={n.to}
                type="button"
                className="btn btn-sm btn-outline-primary"
                disabled={busy}
                onClick={() => changeStatus(n.to)}
              >
                {n.label}
              </button>
            ),
          )}
        </div>
      )}
      {verifying && (
        <form
          className="mt-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (!verificationText.trim()) {
              setError("검증 결과를 적어야 합니다.");
              return;
            }
            changeStatus("VERIFIED", verificationText.trim());
          }}
        >
          <label className="form-label small" htmlFor={`verify-${action.id}`}>
            검증 결과 (예: 센서 교체 후 다음 20 LOT 정상)
          </label>
          <div className="d-flex gap-2">
            <input
              id={`verify-${action.id}`}
              type="text"
              className="form-control form-control-sm"
              value={verificationText}
              onChange={(e) => setVerificationText(e.target.value)}
              placeholder="효과가 있었는지 적어주세요"
            />
            <button type="submit" className="btn btn-sm btn-primary" disabled={busy}>
              확인
            </button>
            <button
              type="button"
              className="btn btn-sm btn-outline-secondary"
              onClick={() => {
                setVerifying(false);
                setVerificationText("");
              }}
            >
              취소
            </button>
          </div>
        </form>
      )}
      {error && <div className="alert alert-danger py-1 mt-2 small">{error}</div>}
    </li>
  );
}
