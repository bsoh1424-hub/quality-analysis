-- ============================================================
-- 불량 원인 추정 및 품질 예측 분석 프로그램 — DB 스키마 (MariaDB 방언)
-- 2026-10-23 사용자 결정: 최종 DB는 MariaDB (학습 스택 matgipv1와 통일).
-- 구조·설계 원칙은 schema.sql(SQLite 작업 사본)과 동일하다.
-- 2026-11-05 long → wide 전환이 이 파일에도 반영됐다.
-- MariaDB 방언 차이만 반영:
--   - 자동증가: BIGINT AUTO_INCREMENT
--   - 시각 컬럼: TIMESTAMP의 자동 갱신 기본동작을 피해 DATETIME 사용
--   - 한글 메시지 저장을 위해 utf8mb4 / InnoDB 명시
-- 사용법: 먼저 빈 DB를 만들고 이 파일을 실행한다.
--   CREATE DATABASE mes_quality DEFAULT CHARSET utf8mb4;
--   mysql -u <user> -p mes_quality < schema_mariadb.sql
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

-- LOT 마스터
CREATE TABLE lots (
    lot_id       VARCHAR(20) PRIMARY KEY,
    product      VARCHAR(50) NOT NULL,
    equipment_id VARCHAR(50) NOT NULL,
    started_at   DATETIME NOT NULL,
    ended_at     DATETIME NOT NULL,
    result       VARCHAR(10) NOT NULL,
    defect_type  VARCHAR(50) NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 공정 파라미터 (LOT당 1행 wide — 존별 채널 컬럼)
CREATE TABLE process_params (
    lot_id           VARCHAR(20) NOT NULL,
    equipment_id     VARCHAR(50) NOT NULL,
    set_temp_offset  DOUBLE,
    set_o2           DOUBLE,
    set_speed_factor DOUBLE,
    set_feed_rate    DOUBLE,
    set_jm_pressure  DOUBLE,
    set_jm_feed      DOUBLE,
    set_jm_bed       DOUBLE,
    set_jm_rpm       DOUBLE,
    set_jm_airflow   DOUBLE,
    set_jm_time      DOUBLE,
    furnace_temp_z01  DOUBLE,
    furnace_temp_z02  DOUBLE,
    furnace_temp_z03  DOUBLE,
    furnace_temp_z04  DOUBLE,
    furnace_temp_z05  DOUBLE,
    furnace_temp_z06  DOUBLE,
    furnace_temp_z07  DOUBLE,
    furnace_temp_z08  DOUBLE,
    furnace_temp_z09  DOUBLE,
    furnace_temp_z10  DOUBLE,
    furnace_temp_z11  DOUBLE,
    furnace_temp_z12  DOUBLE,
    furnace_temp_z13  DOUBLE,
    furnace_temp_z14  DOUBLE,
    furnace_temp_z15  DOUBLE,
    furnace_temp_z16  DOUBLE,
    furnace_temp_z17  DOUBLE,
    furnace_temp_z18  DOUBLE,
    furnace_temp_z19  DOUBLE,
    furnace_temp_z20  DOUBLE,
    furnace_temp_z21  DOUBLE,
    furnace_temp_z22  DOUBLE,
    furnace_temp_z23  DOUBLE,
    furnace_temp_z24  DOUBLE,
    furnace_temp_z25  DOUBLE,
    furnace_temp_z26  DOUBLE,
    furnace_temp_z27  DOUBLE,
    furnace_temp_z28  DOUBLE,
    furnace_temp_z29  DOUBLE,
    furnace_temp_z30  DOUBLE,
    furnace_temp_z31  DOUBLE,
    furnace_temp_z32  DOUBLE,
    o2_conc_z01  DOUBLE,
    o2_conc_z02  DOUBLE,
    o2_conc_z03  DOUBLE,
    o2_conc_z04  DOUBLE,
    o2_conc_z05  DOUBLE,
    o2_conc_z06  DOUBLE,
    o2_conc_z07  DOUBLE,
    o2_conc_z08  DOUBLE,
    o2_conc_z09  DOUBLE,
    o2_conc_z10  DOUBLE,
    o2_conc_z11  DOUBLE,
    o2_conc_z12  DOUBLE,
    o2_conc_z13  DOUBLE,
    o2_conc_z14  DOUBLE,
    o2_conc_z15  DOUBLE,
    o2_conc_z16  DOUBLE,
    o2_conc_z17  DOUBLE,
    o2_conc_z18  DOUBLE,
    o2_conc_z19  DOUBLE,
    o2_conc_z20  DOUBLE,
    o2_conc_z21  DOUBLE,
    o2_conc_z22  DOUBLE,
    o2_conc_z23  DOUBLE,
    o2_conc_z24  DOUBLE,
    o2_conc_z25  DOUBLE,
    o2_conc_z26  DOUBLE,
    o2_conc_z27  DOUBLE,
    o2_conc_z28  DOUBLE,
    o2_conc_z29  DOUBLE,
    o2_conc_z30  DOUBLE,
    o2_conc_z31  DOUBLE,
    o2_conc_z32  DOUBLE,
    line_speed_z01  DOUBLE,
    line_speed_z02  DOUBLE,
    line_speed_z03  DOUBLE,
    line_speed_z04  DOUBLE,
    line_speed_z05  DOUBLE,
    line_speed_z06  DOUBLE,
    line_speed_z07  DOUBLE,
    line_speed_z08  DOUBLE,
    line_speed_z09  DOUBLE,
    line_speed_z10  DOUBLE,
    line_speed_z11  DOUBLE,
    line_speed_z12  DOUBLE,
    line_speed_z13  DOUBLE,
    line_speed_z14  DOUBLE,
    line_speed_z15  DOUBLE,
    line_speed_z16  DOUBLE,
    line_speed_z17  DOUBLE,
    line_speed_z18  DOUBLE,
    line_speed_z19  DOUBLE,
    line_speed_z20  DOUBLE,
    line_speed_z21  DOUBLE,
    line_speed_z22  DOUBLE,
    line_speed_z23  DOUBLE,
    line_speed_z24  DOUBLE,
    line_speed_z25  DOUBLE,
    line_speed_z26  DOUBLE,
    line_speed_z27  DOUBLE,
    line_speed_z28  DOUBLE,
    line_speed_z29  DOUBLE,
    line_speed_z30  DOUBLE,
    line_speed_z31  DOUBLE,
    line_speed_z32  DOUBLE,
    ambient_humidity_z01  DOUBLE,
    ambient_humidity_z02  DOUBLE,
    ambient_humidity_z03  DOUBLE,
    ambient_humidity_z04  DOUBLE,
    ambient_humidity_z05  DOUBLE,
    ambient_humidity_z06  DOUBLE,
    ambient_humidity_z07  DOUBLE,
    ambient_humidity_z08  DOUBLE,
    ambient_humidity_z09  DOUBLE,
    ambient_humidity_z10  DOUBLE,
    ambient_humidity_z11  DOUBLE,
    ambient_humidity_z12  DOUBLE,
    ambient_humidity_z13  DOUBLE,
    ambient_humidity_z14  DOUBLE,
    ambient_humidity_z15  DOUBLE,
    ambient_humidity_z16  DOUBLE,
    ambient_humidity_z17  DOUBLE,
    ambient_humidity_z18  DOUBLE,
    ambient_humidity_z19  DOUBLE,
    ambient_humidity_z20  DOUBLE,
    ambient_humidity_z21  DOUBLE,
    ambient_humidity_z22  DOUBLE,
    ambient_humidity_z23  DOUBLE,
    ambient_humidity_z24  DOUBLE,
    ambient_humidity_z25  DOUBLE,
    ambient_humidity_z26  DOUBLE,
    ambient_humidity_z27  DOUBLE,
    ambient_humidity_z28  DOUBLE,
    ambient_humidity_z29  DOUBLE,
    ambient_humidity_z30  DOUBLE,
    ambient_humidity_z31  DOUBLE,
    ambient_humidity_z32  DOUBLE,
    pressure_z01  DOUBLE,
    pressure_z02  DOUBLE,
    pressure_z03  DOUBLE,
    pressure_z04  DOUBLE,
    pressure_z05  DOUBLE,
    pressure_z06  DOUBLE,
    pressure_z07  DOUBLE,
    pressure_z08  DOUBLE,
    pressure_z09  DOUBLE,
    pressure_z10  DOUBLE,
    pressure_z11  DOUBLE,
    pressure_z12  DOUBLE,
    pressure_z13  DOUBLE,
    pressure_z14  DOUBLE,
    pressure_z15  DOUBLE,
    pressure_z16  DOUBLE,
    pressure_z17  DOUBLE,
    pressure_z18  DOUBLE,
    pressure_z19  DOUBLE,
    pressure_z20  DOUBLE,
    pressure_z21  DOUBLE,
    pressure_z22  DOUBLE,
    pressure_z23  DOUBLE,
    pressure_z24  DOUBLE,
    pressure_z25  DOUBLE,
    pressure_z26  DOUBLE,
    pressure_z27  DOUBLE,
    pressure_z28  DOUBLE,
    pressure_z29  DOUBLE,
    pressure_z30  DOUBLE,
    pressure_z31  DOUBLE,
    pressure_z32  DOUBLE,
    PRIMARY KEY (lot_id),
    CONSTRAINT fk_params_lot FOREIGN KEY (lot_id) REFERENCES lots(lot_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- LOT별 DOE 설계표 (fault 컬럼은 실제 MES에 없는 정보라 제외)
CREATE TABLE lot_doe_settings (
    lot_id       VARCHAR(20) PRIMARY KEY,
    temp_offset  DOUBLE,
    o2_set       DOUBLE,
    li_ratio_set DOUBLE,
    speed_factor DOUBLE,
    feed_set     DOUBLE,
    mixer_set    DOUBLE,
    jm_pressure  DOUBLE,
    jm_feed      DOUBLE,
    jm_bed       DOUBLE,
    jm_rpm       DOUBLE,
    jm_airflow   DOUBLE,
    jm_time      DOUBLE,
    CONSTRAINT fk_doe_lot FOREIGN KEY (lot_id) REFERENCES lots(lot_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- LOT 랩값 (v14 신규 — LIMS 실측값, LOT당 1행)
CREATE TABLE lot_lab (
    lot_id       VARCHAR(20) PRIMARY KEY,
    li_ratio     DOUBLE,
    na_ppm       DOUBLE,
    fe_ppb       DOUBLE,
    cu_ppb       DOUBLE,
    mix_li_std   DOUBLE,
    CONSTRAINT fk_lab_lot FOREIGN KEY (lot_id) REFERENCES lots(lot_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- v15 신규 — 원료 입고 (전구체·LiOH). 입고검사 통과 전제(규격 내 변동만).
-- incoming_lots: 원료 LOT 마스터 (1행 = 원료 LOT 1개).
--   전구체 500개(P-001..P-500), LiOH 200개(L-001..L-200).
--   순차 블록 배정: 전구체 1 LOT→생산 LOT 4개, LiOH 1 LOT→생산 LOT 10개.
CREATE TABLE incoming_lots (
    material_lot_id VARCHAR(20) PRIMARY KEY,
    material_type   VARCHAR(20) NOT NULL,
    received_date   DATE NOT NULL,
    supplier        VARCHAR(100),
    batch_kg        DOUBLE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 입고 분석 결과 (원료 LOT당 1행). 전구체·LiOH 컬럼을 접두사로 구분한다.
-- 전구체는 리튬 없음(Ni-Co-Mn 수산화물). Li는 LiOH에서만 옴.
-- 규격: 전구체 GB/T 26300-2020 + Heeger 공급사 스펙, LiOH GB/T 26008-2020 D1.
-- prec_* : 전구체만 채움. lioh_* : LiOH만 채움. 나머지는 NULL.
CREATE TABLE incoming_analysis (
    material_lot_id VARCHAR(20) PRIMARY KEY,
    material_type   VARCHAR(20) NOT NULL,
    prec_ni_wt_pct  DOUBLE,
    prec_co_wt_pct  DOUBLE,
    prec_mn_wt_pct  DOUBLE,
    prec_d50_um     DOUBLE,
    prec_span       DOUBLE,
    prec_tap_density DOUBLE,
    prec_bet        DOUBLE,
    prec_moisture_pct DOUBLE,
    prec_fe_ppm     DOUBLE,
    prec_cu_ppm     DOUBLE,
    prec_na_ppm     DOUBLE,
    prec_so4_ppm    DOUBLE,
    prec_mag_ppb    DOUBLE,
    lioh_assay_pct  DOUBLE,
    lioh_co3_ppm    DOUBLE,
    lioh_na_ppm     DOUBLE,
    lioh_k_ppm      DOUBLE,
    lioh_ca_ppm     DOUBLE,
    lioh_fe_ppm     DOUBLE,
    lioh_mag_ppb    DOUBLE,
    lioh_d50_um     DOUBLE,
    CONSTRAINT fk_analysis_lot FOREIGN KEY (material_lot_id) REFERENCES incoming_lots(material_lot_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 생산 LOT ↔ 원료 LOT 연결 (순차 블록 배정: 전구체 1 LOT→생산 4개, LiOH 1 LOT→생산 10개)
CREATE TABLE lot_materials (
    lot_id          VARCHAR(20) NOT NULL,
    material_lot_id VARCHAR(20) NOT NULL,
    material_type   VARCHAR(20) NOT NULL,
    PRIMARY KEY (lot_id, material_type),
    CONSTRAINT fk_mat_lot FOREIGN KEY (lot_id) REFERENCES lots(lot_id),
    CONSTRAINT fk_mat_material FOREIGN KEY (material_lot_id) REFERENCES incoming_lots(material_lot_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 제품 분석 결과 (LOT당 1행 wide)
CREATE TABLE quality_results (
    lot_id           VARCHAR(20) NOT NULL,
    pre_mill_d50_um          DOUBLE,
    d50_um                   DOUBLE,
    fines_pct                DOUBLE,
    bet_m2g                  DOUBLE,
    li2co3_ppm               DOUBLE,
    lioh_ppm                 DOUBLE,
    moisture_ppm             DOUBLE,
    xrd_a_axis               DOUBLE,
    xrd_c_axis               DOUBLE,
    xrd_i003_i104            DOUBLE,
    li_ni_mixing_pct         DOUBLE,
    grain_size_nm            DOUBLE,
    eds_ni_pct               DOUBLE,
    eds_co_pct               DOUBLE,
    eds_mn_pct               DOUBLE,
    eds_ni_std               DOUBLE,
    sem_single_pct           DOUBLE,
    fe_mag_ppb               DOUBLE,
    cu_ppb                   DOUBLE,
    psd_span                 DOUBLE,
    discharge_capacity_mah_g DOUBLE,
    initial_efficiency_pct   DOUBLE,
    PRIMARY KEY (lot_id),
    CONSTRAINT fk_quality_lot FOREIGN KEY (lot_id) REFERENCES lots(lot_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 분석 항목별 규격 (항목마다 고정값)
-- v11: 2단계 규격. fail은 spec_min·spec_max, warn은 warn_min·warn_max.
CREATE TABLE quality_specs (
    test_item VARCHAR(50) PRIMARY KEY,
    spec_min  DOUBLE,
    spec_max  DOUBLE,
    warn_min  DOUBLE,
    warn_max  DOUBLE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 설비 알람/이벤트 이력
CREATE TABLE equipment_events (
    id           BIGINT AUTO_INCREMENT PRIMARY KEY,
    lot_id       VARCHAR(20) NULL,
    equipment_id VARCHAR(50) NOT NULL,
    zone         INT NULL,
    ts           DATETIME NOT NULL,
    event_type   VARCHAR(20),
    code         VARCHAR(50),
    message      VARCHAR(200),
    released_by  VARCHAR(50) NULL,
    released_at  DATETIME NULL,
    CONSTRAINT fk_events_lot FOREIGN KEY (lot_id) REFERENCES lots(lot_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
