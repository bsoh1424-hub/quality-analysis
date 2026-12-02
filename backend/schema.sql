-- ============================================================
-- 불량 원인 추정 및 품질 예측 분석 프로그램 — DB 스키마 (ARCHITECTURE.md §4 기반)
-- 현재 엔진: SQLite (파일 DB). DDL은 표준 SQL로 작성해
-- Phase 4에서 PostgreSQL로 이전 가능 (차이: equipment_events의 id 자동증가 문법 정도).
--
-- 설계 원칙:
-- 1. "버리지 않는다" — 공정 채널 전부와 DOE 설정값을 함께 적재한다.
-- 2. 정답 분리 — answer_key(원인)와 doe_design의 fault 컬럼은
--    실제 MES에 존재하지 않는 정보라 적재하지 않는다 (데이터 누수 방지).
-- 3. wide 베이스 (2026-11-05 전환) — process_params·quality_results는
--    LOT당 1행의 wide 테이블이다. 존·항목이 컬럼이다.
--    구 long 스키마는 schema_long_legacy.sql에 보존 (v8·seed2 로더용).
-- 4. 유도 가능한 값은 컬럼으로 두지 않는다 — 존별 시각(ts)은
--    시작시각 + (존-0.5)*3분으로 전건 유도되고(2026-11-05 확인, 불일치 0건),
--    판정시각(judged_at)은 종료시각 + 리드타임(24/30h) 규칙으로 유도되며
--    어떤 리더도 쓰지 않는다. 규격(spec)은 항목마다 고정값이라
--    quality_specs 테이블(22행)로 분리했다.
--    v11: quality_specs에 2단계 규격(warn_min·warn_max) 추가.
--    fail은 spec_min·spec_max, warn은 warn_min·warn_max.
-- 5. 자연키 — LOT 단위 테이블은 lot_id를 PK로 쓴다. 대리 id는
--    두지 않는다 (자연키가 애매한 equipment_events만 예외).
-- ============================================================

DROP TABLE IF EXISTS lot_materials;
DROP TABLE IF EXISTS incoming_analysis;
DROP TABLE IF EXISTS incoming_lots;
DROP TABLE IF EXISTS equipment_events;
DROP TABLE IF EXISTS quality_specs;
DROP TABLE IF EXISTS quality_results;
DROP TABLE IF EXISTS lot_doe_settings;
DROP TABLE IF EXISTS lot_lab;
DROP TABLE IF EXISTS process_params;
DROP TABLE IF EXISTS lots;

-- 4.1 LOT 마스터
CREATE TABLE lots (
    lot_id       VARCHAR PRIMARY KEY,
    product      VARCHAR NOT NULL,          -- 예: NCM811
    equipment_id VARCHAR NOT NULL,          -- 생산 라인
    started_at   TIMESTAMP NOT NULL,        -- 투입 시각
    ended_at     TIMESTAMP NOT NULL,        -- 완료 시각
    result       VARCHAR NOT NULL,          -- PASS / FAIL
    defect_type  VARCHAR                    -- 불량 유형 (FAIL인 경우)
);

