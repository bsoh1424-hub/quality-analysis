"""
가상 MES 데이터 생성기 v8 — 품질 패널 + Cu 단위 교정(ppb)
====================================================================
v8 변경 (2026-10-23 사용자 지적 + 문헌 검증): 금속이물 Cu를 ppm에서 ppb로
  교정. 양극재 금속이물은 300 ppb 이하로 관리되는 항목이고, Cu는 비자성이라
  자력 선별을 빠져나가며 용해-석출로 내부단락을 만드는 가장 위험한 이물이라
  ppm 수준은 성립하지 않는다. 기준 ~30 ppb, 오염 스파이크 ~550 ppb.
  이하 v7 이력:
  v6 대비 변경 (2026-10-23 사용자 지적: "분석 결과 데이터가 부실하다"):
- 기존 lot_results에는 입도 계열(d50/fines/BET) 수치만 있고, 나머지
  품질 항목은 defect_type 라벨로만 존재했다.
- v7은 분석 결과 패널 전체를 수치로 생성한다. 값들은 그 LOT의 실제
  공정 이력(유지존 온도, O2, 유효 Li, 수분 도즈, 원료 속성)에서
  파생되므로, 원인 LOT에서는 해당 수치가 실제로 이상하게 나온다.
  패널: Ex-Li(ppm), XRD(a축, c축, I(003)/I(104), Li/Ni 혼합%, 결정자 크기),
  EDS(Ni/Co/Mn + Ni 산포), SEM(단입자 비율), 자성 이물 Fe(ppb), Cu(ppm),
  PSD span, 충방전(방전용량, 초기효율).
- 공정 생성 구조(킬른/DOE/시간 이벤트/Jet-mill)는 v6와 동일 (모집단 자체는
  Cu·패널 난수 소비가 추가돼 v6와 완전히 같지는 않다).
정답은 GROUND_TRUTH_V8.md, 정답키 answer_key_v8.csv, 설계표 doe_design_v8.csv.
"""
import numpy as np
import pandas as pd

np.random.seed(1234)  # seed2 검증용 (원본 v8은 47)

N_LOTS = 500
N_ZONES = 32
LOT_INTERVAL = 12
ZONE_TIME = 3

SETPOINTS = np.array(
    [400, 500, 600, 650, 700]
    + list(np.linspace(700, 885, 10)[1:])
    + [885] * 8 + [775] * 6 + [640, 500, 390, 300]
)
GAIN = np.array([0.45] * 5 + [0.7] * 5 + [0.9] * 4 + [1.0] * 8 + [0.55] * 6 + [0.25] * 4)
OFFSET_W = np.array([0.0] * 5 + [0.6] * 5 + [0.85] * 4 + [1.0] * 14 + [0.0] * 4)

def amb_temp(t):
    return (27 + 5 * np.sin(2 * np.pi * (t - 540) / 1440)
            + 17 * np.exp(-((t - 2100) / 95) ** 2)
            - 15 * np.exp(-((t - 4300) / 85) ** 2))

def amb_hum(t):
    return (55 + 12 * np.sin(2 * np.pi * (t - 240) / 1440 + 0.8)
            + 34 * np.exp(-((t - 3200) / 110) ** 2))

def o2_dip(t):
    return -40 * np.exp(-((t - 1500) / 75) ** 2)

def speed_surge(t):
    return 0.38 * np.exp(-((t - 5200) / 70) ** 2)

def kiln_time(lot, zone):
    return lot * LOT_INTERVAL + (zone + 0.5) * ZONE_TIME

def assign_levels(levels, probs):
    counts = np.random.multinomial(N_LOTS, probs)
    arr = np.concatenate([np.full(c, lv) for lv, c in zip(levels, counts)])
    np.random.shuffle(arr)
    return arr

P3 = [0.25, 0.5, 0.25]
DOE = {
    "temp_offset": assign_levels([-10, 0, 10], P3),
    "o2_set": assign_levels([84, 92, 99], P3),
    "li_ratio": assign_levels([1.03, 1.05, 1.07], P3),
    "speed_factor": assign_levels([0.93, 1.0, 1.07], P3),
    "feed_set": assign_levels([46, 50, 54], P3),
    "mixer_set": assign_levels([55, 62, 69], P3),
    "jm_pressure": assign_levels([6.8, 7.5, 8.2], P3),
    "jm_feed": assign_levels([0.9, 1.2, 1.5], P3),
    "jm_bed": assign_levels([18, 25, 32], P3),
    "jm_rpm": assign_levels([3000, 3600, 4200], P3),
    "jm_airflow": assign_levels([8.5, 10, 11.5], P3),
    "jm_time": assign_levels([35, 45, 55], P3),
}

