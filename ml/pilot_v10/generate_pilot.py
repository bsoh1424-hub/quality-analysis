# Pilot generator for the v10 MES redesign (NOT v9 — new files only).
#
# Purpose: test whether per-LOT profile-shape / heat-input features add signal
# beyond hold_mean, and whether PyTorch (MLP / 1D-CNN) beats RF on that data.
# This is a PILOT (~500 LOTs). It does not touch any v9 file, DB, model or test.
#
# Design (see REPORT.md for the full rationale + caveats):
# 1. Profile shape varies per LOT within the user's realistic bound:
#    peak temperature (885 C) is first reached at zone 13, 14 or 15
#    (v9: always zone 14). Split 20/60/20 — OUR assumption, not measured;
#    the user's bound is only "at most ~1 zone".
# 2. Roller-trip event on ~5% of LOTs: the furnace does NOT turn off.
#    Rollers stop and trip, the saggar dwells LONGER in the hot zone, so the
#    heat received INCREASES (over-sintering direction). Modelled as extra
#    dwell time (6-18 time units ~ 30-100 min) at hold temperature, added to
#    the thermal-work integral. The line_speed channel shows ~0 in 2 hold
#    zones (the observable signature); the furnace_temp channel is unchanged.
# 3. Outcomes: grain size and pre-mill D50 depend on the heat actually
#    received, via the Master Sintering Curve thermal work
#        Theta = sum_z (dwell_z / T_z) * exp(-Q / (R * T_z)),  Q = 485 kJ/mol
#    (Chen et al. 2025, Trans. Nonferrous Met. Soc. China — the only
#    NCM-fitted Q found; narrow 750-800 C / 3-9 h empirical fit, NOT a
#    universal constant). The formulas are calibrated so the temperature
#    response matches v9 exactly (see below); Theta only ADDS the
#    shape/time channels that hold_mean cannot see.
# 4. Everything else (DOE ranges, channel noise, jet-mill formulas, all other
#    quality-panel formulas) is copied from the v9 generator unchanged.
#    No explicit fault injection and no defect labelling in the pilot:
#    the pilot is about continuous quality prediction, not cause estimation.
#
# Calibration of the new outcome formulas (matches v9 temperature response):
#   v9:  grain = 175 * exp((hold_mean-885)/95) * (1+N(0,0.06))
#        pre_mill_d50 = 3.8 + (hold_mean-885)*0.016 + N(0,0.06)
#   A +10 K hold rise multiplies Theta by ~1.55 (d lnTheta/dT = Q/(R*T^2)
#   ~ 0.0435/K at 1158 K). Splitting the v9 response half/half:
#   pilot: grain = 175 * exp((hold_mean-885)/190 + 0.12*ln(Theta/Theta_ref))
#                * (1+N(0,0.06))        -> +10 K gives exp(10/190)*1.55^0.12
#                                           = 1.054*1.054 = 1.111 = v9's 1.111
#          pre_mill_d50 = 3.8 + (hold_mean-885)*0.008
#                              + 0.183*ln(Theta/Theta_ref) + N(0,0.06)
#                                           -> +10 K gives 0.08 + 0.183*ln(1.55)
#                                           = 0.08+0.08 = 0.16 = v9's 0.16
#   Theta_ref is the thermal work of the NOMINAL profile (P=14, offset 0,
#   no ambient effects, no noise, speed 1.0, no trip), computed below.
#
# Time units: v9 uses ZONE_TIME = 3 per zone, so a 32-zone transit is
# 96 units. A roller kiln residence is ~8 h (patent examples), so
# 1 unit ~= 5-6 min and a trip of 6-18 units ~= 30-100 min. The absolute
# scale of Theta cancels out in ln(Theta/Theta_ref); only ratios matter.
import numpy as np
import pandas as pd

np.random.seed(20261109)

N_LOTS = 500
N_ZONES = 32
LOT_INTERVAL = 12
ZONE_TIME = 3