-- 4.2 공정 파라미터 (MES 시계열, LOT당 1행 wide)
-- 한 행 = 한 LOT의 전 존 스냅샷. 컬럼 {channel}_z01..z32가 존별 실측값이다.
-- set_* 컬럼은 그 LOT의 DOE 설정값 (LOT 내내 일정).
CREATE TABLE process_params (
    lot_id           VARCHAR PRIMARY KEY REFERENCES lots(lot_id),
    equipment_id     VARCHAR NOT NULL,      -- KILN-01
    set_temp_offset  FLOAT,
    set_o2           FLOAT,
    set_speed_factor FLOAT,
    set_feed_rate    FLOAT,
    set_jm_pressure  FLOAT,
    set_jm_feed      FLOAT,
    set_jm_bed       FLOAT,
    set_jm_rpm       FLOAT,
    set_jm_airflow   FLOAT,
    set_jm_time      FLOAT,
    furnace_temp_z01  FLOAT,
    furnace_temp_z02  FLOAT,
    furnace_temp_z03  FLOAT,
    furnace_temp_z04  FLOAT,
    furnace_temp_z05  FLOAT,
    furnace_temp_z06  FLOAT,
    furnace_temp_z07  FLOAT,
    furnace_temp_z08  FLOAT,
    furnace_temp_z09  FLOAT,
    furnace_temp_z10  FLOAT,
    furnace_temp_z11  FLOAT,
    furnace_temp_z12  FLOAT,
    furnace_temp_z13  FLOAT,
    furnace_temp_z14  FLOAT,
    furnace_temp_z15  FLOAT,
    furnace_temp_z16  FLOAT,
    furnace_temp_z17  FLOAT,
    furnace_temp_z18  FLOAT,
    furnace_temp_z19  FLOAT,
    furnace_temp_z20  FLOAT,
    furnace_temp_z21  FLOAT,
    furnace_temp_z22  FLOAT,
    furnace_temp_z23  FLOAT,
    furnace_temp_z24  FLOAT,
    furnace_temp_z25  FLOAT,
    furnace_temp_z26  FLOAT,
    furnace_temp_z27  FLOAT,
    furnace_temp_z28  FLOAT,
    furnace_temp_z29  FLOAT,
    furnace_temp_z30  FLOAT,
    furnace_temp_z31  FLOAT,
    furnace_temp_z32  FLOAT,
    o2_conc_z01  FLOAT,
    o2_conc_z02  FLOAT,
    o2_conc_z03  FLOAT,
    o2_conc_z04  FLOAT,
    o2_conc_z05  FLOAT,
    o2_conc_z06  FLOAT,
    o2_conc_z07  FLOAT,
    o2_conc_z08  FLOAT,
    o2_conc_z09  FLOAT,
    o2_conc_z10  FLOAT,
    o2_conc_z11  FLOAT,
    o2_conc_z12  FLOAT,
    o2_conc_z13  FLOAT,
    o2_conc_z14  FLOAT,
    o2_conc_z15  FLOAT,
    o2_conc_z16  FLOAT,
    o2_conc_z17  FLOAT,
    o2_conc_z18  FLOAT,
    o2_conc_z19  FLOAT,
    o2_conc_z20  FLOAT,
    o2_conc_z21  FLOAT,
    o2_conc_z22  FLOAT,
    o2_conc_z23  FLOAT,
    o2_conc_z24  FLOAT,
    o2_conc_z25  FLOAT,
    o2_conc_z26  FLOAT,
    o2_conc_z27  FLOAT,
    o2_conc_z28  FLOAT,
    o2_conc_z29  FLOAT,
    o2_conc_z30  FLOAT,
    o2_conc_z31  FLOAT,
    o2_conc_z32  FLOAT,
    line_speed_z01  FLOAT,
    line_speed_z02  FLOAT,
    line_speed_z03  FLOAT,
    line_speed_z04  FLOAT,
    line_speed_z05  FLOAT,
    line_speed_z06  FLOAT,
    line_speed_z07  FLOAT,
    line_speed_z08  FLOAT,
    line_speed_z09  FLOAT,
    line_speed_z10  FLOAT,
    line_speed_z11  FLOAT,
    line_speed_z12  FLOAT,
    line_speed_z13  FLOAT,
    line_speed_z14  FLOAT,
    line_speed_z15  FLOAT,
    line_speed_z16  FLOAT,
    line_speed_z17  FLOAT,
    line_speed_z18  FLOAT,
    line_speed_z19  FLOAT,
    line_speed_z20  FLOAT,
    line_speed_z21  FLOAT,
    line_speed_z22  FLOAT,
    line_speed_z23  FLOAT,
    line_speed_z24  FLOAT,
    line_speed_z25  FLOAT,
    line_speed_z26  FLOAT,
    line_speed_z27  FLOAT,
    line_speed_z28  FLOAT,
    line_speed_z29  FLOAT,
    line_speed_z30  FLOAT,
    line_speed_z31  FLOAT,
    line_speed_z32  FLOAT,
    ambient_humidity_z01  FLOAT,
    ambient_humidity_z02  FLOAT,
    ambient_humidity_z03  FLOAT,
    ambient_humidity_z04  FLOAT,
    ambient_humidity_z05  FLOAT,
    ambient_humidity_z06  FLOAT,
    ambient_humidity_z07  FLOAT,
    ambient_humidity_z08  FLOAT,
    ambient_humidity_z09  FLOAT,
    ambient_humidity_z10  FLOAT,
    ambient_humidity_z11  FLOAT,
    ambient_humidity_z12  FLOAT,
    ambient_humidity_z13  FLOAT,
    ambient_humidity_z14  FLOAT,
    ambient_humidity_z15  FLOAT,
    ambient_humidity_z16  FLOAT,
    ambient_humidity_z17  FLOAT,
    ambient_humidity_z18  FLOAT,
    ambient_humidity_z19  FLOAT,
    ambient_humidity_z20  FLOAT,
    ambient_humidity_z21  FLOAT,
    ambient_humidity_z22  FLOAT,
    ambient_humidity_z23  FLOAT,
    ambient_humidity_z24  FLOAT,
    ambient_humidity_z25  FLOAT,
    ambient_humidity_z26  FLOAT,
    ambient_humidity_z27  FLOAT,
    ambient_humidity_z28  FLOAT,
    ambient_humidity_z29  FLOAT,
    ambient_humidity_z30  FLOAT,
    ambient_humidity_z31  FLOAT,
    ambient_humidity_z32  FLOAT,
    pressure_z01  FLOAT,
    pressure_z02  FLOAT,
    pressure_z03  FLOAT,
    pressure_z04  FLOAT,
    pressure_z05  FLOAT,
    pressure_z06  FLOAT,
    pressure_z07  FLOAT,
    pressure_z08  FLOAT,
    pressure_z09  FLOAT,
    pressure_z10  FLOAT,
    pressure_z11  FLOAT,
    pressure_z12  FLOAT,
    pressure_z13  FLOAT,
    pressure_z14  FLOAT,
    pressure_z15  FLOAT,
    pressure_z16  FLOAT,
    pressure_z17  FLOAT,
    pressure_z18  FLOAT,
    pressure_z19  FLOAT,
    pressure_z20  FLOAT,
    pressure_z21  FLOAT,
    pressure_z22  FLOAT,
    pressure_z23  FLOAT,
    pressure_z24  FLOAT,
    pressure_z25  FLOAT,
    pressure_z26  FLOAT,
    pressure_z27  FLOAT,
    pressure_z28  FLOAT,
    pressure_z29  FLOAT,
    pressure_z30  FLOAT,
    pressure_z31  FLOAT,
    pressure_z32  FLOAT
);

