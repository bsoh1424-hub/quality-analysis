"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { getLotCause, getSimilarLots, type SimilarLotsResponse } from "@/lib/api";

// 유사 LOT: 원인추정을 못한 LOT과 가장 비슷한 LOT들을 보여준다.
// 추정 가능한 LOT에는 이 섹션을 보여주지 않는다.
export default function SimilarLots({ lotId }: { lotId: string }) {
  const [data, setData] = useState<SimilarLotsResponse | null>(null);
  const [supported, setSupported] = useState<boolean | null>(null);

  useEffect(() => {
    getLotCause(lotId)
      .then((c) => setSupported(c.supported))
      .catch(() => setSupported(true));
  }, [lotId]);

  useEffect(() => {
    if (supported === false) {
      getSimilarLots(lotId).then(setData).catch(() => {});
    }
  }, [supported, lotId]);

  if (supported !== false) return null;
  if (!data) return <p className="text-muted">유사 LOT 찾는 중…</p>;

  return (
    <div className="card mb-4">
      <div className="card-body">
        <h3 className="h5 card-title">유사 LOT</h3>
        <p className="text-muted small mb-3">
          26개 실측 특징이 가장 비슷한 LOT들이다. 비슷한 LOT이 어떻게 됐는지 보면
          이 LOT의 원인을 짐작할 수 있다.
        </p>
        {data.similar.map((s) => (
          <div key={s.lot_id} className="mb-3">
            <h4 className="h6 mb-1">
              <Link href={`/lots/${s.lot_id}`}>{s.lot_id}</Link>{" "}
              <span className={`badge ${s.result === "FAIL" ? "bg-danger" : "bg-success"}`}>
                {s.result}
              </span>{" "}
              <span className="text-muted fw-normal">
                {s.defect_type} · 거리 {s.distance}
              </span>
            </h4>
            <p className="small mb-0">
              가장 다른 특징:{" "}
              {s.top_diffs
                .map(
                  (d) =>
                    `${d.feature} ${d.target_value}${d.unit} → ${d.similar_value}${d.unit} (z 차이 ${d.z_diff})`,
                )
                .join(" · ")}
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}
