"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { getLots, type LotListResponse, type LotSummary } from "@/lib/api";

const PAGE_SIZE = 50;

// 불량 유형(품질 쪽) 셀: PASS 행은 "-". 특정됐을 때는 defect_type 표시명,
// UNKNOWN이면 측정 유도 품질 위반 유형, 비어 있으면 "규격 위반 없음"
// (정정된 정의, V13_DESIGN.md §18).
function defectCell(lot: LotSummary): string {
  if (lot.result === "PASS") return "-";
  if (lot.defect_type_name) return lot.defect_type_name;
  if (lot.quality_defect_types.length === 0) return "규격 위반 없음";
  return lot.quality_defect_types.map((t) => t.name).join(" · ");
}

// 원인추정(공정 쪽) 셀: 추정기 1위 후보 표시명. UNKNOWN이면 MME 요인
// ("인적 요인"·"작업 방법"·"환경 요인") 또는 "복합원인". PASS 행은 "-".
// defect_type 코드(MAGNETIC_FOREIGN_MATTER·EXLI_HIGH 같은 불량 유형 코드)가
// 이 칸에 나오면 안 된다 — 원인 코드의 표시명을 쓴다.
function causeCell(lot: LotSummary): string {
  if (lot.result === "PASS") return "-";
  return lot.cause_estimate?.name ?? "-";
}

// LOT 목록 화면: 결과 필터 + 표 + 페이지 이동, 행 클릭 시 상세로 이동
// initialFilter: 대시보드 카드 링크(?result=PASS/FAIL)로 들어올 때의 초기 필터.
// 들어온 뒤에는 화면의 필터 드롭다운으로 바꿀 수 있다.
export default function LotList({ initialFilter = "" }: { initialFilter?: string }) {
  const router = useRouter();
  const [filter, setFilter] = useState(initialFilter);
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<LotListResponse | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    getLots({ result: filter, limit: PAGE_SIZE, offset })
      .then(setData)
      .catch(() => setError("API 서버에 연결할 수 없습니다."));
  }, [filter, offset]);

  const changeFilter = (value: string) => {
    setFilter(value);
    setOffset(0); // 필터를 바꾸면 첫 페이지부터
  };

  if (error) return <div className="alert alert-danger">{error}</div>;
  if (!data) return <p className="text-muted">불러오는 중…</p>;

  const page = offset / PAGE_SIZE + 1;
  const lastPage = offset + PAGE_SIZE >= data.total;

  return (
    <section>
      <div className="d-flex gap-3 align-items-center mb-3">
        <label className="d-flex gap-2 align-items-center mb-0">
          결과 필터
          <select className="form-select w-auto"
                  value={filter} onChange={(e) => changeFilter(e.target.value)}>
            <option value="">전체</option>
            <option value="PASS">PASS</option>
            <option value="FAIL">FAIL</option>
          </select>
        </label>
        <span className="text-muted">총 {data.total}건</span>
      </div>
      <table className="table table-striped table-hover">
        <thead className="table-light">
          <tr>
            <th>LOT</th><th>시작</th><th>종료</th><th>결과</th><th>불량 유형</th><th>원인추정</th>
          </tr>
        </thead>
        <tbody>
          {data.items.map((lot) => (
            <tr key={lot.lot_id} className="clickable"
                onClick={() => router.push(`/lots/${lot.lot_id}`)}>
              <td>{lot.lot_id}</td>
              <td>{lot.started_at}</td>
              <td>{lot.ended_at}</td>
              <td className={lot.result === "FAIL" ? "text-danger fw-bold" : ""}>{lot.result}</td>
              <td>{defectCell(lot)}</td>
              <td>{causeCell(lot)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="d-flex gap-3 align-items-center mt-3">
        <button className="btn btn-outline-primary btn-sm" disabled={offset === 0}
                onClick={() => setOffset(offset - PAGE_SIZE)}>이전</button>
        <span>{page} 페이지</span>
        <button className="btn btn-outline-primary btn-sm" disabled={lastPage}
                onClick={() => setOffset(offset + PAGE_SIZE)}>다음</button>
      </div>
    </section>
  );
}