-- LOT별 DOE 설계표 (설정값 원본 — process_params의 set_*와 같은 값의 정규형)
CREATE TABLE lot_doe_settings (
    lot_id       VARCHAR PRIMARY KEY REFERENCES lots(lot_id),
    temp_offset  FLOAT,
    o2_set       FLOAT,
    li_ratio_set FLOAT,
    speed_factor FLOAT,
    feed_set     FLOAT,
    mixer_set    FLOAT,
    jm_pressure  FLOAT,
    jm_feed      FLOAT,
    jm_bed       FLOAT,
    jm_rpm       FLOAT,
    jm_airflow   FLOAT,
    jm_time      FLOAT
);

-- LOT 랩값 (v14 신규 — LIMS 실측값, LOT당 1행)
-- 존별이 아니라 LOT 단위라 process_params가 아니라 별도 테이블이다.
-- li_ratio: 혼합품 Li/메탈비 실측. na/fe/cu: ICP 단일값.
-- mix_li_std: 혼합 종료·공급 직전 혼합품 5회 샘플링 Li/메탈비 표준편차 (편석 근거).
CREATE TABLE lot_lab (
    lot_id       VARCHAR PRIMARY KEY REFERENCES lots(lot_id),
    li_ratio     FLOAT,   -- Li 투입비 실측 (LOT 단위)
    na_ppm       FLOAT,   -- Na 농도 (ICP)
    fe_ppb       FLOAT,   -- Fe 농도 (ICP)
    cu_ppb       FLOAT,   -- Cu 농도 (ICP)
    mix_li_std   FLOAT    -- 혼합품 Li/메탈비 산포 (5회 샘플링 표준편차)
);

-- v15 신규 — 원료 입고 (전구체·LiOH). 입고검사 통과 전제(규격 내 변동만).
-- incoming_lots: 원료 LOT 마스터 (1행 = 원료 LOT 1개).
--   전구체 500개(P-001..P-500), LiOH 200개(L-001..L-200).
--   순차 블록 배정: 전구체 1 LOT→생산 LOT 4개, LiOH 1 LOT→생산 LOT 10개.
CREATE TABLE incoming_lots (
    material_lot_id VARCHAR PRIMARY KEY,   -- 예: P-001 (전구체), L-001 (LiOH)
    material_type   VARCHAR NOT NULL,      -- precursor / lioh
    received_date   DATE NOT NULL,         -- 입고일
    supplier        VARCHAR,               -- 공급사 (가상)
    batch_kg        FLOAT                  -- 입고량 (kg, GB 배치 상한 10t)
);