pool = list(np.random.permutation(N_LOTS))
def take(n):
    out, pool[:] = pool[:n], pool[n:]
    return out
fault = {}
for lot in take(6):
    fault[lot] = "SEGREGATION"
for lot in take(5):
    fault[lot] = "IMPURITY_NA_S"
for lot in take(5):
    fault[lot] = "METAL_CONTAM"

SYMPTOM = {
    "OVER_TEMP": "XRD_GRAIN_SIZE_UP", "UNDER_TEMP": "XRD_CATION_MIXING",
    "O2_LOW": "XRD_CATION_MIXING", "HOLD_SHORT": "CAPACITY_LOW",
    "LI_DEF_VOLAT": "CAPACITY_LOW", "MOISTURE_DOSE": "EXLI_HIGH",
    "LI_EXCESS": "EXLI_HIGH", "SEGREGATION": "EDS_RATIO_OFF",
    "IMPURITY_NA_S": "PSD_SPAN_WIDE", "METAL_CONTAM": "MAGNETIC_FOREIGN_MATTER",
    "PSD_D50_HIGH": "PSD_D50_HIGH", "PSD_D50_LOW": "PSD_D50_LOW",
    "FINES_EXCESS": "PSD_BET_FINES",
}

records, lot_rows, key_rows, events, doe_rows = [], [], [], [], []