Q_J_MOL = 485_000.0   # Chen et al. 2025 NCM fit (caveat: narrow-window empirical)
R_GAS = 8.314

# v9 ambient / event functions (unchanged)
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

GAIN = np.array([0.45] * 5 + [0.7] * 5 + [0.9] * 4 + [1.0] * 8 + [0.55] * 6 + [0.25] * 4)
OFFSET_W = np.array([0.0] * 5 + [0.6] * 5 + [0.85] * 4 + [1.0] * 14 + [0.0] * 4)

def setpoints_for_peak(peak_zone):
    """Per-LOT setpoint curve. Peak (885 C) first reached at `peak_zone`
    (1-based: 13, 14 or 15). Zones 1-5 and the cooling tail are v9-identical;
    the ramp (zones 6..peak) is a straight line 700 -> 885 and the hold
    (peak+1 .. 22) is 885. v9 is exactly the peak_zone=14 case."""
    sp = np.empty(N_ZONES)
    sp[0:5] = [400, 500, 600, 650, 700]
    ramp = np.linspace(700, 885, peak_zone - 5 + 1)  # zones 6..peak_zone
    sp[5:peak_zone] = ramp[1:]
    sp[peak_zone:22] = 885
    sp[22:28] = 775
    sp[28:32] = [640, 500, 390, 300]
    return sp

def thermal_work(temps_c, dwell, trip_extra=0.0, trip_temp_c=None):
    """Master Sintering Curve thermal work Theta = sum (dwell/T) * exp(-Q/RT).
    temps_c: per-zone realised temperatures (C). dwell: per-zone dwell time.
    A trip adds extra dwell at the hold temperature (furnace stays on)."""
    t_k = np.asarray(temps_c, dtype=float) + 273.15
    th = float(np.sum(np.asarray(dwell) / t_k * np.exp(-Q_J_MOL / (R_GAS * t_k))))
    if trip_extra > 0:
        th_k = (trip_temp_c if trip_temp_c is not None else float(np.mean(temps_c[14:22]))) + 273.15
        th += trip_extra / th_k * np.exp(-Q_J_MOL / (R_GAS * th_k))
    return th

# --- Theta_ref: nominal profile (P=14, offset 0, no ambient, no noise, speed 1) ---
_nom_sp = setpoints_for_peak(14)
_nom_dwell = np.full(N_ZONES, ZONE_TIME / 1.0)
THETA_REF = thermal_work(_nom_sp, _nom_dwell)
print(f"Theta_ref (nominal P=14 profile): {THETA_REF:.4e}")

def lhs_range(lo, hi, n):
    cuts = np.linspace(0, 1, n + 1)
    u = cuts[:-1] + np.random.rand(n) / n
    np.random.shuffle(u)
    return lo + u * (hi - lo)

# v9 DOE ranges, LHS, N=500
DOE = {
    "temp_offset": lhs_range(-10, 10, N_LOTS),
    "o2_set": lhs_range(84, 99, N_LOTS),
    "li_ratio": lhs_range(1.03, 1.07, N_LOTS),
    "speed_factor": lhs_range(0.93, 1.07, N_LOTS),
    "feed_set": lhs_range(46, 54, N_LOTS),
    "mixer_set": lhs_range(55, 69, N_LOTS),
    "jm_pressure": lhs_range(6.8, 8.2, N_LOTS),
    "jm_feed": lhs_range(0.9, 1.5, N_LOTS),
    "jm_bed": lhs_range(18, 32, N_LOTS),
    "jm_rpm": lhs_range(3000, 4200, N_LOTS),
    "jm_airflow": lhs_range(8.5, 11.5, N_LOTS),
    "jm_time": lhs_range(35, 55, N_LOTS),
}

# Per-LOT shape: peak zone 13/14/15 (20/60/20) and roller-trip flag (~5%)
peak_zones = np.random.choice([13, 14, 15], size=N_LOTS, p=[0.2, 0.6, 0.2])
trip_flags = np.random.random(N_LOTS) < 0.05
trip_extras = np.where(trip_flags, np.random.uniform(6, 18, N_LOTS), 0.0)

