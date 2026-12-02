"""wide 스키마 DDL 생성기 (2026-11-05 long → wide 전환 이후의 정식 스키마).

    .venv/bin/python backend/gen_wide_schema.py   (프로젝트 루트에서)

- 출력: backend/schema.sql (SQLite 작업 사본), backend/schema_mariadb.sql
- 컬럼 규칙: process_params는 LOT당 1행, 존별 채널 컬럼 {channel}_z01..z32.
  존별 시각(ts)은 시작시각 + (존-0.5)*3분으로 유도돼서(전건 일치 확인)
  컬럼으로 두지 않는다. quality_results는 LOT당 1행, 항목 컬럼 22개.
  규격은 항목마다 고정값이라 quality_specs 테이블로 분리했고,
  판정시각(judged_at)은 어떤 리더도 쓰지 않고 종료시각+리드타임 규칙으로
  유도돼서 컬럼으로 두지 않는다.
- 구 long 스키마는 backend/schema_long_legacy.sql에 보존돼 있다
  (v8·seed2 로더인 load_data.py·load_seed2.py 전용).
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# v14 (2026-11-15): 존별 채널 5개로 축소. Li 투입비·공급속도·Na·Fe·Cu·
# mixer_load는 존별이 아니라 LOT 단위 값이라 lot_lab 테이블로 이동했고,
# ambient_temp 채널은 소성 온도 계산용 중간값이라 저장하지 않는다.
# pressure는 신규 채널 (유지존 15~22존만 측정, 10~20 mmH2O 유지).
CHANNELS = ["furnace_temp", "o2_conc", "line_speed", "ambient_humidity", "pressure"]
SET_COLS = ["set_temp_offset", "set_o2", "set_speed_factor", "set_feed_rate",
            "set_jm_pressure", "set_jm_feed", "set_jm_bed", "set_jm_rpm",
            "set_jm_airflow", "set_jm_time"]
ITEMS = ["pre_mill_d50_um", "d50_um", "fines_pct", "bet_m2g",
         "li2co3_ppm", "lioh_ppm", "moisture_ppm",
         "xrd_a_axis", "xrd_c_axis", "xrd_i003_i104", "li_ni_mixing_pct",
         "grain_size_nm", "eds_ni_pct", "eds_co_pct", "eds_mn_pct",
         "eds_ni_std", "sem_single_pct", "fe_mag_ppb", "cu_ppb",
         "psd_span", "discharge_capacity_mah_g", "initial_efficiency_pct"]
ZONES = range(1, 33)


def sqlite_schema():
    pp = ["    lot_id           VARCHAR PRIMARY KEY REFERENCES lots(lot_id),",
          "    equipment_id     VARCHAR NOT NULL,      -- KILN-01"]
    pp += [f"    {c:<17}FLOAT," for c in SET_COLS]
    pp += [f"    {ch}_z{z:02d}  FLOAT,"
           for ch in CHANNELS for z in ZONES]
    pp[-1] = pp[-1].rstrip(",")
    qr = ["    lot_id           VARCHAR PRIMARY KEY REFERENCES lots(lot_id),"]
    qr += [f"    {it:<25}FLOAT," for it in ITEMS]
    qr[-1] = qr[-1].rstrip(",")
    return f"""-- ============================================================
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
-- 한 행 = 한 LOT의 전 존 스냅샷. 컬럼 {{channel}}_z01..z32가 존별 실측값이다.
-- set_* 컬럼은 그 LOT의 DOE 설정값 (LOT 내내 일정).
CREATE TABLE process_params (
{chr(10).join(pp)}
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
{chr(10).join(qr)}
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
"""


def mariadb_schema():
    pp = ["    lot_id           VARCHAR(20) NOT NULL,",
          "    equipment_id     VARCHAR(50) NOT NULL,"]
    pp += [f"    {c:<17}DOUBLE," for c in SET_COLS]
    pp += [f"    {ch}_z{z:02d}  DOUBLE,"
           for ch in CHANNELS for z in ZONES]
    # 주의: 마지막 컬럼의 쉼표를 지우면 안 된다. 뒤에 PRIMARY KEY가 오므로
    # 컬럼 끝에 쉼표가 있어야 한다 (2026-12-03 발견: 기존 v14 MariaDB 스키마가
    # 이 쉼표 누락으로 로드가 안 됐음. SQLite는 PRIMARY KEY가 없어서 rstrip이 맞음).
    pp.append("    PRIMARY KEY (lot_id),")
    pp.append("    CONSTRAINT fk_params_lot FOREIGN KEY (lot_id) REFERENCES lots(lot_id)")
    qr = ["    lot_id           VARCHAR(20) NOT NULL,"]
    qr += [f"    {it:<25}DOUBLE," for it in ITEMS]
    # 위와 같은 이유 (뒤에 PRIMARY KEY가 옴).
    qr.append("    PRIMARY KEY (lot_id),")
    qr.append("    CONSTRAINT fk_quality_lot FOREIGN KEY (lot_id) REFERENCES lots(lot_id)")
    return f"""-- ============================================================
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
{chr(10).join(pp)}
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
{chr(10).join(qr)}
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
"""


if __name__ == "__main__":
    (ROOT / "backend" / "schema.sql").write_text(sqlite_schema(), encoding="utf-8")
    (ROOT / "backend" / "schema_mariadb.sql").write_text(mariadb_schema(), encoding="utf-8")
    print("schema.sql / schema_mariadb.sql 생성 완료")
