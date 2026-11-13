"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer,
} from "recharts";
import { getStats, type Stats } from "@/lib/api";

// 품질 현황 화면: 집계 카드 + 원인추정 연결 지표 + 불량 유형별 건수 막대 차트
// Recharts는 브라우저 전용이라 "use client" 컴포넌트에서만 쓴다.
// 세부 지표가 있는 카드(전체 LOT·PASS·FAIL·미추정)는 해당 화면으로 가는 링크다.
// Link는 a 태그로 렌더링된다. 불량률·수율·최다 불량 유형·커버리지는
// 전용 상세 화면이 없어서 링크를 걸지 않는다.
export default function QualityStatus() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    getStats().then(setStats).catch(() => setError("API 서버에 연결할 수 없습니다."));
  }, []);

  if (error) return <div className="alert alert-danger">{error}</div>;
  if (!stats) return <p className="text-muted">불러오는 중…</p>;

  return (
    <section>
      <h2 className="h4 mb-3">품질 현황</h2>
      <div className="row g-3 mb-3">
        <div className="col-md-3">
          <Link href="/lots" className="kpi-link text-decoration-none text-body d-block">
            <div className="card"><div className="card-body">
              <div className="text-muted small">전체 LOT</div>
              <div className="fs-2 kpi-value">{stats.total}</div>
            </div></div>
          </Link>
        </div>
        <div className="col-md-3">
          <Link href="/lots?result=pass" className="kpi-link text-decoration-none text-body d-block">
            <div className="card"><div className="card-body">
              <div className="text-muted small">PASS</div>
              <div className="fs-2 kpi-value">{stats.pass}</div>
            </div></div>
          </Link>
        </div>
        <div className="col-md-3">
          <Link href="/lots?result=FAIL" className="kpi-link text-decoration-none text-body d-block">
            <div className="card"><div className="card-body">
              <div className="text-muted small">FAIL</div>
              <div className="fs-2 kpi-value text-danger">{stats.fail}</div>
            </div></div>
          </Link>
        </div>
        <div className="col-md-3">
          <div className="card"><div className="card-body">
            <div className="text-muted small">불량률</div>
            <div className="fs-2 kpi-value text-danger">{stats.fail_rate}%</div>
          </div></div>
        </div>
      </div>
      <div className="row g-3 mb-4">
        <div className="col-md-3">
          <div className="card"><div className="card-body">
            <div className="text-muted small">수율</div>
            <div className="fs-2 kpi-value">{stats.yield_rate}%</div>
          </div></div>
        </div>
        <div className="col-md-3">
          <div className="card"><div className="card-body">
            <div className="text-muted small">최다 불량 유형</div>
            <div className="fs-5 fw-bold">{stats.top_defect?.defect_type ?? "-"}</div>
            <div className="text-muted small">
              {stats.top_defect ? `${stats.top_defect.count}건 · FAIL의 ${stats.top_defect_share}%` : ""}
            </div>
          </div></div>
        </div>
        <div className="col-md-3">
          <div className="card"><div className="card-body">
            <div className="text-muted small">원인 추정 커버리지</div>
            <div className="fs-2 kpi-value">{stats.coverage}%</div>
            <div className="text-muted small">{stats.estimated}/{stats.fail}건 추정 가능</div>
          </div></div>
        </div>
        <div className="col-md-3">
          <Link href="/unknown" className="kpi-link text-decoration-none text-body d-block">
            <div className="card"><div className="card-body">
              <div className="text-muted small">미추정</div>
              <div className="fs-2 kpi-value">{stats.unestimated}건</div>
              <div className="text-muted small">UNKNOWN · 원인 미특정</div>
            </div></div>
          </Link>
        </div>
      </div>
      <div className="card">
        <div className="card-body">
          <h3 className="h5 card-title">불량 유형별 건수</h3>
          <div style={{ width: "100%", height: 320 }}>
            <ResponsiveContainer>
              <BarChart data={stats.by_defect} layout="vertical">
                <XAxis type="number" />
                <YAxis type="category" dataKey="defect_type" width={190} />
                <Tooltip />
                <Bar dataKey="count" fill="#c0392b" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </section>
  );
}