FEATURES_21 = [
    "doe_li", "li_mean", "hum_mean", "hum_max",
    "jm_pressure", "jm_feed", "jm_bed", "jm_rpm", "jm_airflow", "jm_time",
    "hold_t", "na_mean", "na_max", "o2_mean", "hold_max", "hold_speed",
    "feed_std", "fe_mean", "fe_max", "cu_mean", "cu_max",
]
NEW_FEATURES = ["ramp_slope", "theta", "log_theta", "trip_flag", "residence_time"]

rows, prof_temp, prof_o2, prof_spd = [], [], [], []

for lot in range(N_LOTS):
    lot_id = f"PILOT-{lot + 1:04d}"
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
    peak = int(peak_zones[lot])
    is_trip = bool(trip_flags[lot])
    trip_extra = float(trip_extras[lot])
    sp = setpoints_for_peak(peak)

    li_ratio = li_set + np.random.normal(0, 0.003)
    feed_std = 1.5
    na_ppm = np.random.normal(200, 40)
    fe_ppb = np.random.normal(80, 25)
    cu_base = max(5.0, np.random.normal(30, 12))

    temps, o2s, speeds, hums, lis, feeds, nas, fes, cus = [], [], [], [], [], [], [], [], []
    dwell_nominal = []
    for z in range(N_ZONES):
        t = kiln_time(lot, z)
        at, ah = amb_temp(t), amb_hum(t)
        temp = (sp[z] + off * OFFSET_W[z]
                + GAIN[z] * (at - 27) + np.random.normal(0, 1.6))
        o2 = (o2_set + o2_dip(t) + np.random.normal(0, 1.5)) if z < 28 \
            else 21 + np.random.normal(0, 1)
        spd_nom = spd_set * (1 + speed_surge(t))
        spd = spd_nom + np.random.normal(0, 0.01)
        # Trip signature in the sensor channel: rollers stopped in hold
        # zones 17-18 (0-based 16-17). Furnace temperature is NOT changed.
        if is_trip and z in (16, 17):
            spd = max(0.005, 0.02 + np.random.normal(0, 0.005))
        temps.append(temp); o2s.append(o2); speeds.append(spd); hums.append(ah)
        lis.append(li_ratio + np.random.normal(0, 0.002))
        feeds.append(feed_set + np.random.normal(0, feed_std))
        nas.append(na_ppm * (1 + np.random.normal(0, 0.05)))
        fes.append(fe_ppb * (1 + np.random.normal(0, 0.05)))
        cus.append(cu_base * (1 + np.random.normal(0, 0.05)))
        dwell_nominal.append(ZONE_TIME / spd_nom)
    temps, o2s, speeds, hums = map(np.array, (temps, o2s, speeds, hums))
    lis, feeds, nas, fes, cus = map(np.array, (lis, feeds, nas, fes, cus))
    prof_temp.append(temps); prof_o2.append(o2s); prof_spd.append(speeds)

    hold_mean = temps[14:22].mean()
    mid_mean = temps[10:22].mean()
    o2_mid = o2s[10:22].mean()
    spd_hold = speeds[14:22].mean()
    dose_hum = hums[28:32].mean()

    # --- NEW shape / heat features ---
    # ramp slope: least-squares slope of furnace_temp over zones 1-14
    zx = np.arange(1, 15, dtype=float)
    ramp_slope = float(np.polyfit(zx, temps[0:14], 1)[0])
    theta = thermal_work(temps, np.array(dwell_nominal),
                         trip_extra=trip_extra, trip_temp_c=float(hold_mean))
    log_theta = float(np.log(theta))
    residence_time = float(np.sum(dwell_nominal) + trip_extra)

    # --- Jet-mill + quality panel (v9 formulas; grain / pre-mill D50 replaced) ---
    # v9: pre_mill_d50 = 3.8 + (hold_mean-885)*0.016 ; grain = 175*exp((hold-885)/95)
    # pilot: same +10 K response, half via hold_mean, half via ln(Theta/Theta_ref)
    ln_ratio = np.log(theta / THETA_REF)
    pre_mill_d50 = 3.8 + (hold_mean - 885) * 0.008 + 0.183 * ln_ratio \
        + np.random.normal(0, 0.06)
    ln_d50 = (np.log(pre_mill_d50)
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

    eff_li = li_ratio - (0.028 + 0.0004 * (hold_mean - 852))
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
    grain_nm = 175 * np.exp((hold_mean - 885) / 190 + 0.12 * ln_ratio) \
        * (1 + np.random.normal(0, 0.06))
    ex_li = max(800,
                1750 + 95000 * max(0.0, eff_li - 1.0)
                + 34 * max(0.0, dose_hum - 64)
                + 500 * np.clip((845 - mid_mean) / 25, 0, 1)
                + np.random.normal(0, 140))
    eds_ni = 80 + np.random.normal(0, 0.25)
    eds_co = (100 - eds_ni) / 2 + np.random.normal(0, 0.15)
    eds_mn = 100 - eds_ni - eds_co
    eds_ni_std = max(0.1, 0.3 + np.random.normal(0, 0.05))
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
    span = (0.85 + 0.09 * (feed_std - 1.5) + 0.012 * fines
            + np.random.normal(0, 0.04))

    # --- 21 features, exactly as backend/cause.py lot_features() computes them ---
    feats = {
        "doe_li": li_set,
        "li_mean": float(lis.mean()),
        "hum_mean": float(hums.mean()),
        "hum_max": float(hums.max()),
        "jm_pressure": jm_p, "jm_feed": jm_f, "jm_bed": jm_b,
        "jm_rpm": jm_r, "jm_airflow": jm_a, "jm_time": jm_t,
        "hold_t": float(hold_mean),
        "na_mean": float(nas.mean()), "na_max": float(nas.max()),
        "o2_mean": float(o2s.mean()),
        "hold_max": float(temps[14:22].max()),
        "hold_speed": float(spd_hold),
        "feed_std": float(feeds.std(ddof=0)),
        "fe_mean": float(fes.mean()), "fe_max": float(fes.max()),
        "cu_mean": float(cus.mean()), "cu_max": float(cus.max()),
    }

    rows.append({
        "lot_id": lot_id, "peak_zone": peak, "trip_flag": int(is_trip),
        "trip_extra": round(trip_extra, 2),
        "residence_time": round(residence_time, 2),
        "ramp_slope": round(ramp_slope, 3),
        "theta": theta, "log_theta": round(log_theta, 4),
        **{k: feats[k] for k in FEATURES_21},
        "grain_size_nm": int(round(grain_nm)),
        "pre_mill_d50_um": round(pre_mill_d50, 2),
        "d50_um": round(d50, 2),
        "ex_li_ppm": int(round(ex_li)),
        # diagnostics (not model inputs)
        "hold_mean": round(float(hold_mean), 2),
        "theta_ratio": round(float(theta / THETA_REF), 4),
    })

df = pd.DataFrame(rows)
df.to_csv("pilot_dataset.csv", index=False)
np.savez("pilot_profiles.npz",
         lot_id=df["lot_id"].to_numpy(),
         furnace_temp=np.array(prof_temp),
         o2_conc=np.array(prof_o2),
         line_speed=np.array(prof_spd))
print(f"LOT {len(df)} | peak zones: {df['peak_zone'].value_counts().to_dict()} "
      f"| trips: {int(df['trip_flag'].sum())}")
print(df[["grain_size_nm", "pre_mill_d50_um", "d50_um", "ex_li_ppm",
          "ramp_slope", "theta_ratio", "residence_time"]].describe().round(3).to_string())
print(f"Theta_ref={THETA_REF:.4e}")
