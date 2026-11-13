"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { getUnknownQueue, type UnknownQueueResponse } from "@/lib/api";

// UNKNOWN 큐: 원인추정을 못한 LOT을 모아본다. 피드백이 없는(미처리) LOT이 먼저,
// 그 안에서는 오래된 LOT부터. LOT 번호를 누르면 상세 페이지로 간다.
export default function UnknownQueue() {
  const [queue, setQueue] = useState<UnknownQueueResponse | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    getUnknownQueue()
      .then(setQueue)
      .catch(() => setError("UNKNOWN 큐를 불러올 수 없습니다."));
  }, []);

  if (error) return <div className="alert alert-danger">{error}</div>;
  if (!queue) return <p className="text-muted">불러오는 중…</p>;

  return (
    <div>
      <h2 className="h4 mb-1">UNKNOWN 큐</h2>
      <p className="text-muted small mb-4">
        원인추정을 못한 LOT {queue.total}건. 피드백이 없는 LOT부터, 오래된 순으로 보여준다.
        LOT 번호를 누르면 상세 페이지에서 유사 LOT을 볼 수 있다.
      </p>
      {queue.items.length === 0 ? (
        <p className="text-muted">미추정 LOT이 없습니다.</p>
      ) : (
        <table className="table table-striped table-hover">
          <thead>
            <tr>
              <th>LOT</th>
              <th>원인추정</th>
              <th>불량 유형</th>
              <th>결과</th>
              <th>종료 시각</th>
              <th>처리 상태</th>
            </tr>
          </thead>
          <tbody>
            {queue.items.map((it) => (
              <tr key={it.lot_id}>
                <td>
                  <Link href={`/lots/${it.lot_id}`}>{it.lot_id}</Link>
                </td>
                <td>{it.cause_estimate?.name ?? "-"}</td>
                <td>
                  {it.quality_defect_types.length === 0 ? (
                    <span className="text-muted">위반 없음</span>
                  ) : (
                    it.quality_defect_types.map((t) => t.name).join(" · ")
                  )}
                </td>
                <td>{it.result}</td>
                <td>{it.ended_at}</td>
                <td>
                  {it.has_feedback ? (
                    <span className="badge bg-success">
                      처리됨 (피드백 {it.feedback_count}건)
                    </span>
                  ) : (
                    <span className="badge bg-warning text-dark">미처리</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
