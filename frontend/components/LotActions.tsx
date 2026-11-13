"use client";

import { useEffect, useState } from "react";
import {
  getActionsMeta,
  getLotActions,
  getMe,
  postLotAction,
  type ActionMeta,
  type LotActionItem,
} from "@/lib/api";
import ActionItem, { actionLabels, type ActionLabelMaps } from "@/components/ActionItem";

// LOT 상세의 조치 섹션: 등록 폼 + 조치 목록.
// 범주 → 조치 종류는 연동 드롭다운 (선택지는 서버 meta에서 가져온다).
// 작성은 OPERATOR·ADMIN만, VIEWER는 목록만 본다.
export default function LotActions({ lotId }: { lotId: string }) {
  const [meta, setMeta] = useState<ActionMeta | null>(null);
  const [labels, setLabels] = useState<ActionLabelMaps | null>(null);
  const [items, setItems] = useState<LotActionItem[]>([]);
  const [role, setRole] = useState<string | null>(null);
  const [category, setCategory] = useState("");
  const [actionType, setActionType] = useState("");
  const [equipment, setEquipment] = useState("");
  const [assignee, setAssignee] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [detail, setDetail] = useState("");
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    getActionsMeta()
      .then((m) => {
        setMeta(m);
        setLabels(actionLabels(m));
      })
      .catch(() => setError("조치 선택지를 불러올 수 없습니다."));
    getLotActions(lotId)
      .then(setItems)
      .catch(() => setError("조치 목록을 불러올 수 없습니다."));
    getMe().then((m) => setRole(m.role)).catch(() => {});
  }, [lotId]);

  const canWrite = role === "OPERATOR" || role === "ADMIN";
  const selectedCategory = meta?.categories.find((c) => c.code === category);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!category || !actionType || !detail.trim()) return;
    setSaving(true);
    setError("");
    setDone("");
    try {
      const saved = await postLotAction(lotId, {
        category,
        action_type: actionType,
        detail: detail.trim(),
        equipment: equipment || undefined,
        assignee: assignee.trim() || undefined,
        due_date: dueDate || undefined,
      });
      setItems((prev) => [saved, ...prev]);
      setDone("조치를 등록했습니다.");
      setCategory("");
      setActionType("");
      setEquipment("");
      setAssignee("");
      setDueDate("");
      setDetail("");
    } catch {
      setError("조치 등록에 실패했습니다.");
    } finally {
      setSaving(false);
    }
  };

  const onUpdated = (updated: LotActionItem) =>
    setItems((prev) => prev.map((it) => (it.id === updated.id ? updated : it)));

  return (
    <div className="card mb-4">
      <div className="card-body">
        <h3 className="h5 card-title">조치 등록</h3>
        {role !== null && !canWrite && (
          <p className="text-muted small mb-0">
            조치 등록은 OPERATOR 이상만 가능합니다. (현재 역할: {role})
          </p>
        )}
        {canWrite && meta && (
          <form onSubmit={onSubmit}>
            <div className="row g-2 mb-2">
              <div className="col-md-3">
                <label className="form-label" htmlFor="action-category">
                  범주 (5M1E)
                </label>
                <select
                  id="action-category"
                  className="form-select"
                  value={category}
                  onChange={(e) => {
                    setCategory(e.target.value);
                    setActionType("");
                  }}
                >
                  <option value="">선택하세요</option>
                  {meta.categories.map((c) => (
                    <option key={c.code} value={c.code}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="col-md-4">
                <label className="form-label" htmlFor="action-type">
                  조치 종류
                </label>
                <select
                  id="action-type"
                  className="form-select"
                  value={actionType}
                  disabled={!selectedCategory}
                  onChange={(e) => setActionType(e.target.value)}
                >
                  <option value="">선택하세요</option>
                  {selectedCategory?.action_types.map((t) => (
                    <option key={t.code} value={t.code}>
                      {t.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="col-md-2">
                <label className="form-label" htmlFor="action-equipment">
                  설비 (선택)
                </label>
                <select
                  id="action-equipment"
                  className="form-select"
                  value={equipment}
                  onChange={(e) => setEquipment(e.target.value)}
                >
                  <option value="">선택 안 함</option>
                  {meta.equipments.map((e) => (
                    <option key={e.code} value={e.code}>
                      {e.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="col-md-3">
                <label className="form-label" htmlFor="action-due-date">
                  기한 (선택)
                </label>
                <input
                  id="action-due-date"
                  type="date"
                  className="form-control"
                  value={dueDate}
                  onChange={(e) => setDueDate(e.target.value)}
                />
              </div>
            </div>
            <div className="mb-2">
              <label className="form-label" htmlFor="action-assignee">
                담당자 (선택)
              </label>
              <input
                id="action-assignee"
                type="text"
                className="form-control"
                placeholder="예: 김기사"
                value={assignee}
                onChange={(e) => setAssignee(e.target.value)}
              />
            </div>
            <div className="mb-3">
              <label className="form-label" htmlFor="action-detail">
                조치 상세
              </label>
              <textarea
                id="action-detail"
                className="form-control"
                rows={2}
                placeholder="무엇을 어떻게 할지 적어주세요"
                value={detail}
                onChange={(e) => setDetail(e.target.value)}
              />
            </div>
            <button
              type="submit"
              className="btn btn-primary btn-sm"
              disabled={saving || !category || !actionType || !detail.trim()}
            >
              {saving ? "등록 중…" : "조치 등록"}
            </button>
          </form>
        )}
        {error && <div className="alert alert-danger py-2 mt-3">{error}</div>}
        {done && <div className="alert alert-success py-2 mt-3">{done}</div>}
        <h4 className="h6 mt-4">등록된 조치 ({items.length})</h4>
        {items.length === 0 ? (
          <p className="text-muted small mb-0">아직 등록된 조치가 없습니다.</p>
        ) : labels ? (
          <ul className="list-group">
            {items.map((it) => (
              <ActionItem
                key={it.id}
                action={it}
                labels={labels}
                canWrite={canWrite}
                onUpdated={onUpdated}
              />
            ))}
          </ul>
        ) : null}
      </div>
    </div>
  );
}
