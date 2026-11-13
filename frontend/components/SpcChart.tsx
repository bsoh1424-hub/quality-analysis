"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { QUALITY_ITEMS, getSpc, type SpcResponse } from "@/lib/api";

const RULE_LABEL: Record<string, string> = {
  beyond_3sigma: "관리한계 이탈",
  run_8: "중심선 같은 쪽 8개 연속",
};

// SPC 관리도: 품질 항목 하나를 시간 순서로 찍는다.
// 중심선은 PASS 평균, 관리한계는 평균 ± 3σ, 규격선(있으면)도 같이 그린다.
// 차트 라이브러리 없이 SVG로 직접 그린다.
export default function SpcChart() {
  const [testItem, setTestItem] = useState("d50_um");
  const [data, setData] = useState<SpcResponse | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setData(null);
    setError("");
    getSpc(testItem)
      .then(setData)
      .catch(() => setError("SPC 데이터를 불러올 수 없습니다."));
  }, [testItem]);

  const label = QUALITY_ITEMS.find((i) => i.key === testItem)?.label ?? testItem;

  const chart = useMemo(() => {
    if (!data || data.points.length === 0) return null;
    const W = 900, H = 360, ML = 70, MR = 20, MT = 16, MB = 32;
    const values = data.points.map((p) => p.value);
    const rawMin = Math.min(data.lcl, ...values, data.spec_min ?? Infinity);
    const rawMax = Math.max(data.ucl, ...values, data.spec_max ?? -Infinity);
    // 값은 음수가 될 수 없어서 축은 0에서 끊는다 (LCL이 음수여도 마찬가지).
    const lo = Math.min(0, rawMin);
    const hi = rawMax * 1.02;
    const x = (i: number) => ML + (i / Math.max(data.n - 1, 1)) * (W - ML - MR);
    const y = (v: number) => MT + (1 - (v - lo) / (hi - lo)) * (H - MT - MB);
    const line = (v: number) => `M ${ML} ${y(v)} L ${W - MR} ${y(v)}`;
    return { W, H, ML, MT, MB, lo, hi, x, y, line };
  }, [data]);

  return (
    <div>
      <h2 className="h4 mb-1">SPC 관리도</h2>
      <p className="text-muted small mb-3">
        품질 항목 하나를 시간 순서로 찍은 개별값 관리도다. 중심선은 PASS LOT 평균,
        관리한계는 평균 ± 3σ다. 빨간 점이 이탈이다.
      </p>
      <div className="mb-3">
        <label htmlFor="spc-item" className="form-label">품질 항목</label>
        <select
          id="spc-item"
          className="form-select"
          style={{ maxWidth: 300 }}
          value={testItem}
          onChange={(e) => setTestItem(e.target.value)}
        >
          {QUALITY_ITEMS.map((it) => (
            <option key={it.key} value={it.key}>{it.label}</option>
          ))}
        </select>
      </div>

      {error && <div className="alert alert-danger">{error}</div>}
      {!data && !error && <p className="text-muted">불러오는 중…</p>}
      {data && chart && (
        <div className="card mb-4">
          <div className="card-body">
            <h3 className="h5 card-title">
              {label} (n={data.n}) — 중심선 {data.center} · UCL {data.ucl} · LCL {data.lcl}
              {data.spec_min !== null && data.spec_max !== null &&
                ` · 규격 ${data.spec_min}~${data.spec_max}`}
            </h3>
            <svg
              viewBox={`0 0 ${chart.W} ${chart.H}`}
              className="w-100"
              role="img"
              aria-label={`${label} 관리도`}
            >
              {/* 규격선 (있으면) */}
              {data.spec_max !== null && (
                <path d={chart.line(data.spec_max)} stroke="#f0ad4e" strokeDasharray="6 4" strokeWidth={1.5} />
              )}
              {data.spec_min !== null && (
                <path d={chart.line(data.spec_min)} stroke="#f0ad4e" strokeDasharray="6 4" strokeWidth={1.5} />
              )}
              {/* 관리한계 */}
              <path d={chart.line(data.ucl)} stroke="#d9534f" strokeDasharray="6 4" strokeWidth={1.5} />
              <path d={chart.line(data.lcl)} stroke="#d9534f" strokeDasharray="6 4" strokeWidth={1.5} />
              {/* 중심선 */}
              <path d={chart.line(data.center)} stroke="#5cb85c" strokeWidth={1.5} />
              {/* 점 */}
              {data.points.map((p) => (
                <circle
                  key={p.lot_id}
                  cx={chart.x(p.index)}
                  cy={chart.y(p.value)}
                  r={p.out_of_control ? 3.5 : 2}
                  fill={p.out_of_control ? "#d9534f" : "#337ab7"}
                />
              ))}
              {/* 축 숫자 */}
              <text x={chart.ML - 8} y={chart.y(data.ucl) + 4} textAnchor="end" fontSize={11}>UCL {data.ucl}</text>
              <text x={chart.ML - 8} y={chart.y(data.center) + 4} textAnchor="end" fontSize={11}>CL {data.center}</text>
              <text x={chart.ML - 8} y={chart.y(data.lcl) + 4} textAnchor="end" fontSize={11}>LCL {data.lcl}</text>
              <text x={chart.ML - 8} y={chart.y(chart.lo) + 4} textAnchor="end" fontSize={11}>{chart.lo}</text>
            </svg>
            <p className="text-muted small mb-0">
              빨간 점선은 관리한계(UCL/LCL), 초록 실선은 중심선, 주황 점선은 규격선이다.
            </p>
          </div>
        </div>
      )}

      {data && (
        <div>
          <h3 className="h5">이탈 LOT ({data.violations.length}건)</h3>
          {data.violations.length === 0 ? (
            <p className="text-muted">이탈이 없습니다.</p>
          ) : (
            <table className="table table-striped table-hover">
              <thead>
                <tr>
                  <th>LOT</th>
                  <th>값</th>
                  <th>이탈 규칙</th>
                </tr>
              </thead>
              <tbody>
                {data.violations.slice(0, 20).map((v, i) => (
                  <tr key={`${v.lot_id}-${v.rule}-${i}`}>
                    <td>
                      <Link href={`/lots/${v.lot_id}`}>{v.lot_id}</Link>
                    </td>
                    <td>{v.value}</td>
                    <td>{RULE_LABEL[v.rule] ?? v.rule}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {data.violations.length > 20 && (
            <p className="text-muted small">처음 20건만 보여준다.</p>
          )}
        </div>
      )}
    </div>
  );
}
