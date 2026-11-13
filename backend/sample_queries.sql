-- ============================================================
-- Phase 2 검증·연습 쿼리 (mes_quality.db)
-- 실행: sqlite3 mes_quality.db < backend/sample_queries.sql
-- ============================================================

-- Q1. 결과 분포와 불량 유형
SELECT result, COUNT(*) AS lots FROM lots GROUP BY result;
SELECT defect_type, COUNT(*) AS lots FROM lots
WHERE result = 'FAIL' GROUP BY defect_type ORDER BY lots DESC;

-- Q2. 시간 매칭 무결성: 모든 LOT의 공정 행(32개)이
--     lots.started_at ~ ended_at 구간 안에 들어가는가
SELECT COUNT(*) AS bad_lots FROM (
    SELECT p.lot_id
    FROM process_params p JOIN lots l ON l.lot_id = p.lot_id
    GROUP BY p.lot_id
    HAVING COUNT(*) <> 32
        OR MIN(p.ts) < l.started_at OR MAX(p.ts) > l.ended_at
);

-- Q3. 추적(trace-back) 예시: 불량 LOT 하나의 생산 구간을 시간으로 조회해
--     유지존(15~22존) 실측 평균을 PASS 평균과 비교
SELECT l.lot_id, l.defect_type,
       ROUND(AVG(p.furnace_temp), 1) AS hold_temp_avg
FROM lots l JOIN process_params p ON p.lot_id = l.lot_id
WHERE p.zone BETWEEN 15 AND 22
  AND (l.lot_id = 'LOT-0170' OR l.result = 'PASS')
GROUP BY l.lot_id, l.defect_type
ORDER BY hold_temp_avg DESC LIMIT 5;

-- Q4. 품질 패널 뷰 + 규격 이탈 조회 (품질 결과만으로 잡히는 불량)
SELECT test_item, COUNT(*) AS out_of_spec
FROM quality_results
WHERE (spec_min IS NOT NULL AND value < spec_min)
   OR (spec_max IS NOT NULL AND value > spec_max)
GROUP BY test_item ORDER BY out_of_spec DESC;

-- Q5. DOE 분석 예시: Li/TM 설정 수준별 불량률 (U자형 최적 창 확인)
SELECT d.li_ratio_set,
       COUNT(*) AS lots,
       ROUND(100.0 * SUM(l.result = 'FAIL') / COUNT(*), 1) AS fail_pct
FROM lot_doe_settings d JOIN lots l ON l.lot_id = d.lot_id
GROUP BY d.li_ratio_set ORDER BY d.li_ratio_set;