-- 입고 분석 결과 (원료 LOT당 1행). 전구체·LiOH 컬럼을 접두사로 구분한다.
-- 전구체는 리튬 없음(Ni-Co-Mn 수산화물). Li는 LiOH에서만 옴.
-- 규격: 전구체 GB/T 26300-2020 + Heeger 공급사 스펙, LiOH GB/T 26008-2020 D1.
-- prec_* : 전구체만 채움. lioh_* : LiOH만 채움. 나머지는 NULL.
CREATE TABLE incoming_analysis (
    material_lot_id VARCHAR PRIMARY KEY REFERENCES incoming_lots(material_lot_id),
    material_type   VARCHAR NOT NULL,      -- precursor / lioh
    prec_ni_wt_pct  FLOAT,   -- 전구체 Ni (wt%, H811 49.8–51.8)
    prec_co_wt_pct  FLOAT,   -- 전구체 Co (wt%, H811 6.0–6.7)
    prec_mn_wt_pct  FLOAT,   -- 전구체 Mn (wt%, H811 5.6–6.3)
    prec_d50_um     FLOAT,   -- 전구체 D50 (µm, 8–12)
    prec_span       FLOAT,   -- 전구체 span (0.60–1.30)
    prec_tap_density FLOAT,  -- 전구체 탭밀도 (g/mL, 1.9–2.4)
    prec_bet        FLOAT,   -- 전구체 BET (m2/g, 4–10)
    prec_moisture_pct FLOAT, -- 전구체 수분 (%, 0.05–0.5)
    prec_fe_ppm     FLOAT,   -- 전구체 Fe (ppm, ≤20)
    prec_cu_ppm     FLOAT,   -- 전구체 Cu (ppm, ≤20)
    prec_na_ppm     FLOAT,   -- 전구체 Na (ppm, ≤100)
    prec_so4_ppm    FLOAT,   -- 전구체 황산염 (ppm, ≤3000)
    prec_mag_ppb    FLOAT,   -- 전구체 자성이물 (ppb, ≤100)
    lioh_assay_pct  FLOAT,   -- LiOH 순도 (LiOH %, 56.5–57.1)
    lioh_co3_ppm    FLOAT,   -- LiOH 탄산염 (ppm, D1 ≤4000)
    lioh_na_ppm     FLOAT,   -- LiOH Na (ppm, D1 ≤50)
    lioh_k_ppm      FLOAT,   -- LiOH K (ppm, D1 ≤30)
    lioh_ca_ppm     FLOAT,   -- LiOH Ca (ppm, D1 ≤20)
    lioh_fe_ppm     FLOAT,   -- LiOH Fe (ppm, ≤7)
    lioh_mag_ppb    FLOAT,   -- LiOH 자성이물 (ppb, ≤50)
    lioh_d50_um     FLOAT    -- LiOH D50 (µm, 4–22)
);

-- 생산 LOT ↔ 원료 LOT 연결 (순차 블록 배정: 전구체 1 LOT→생산 4개, LiOH 1 LOT→생산 10개)
CREATE TABLE lot_materials (
    lot_id          VARCHAR NOT NULL REFERENCES lots(lot_id),
    material_lot_id VARCHAR NOT NULL REFERENCES incoming_lots(material_lot_id),
    material_type   VARCHAR NOT NULL,      -- precursor / lioh
    PRIMARY KEY (lot_id, material_type)
);

-- 4.3 제품 분석 결과 (LOT당 1행 wide — 분석 항목이 컬럼)
CREATE TABLE quality_results (
    lot_id           VARCHAR PRIMARY KEY REFERENCES lots(lot_id),
    pre_mill_d50_um          FLOAT,
    d50_um                   FLOAT,
    fines_pct                FLOAT,
    bet_m2g                  FLOAT,
    li2co3_ppm               FLOAT,
    lioh_ppm                 FLOAT,
    moisture_ppm             FLOAT,
    xrd_a_axis               FLOAT,
    xrd_c_axis               FLOAT,
    xrd_i003_i104            FLOAT,
    li_ni_mixing_pct         FLOAT,
    grain_size_nm            FLOAT,
    eds_ni_pct               FLOAT,
    eds_co_pct               FLOAT,
    eds_mn_pct               FLOAT,
    eds_ni_std               FLOAT,
    sem_single_pct           FLOAT,
    fe_mag_ppb               FLOAT,
    cu_ppb                   FLOAT,
    psd_span                 FLOAT,
    discharge_capacity_mah_g FLOAT,
    initial_efficiency_pct   FLOAT
);

-- 분석 항목별 규격 (항목마다 고정값)
-- v11: 2단계 규격. fail은 spec_min·spec_max, warn은 warn_min·warn_max.
-- (경고 밴드: warn 밖·fail 안. warn이 없는 항목은 warn 열이 NULL이다.)
CREATE TABLE quality_specs (
    test_item VARCHAR PRIMARY KEY,
    spec_min  FLOAT,                        -- 규격 하한 (있는 항목만)
    spec_max  FLOAT,                        -- 규격 상한 (있는 항목만)
    warn_min  FLOAT,                        -- 경고 하한 (있는 항목만)
    warn_max  FLOAT                         -- 경고 상한 (있는 항목만)
);

-- 4.4 설비 알람/이벤트 이력
CREATE TABLE equipment_events (
    id           INTEGER PRIMARY KEY,
    lot_id       VARCHAR REFERENCES lots(lot_id),
    equipment_id VARCHAR NOT NULL,
    zone         INTEGER,
    ts           TIMESTAMP NOT NULL,
    event_type   VARCHAR,                   -- ALARM 등
    code         VARCHAR,
    message      VARCHAR,
    released_by  VARCHAR,                   -- 해제 담당자 (수동 해제 시)
    released_at  TIMESTAMP                  -- 해제 시각
);