for lot in range(N_LOTS):
    lot_id = f"LOT-{lot + 1:04d}"
    off = DOE["temp_offset"][lot]
    o2_set = DOE["o2_set"][lot]
    li_set = DOE["li_ratio"][lot]
    spd_set = DOE["speed_factor"][lot]
    feed_set = DOE["feed_set"][lot]
    mix_set = DOE["mixer_set"][lot]
    jm_p = DOE["jm_pressure"][lot]
    jm_f = DOE["jm_feed"][lot]
    jm_b = DOE["jm_bed"][lot]
    jm_r = DOE["jm_rpm"][lot]
    jm_a = DOE["jm_airflow"][lot]
    jm_t = DOE["jm_time"][lot]
    f = fault.get(lot)

    li_ratio = li_set + np.random.normal(0, 0.003)
    feed_std = 6.5 if f == "SEGREGATION" else 1.5
    na_ppm = np.random.normal(950, 120) if f == "IMPURITY_NA_S" else np.random.normal(200, 40)
    fe_ppb = np.random.normal(650, 90) if f == "METAL_CONTAM" else np.random.normal(80, 25)
    # Cu (ppb): 평소 미량, 금속 오염 LOT의 60%는 Cu도 함께 스파이크 (300 ppb 관리 항목)
    cu_base = np.random.normal(550, 150) if (f == "METAL_CONTAM" and np.random.random() < 0.6) \
        else max(5.0, np.random.normal(30, 12))

    doe_rows.append([lot_id, off, o2_set, li_set, spd_set, feed_set, mix_set,
                     jm_p, jm_f, jm_b, jm_r, jm_a, jm_t, f or ""])

    temps, o2s, speeds, hums = [], [], [], []
    for z in range(N_ZONES):
        t = kiln_time(lot, z)
        at, ah = amb_temp(t), amb_hum(t)
        temp = (SETPOINTS[z] + off * OFFSET_W[z]
                + GAIN[z] * (at - 27) + np.random.normal(0, 1.6))
        o2 = (o2_set + o2_dip(t) + np.random.normal(0, 1.5)) if z < 28 \
            else 21 + np.random.normal(0, 1)
        spd = spd_set * (1 + speed_surge(t)) + np.random.normal(0, 0.01)
        temps.append(temp); o2s.append(o2); speeds.append(spd); hums.append(ah)
        records.append([
            lot_id, z + 1, temp, o2, spd, at, ah,
            li_ratio + np.random.normal(0, 0.002),
            feed_set + np.random.normal(0, feed_std),
            mix_set + np.random.normal(0, 2),
            na_ppm * (1 + np.random.normal(0, 0.05)),
            fe_ppb * (1 + np.random.normal(0, 0.05)),
            cu_base * (1 + np.random.normal(0, 0.05)),
            off, o2_set, spd_set, feed_set,
            jm_p, jm_f, jm_b, jm_r, jm_a, jm_t,
        ])
    temps, o2s, speeds, hums = map(np.array, (temps, o2s, speeds, hums))

    hold_mean = temps[14:22].mean()
    mid_mean = temps[10:22].mean()
    mid_set = SETPOINTS[10:22].mean()
    o2_mid = o2s[10:22].mean()
    spd_hold = speeds[14:22].mean()
    dose_hum = hums[28:32].mean()

    # --- Jet-mill 응답 (v6 동일) ---
    feed_d50 = 3.8 + (hold_mean - 885) * 0.016 + np.random.normal(0, 0.06)
    ln_d50 = (np.log(feed_d50)
              - 0.18 * np.log(jm_p / 7.5)
              - 0.19 * np.log(jm_r / 3600)
              + 0.12 * np.log(jm_f / 1.2)
              + 0.04 * np.log(jm_a / 10)
              - 0.03 * np.log(jm_b / 25)
              - 0.025 * np.log(jm_t / 45)
              + np.random.normal(0, 0.025))
    d50 = float(np.exp(ln_d50))
    energy = (jm_p / 7.5) * (jm_r / 3600) * (1.2 / jm_f) * (jm_t / 45) ** 0.5
    fines = float(max(0.5, 3 + 30 * max(0.0, energy - 1.25) ** 1.6
                      + np.random.normal(0, 0.7)))
    bet = float(0.55 + 0.028 * fines + np.random.normal(0, 0.02))

    # --- 품질 분석 패널 (v7 신규: 전부 공정 이력에서 파생) ---
    eff_li = li_ratio - (0.028 + 0.0004 * (hold_mean - 852))   # 유효 Li (휘발·반응 차감)
    mixing = max(0.8,
                 1.7 + 2.4 * np.clip((80 - o2_mid) / 28, 0, 1)
                 + 0.55 * np.clip((hold_mean - 896) / 14, 0, 1)
                 + 0.5 * np.clip((845 - mid_mean) / 30, 0, 1)
                 + np.random.normal(0, 0.15))
    i003 = 2.04 - 0.155 * mixing - 0.55 * np.clip((830 - mid_mean) / 80, 0, 1) \
        + np.random.normal(0, 0.03)
    a_axis = 2.8720 + 0.0012 * (mixing - 1.7) + 0.075 * (1.05 - li_ratio) \
        + np.random.normal(0, 0.0004)
    c_axis = 14.210 + 0.003 * (mixing - 1.7) + 0.12 * (1.05 - li_ratio) \
        + np.random.normal(0, 0.004)
    grain_nm = 175 * np.exp((hold_mean - 885) / 95) * (1 + np.random.normal(0, 0.06))
    ex_li = max(800,
                1750 + 95000 * max(0.0, eff_li - 1.0)
                + 34 * max(0.0, dose_hum - 64)
                + 500 * np.clip((845 - mid_mean) / 25, 0, 1)
                + np.random.normal(0, 140))
    eds_ni = 80 + np.random.normal(0, 0.25) + (np.random.normal(0, 0.5) if f == "SEGREGATION" else 0)
    eds_co = (100 - eds_ni) / 2 + np.random.normal(0, 0.15)
    eds_mn = 100 - eds_ni - eds_co
    eds_ni_std = 1.8 if f == "SEGREGATION" else max(0.1, 0.3 + np.random.normal(0, 0.05))
    sem_single = float(np.clip(
        96.5 - 16 * np.clip((855 - mid_mean) / 40, 0, 1)
        - 8 * np.clip((spd_hold - 1.10) / 0.25, 0, 1)
        + np.random.normal(0, 1.2), 55, 99))
    fe_mag = fe_ppb * np.random.uniform(0.92, 1.08)
    cu_meas = cu_base * np.random.uniform(0.9, 1.1)
    capacity = (197 - 3.0 * (mixing - 1.7) - 260 * max(0.0, 1.0 - eff_li)
                - 0.0009 * max(0.0, ex_li - 3200) - 0.05 * max(0.0, grain_nm - 210)
                - 0.35 * max(0.0, fines - 8) + np.random.normal(0, 1.1))
    init_eff = 90.0 - 0.45 * (mixing - 1.7) - 0.0004 * max(0.0, ex_li - 3000) \
        + np.random.normal(0, 0.4)
    span = (0.85 + 0.09 * (feed_std - 1.5) + (0.42 if f == "IMPURITY_NA_S" else 0)
            + 0.012 * fines + np.random.normal(0, 0.04))

    # --- 불량 규칙 (v6 동일) ---
    cause = None
    if li_ratio <= 1.035 and hold_mean >= 896:
        cause = "LI_DEF_VOLAT"
    elif hold_mean > 900:
        cause = "OVER_TEMP"
    elif mid_mean < mid_set - 15:
        cause = "UNDER_TEMP"
    elif o2_mid < 70:
        cause = "O2_LOW"
    elif speeds[14:22].mean() > 1.24:
        cause = "HOLD_SHORT"
    elif dose_hum > 80:
        cause = "MOISTURE_DOSE"
    elif eff_li > 1.035:
        cause = "LI_EXCESS"
    elif f in ("SEGREGATION", "IMPURITY_NA_S", "METAL_CONTAM"):
        cause = f
    elif d50 > 4.2:
        cause = "PSD_D50_HIGH"
    elif d50 < 3.4:
        cause = "PSD_D50_LOW"
    elif fines > 11:
        cause = "FINES_EXCESS"
    elif np.random.random() < 0.03:
        cause = "NOISE"

    panel = [round(feed_d50, 2), round(d50, 2), round(fines, 1), round(bet, 2),
             int(ex_li), round(a_axis, 4), round(c_axis, 3), round(i003, 2),
             round(mixing, 2), int(grain_nm), round(eds_ni, 2), round(eds_co, 2),
             round(eds_mn, 2), round(eds_ni_std, 2), round(sem_single, 1),
             int(fe_mag), int(round(cu_meas)), round(span, 2),
             round(capacity, 1), round(init_eff, 1)]
    if cause:
        lot_rows.append([lot_id, "FAIL", SYMPTOM[cause] if cause != "NOISE" else "UNKNOWN"] + panel)
        key_rows.append([lot_id, cause])
    else:
        lot_rows.append([lot_id, "PASS", ""] + panel)

    if cause == "O2_LOW" and np.random.random() < 0.4:
        events.append([lot_id, "FURNACE", 16, "ALARM", "O2-SUPPLY-LOW", "산소 공급 저하 알람"])
    if cause == "HOLD_SHORT" and np.random.random() < 0.4:
        events.append([lot_id, "FURNACE", 18, "ALARM", "LINE-SPEED-HI", "이송 속도 상승 알람"])
    if cause in ("PSD_D50_HIGH", "PSD_D50_LOW", "FINES_EXCESS") and np.random.random() < 0.4:
        events.append([lot_id, "JETMILL", 32, "ALARM", "JM-PSD-DEV", "Jet-mill 입도 편차 알람"])

