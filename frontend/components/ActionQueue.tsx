"use client";

import { useEffect, useState } from "react";
import {
  getActionQueue,
  getActionsMeta,
  getMe,
  type ActionMeta,
  type LotActionItem,
} from "@/lib/api";
import ActionItem, { actionLabels, type ActionLabelMaps } from "@/components/ActionItem";

// 조치 목록 페이지: "지금 열려 있는 조치" 큐.
// 상태 순서(열림 → 진행 중 → 검증 완료 → 닫음)로 정렬된다 (서버에서 정렬).
export default function ActionQueue() {
  const [meta, setMeta] = useState<ActionMeta | null>(null);
  const [labels, setLabels] = useState<ActionLabelMaps | null>(null);
  const [items, setItems] = useState<LotActionItem[]>([]);
  const [role, setRole] = useState<string | null>(null);
  const [status, setStatus] = useState("");
  const [category, setCategory] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    getActionsMeta()
      .then((m) => {
        setMeta(m);
        setLabels(actionLabels(m));
      })
      .catch(() => setError("조치 선택지를 불러올 수 없습니다."));
    getMe().then((m) => setRole(m.role)).catch(() => {});
  }, []);

  useEffect(() => {
    getActionQueue(status, category)
      .then(setItems)
      .catch(() => setError("조치 목록을 불러올 수 없습니다."));
  }, [status, category]);

  const canWrite = role === "OPERATOR" || role === "ADMIN";
  const onUpdated = (updated: LotActionItem) =>
    setItems((prev) => prev.map((it) => (it.id === updated.id ? updated : it)));

  const openCount = items.filter((it) => it.status === "OPEN").length;

  return (
    <section>
      <h2 className="h4">조치 목록</h2>
      <p className="text-muted">
        추정 → 조치 → 검증 루프. 열려 있는 조치 {openCount}건이 목록에 떠 있습니다.
      </p>
      {meta && (
        <div className="d-flex gap-2 mb-3">
          <select
            className="form-select"
            style={{ maxWidth: "12rem" }}
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            aria-label="상태 필터"
          >
            <option value="">상태: 전체</option>
            {meta.statuses.map((s) => (
              <option key={s.code} value={s.code}>
                {s.label}
              </option>
            ))}
          </select>
          <select
            className="form-select"
            style={{ maxWidth: "12rem" }}
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            aria-label="범주 필터"
          >
            <option value="">범주: 전체</option>
            {meta.categories.map((c) => (
              <option key={c.code} value={c.code}>
                {c.label}
              </option>
            ))}
          </select>
        </div>
      )}
      {error && <div className="alert alert-danger py-2">{error}</div>}
      {items.length === 0 ? (
        <p className="text-muted">조치가 없습니다.</p>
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
    </section>
  );
}