df = pd.DataFrame(records, columns=[
    "lot_id", "zone", "furnace_temp", "o2_conc", "line_speed",
    "ambient_temp", "ambient_humidity", "li_ratio", "feed_rate",
    "mixer_load", "na_ppm", "fe_ppb", "cu_ppb",
    "set_temp_offset", "set_o2", "set_speed_factor", "set_feed_rate",
    "set_jm_pressure", "set_jm_feed", "set_jm_bed", "set_jm_rpm",
    "set_jm_airflow", "set_jm_time"])
df_lots = pd.DataFrame(lot_rows, columns=[
    "lot_id", "result", "defect_type",
    "feed_d50_um", "d50_um", "fines_pct", "bet_m2g", "ex_li_ppm",
    "xrd_a_axis", "xrd_c_axis", "xrd_i003_i104", "li_ni_mixing_pct",
    "grain_size_nm", "eds_ni_pct", "eds_co_pct", "eds_mn_pct",
    "eds_ni_std", "sem_single_pct", "fe_mag_ppb", "cu_ppb",
    "psd_span", "discharge_capacity_mah_g", "initial_efficiency_pct"])
df_key = pd.DataFrame(key_rows, columns=["lot_id", "cause_code"])
df_events = pd.DataFrame(events, columns=[
    "lot_id", "equipment_id", "zone", "event_type", "code", "message"])
df_doe = pd.DataFrame(doe_rows, columns=[
    "lot_id", "temp_offset", "o2_set", "li_ratio_set", "speed_factor",
    "feed_set", "mixer_set", "jm_pressure", "jm_feed", "jm_bed",
    "jm_rpm", "jm_airflow", "jm_time", "fault"])

df.to_csv("mes_synthetic_v8.csv", index=False)
df_lots.to_csv("lot_results_v8.csv", index=False)
df_key.to_csv("answer_key_v8.csv", index=False)
df_events.to_csv("equipment_events_v8.csv", index=False)
df_doe.to_csv("doe_design_v8.csv", index=False)

print(f"LOT {len(df_lots)} | 행 {len(df)} | 이벤트 {len(df_events)}")
print("결과:", df_lots["result"].value_counts().to_dict())
print("원인별:", df_key["cause_code"].value_counts().to_dict())

# --- 패널 검증: 원인별 핵심 수치 평균이 PASS와 갈리는가 ---
chk = df_lots.join(df_key.set_index("lot_id"), on="lot_id")
chk["cause_code"] = chk["cause_code"].fillna("PASS")
cols = ["ex_li_ppm", "xrd_i003_i104", "li_ni_mixing_pct", "grain_size_nm",
        "fe_mag_ppb", "cu_ppb", "sem_single_pct", "discharge_capacity_mah_g"]
print("\n[패널 검증] 원인별 평균 (PASS 대비):")
print(chk.groupby("cause_code")[cols].mean().round(2).to_string())
