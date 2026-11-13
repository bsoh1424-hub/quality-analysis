# Pilot v10 — shape/heat features & PyTorch comparison (REPORT)

Date: 2026-11-09. Pilot only. **No v9 file, DB, model, test or frontend file
was modified.** All pilot files live in `ml/pilot_v10/`:
`generate_pilot.py`, `pilot_dataset.csv`, `pilot_profiles.npz`,
`oof_compare.py`, `oof_results.csv`, this report.

## 1. Question

v9 fixes the zone temperature profile shape for all LOTs (fixed SETPOINTS
curve + temp_offset only), so heating-rate / heat-input features carry no
new information beyond hold_mean. The pilot asks, on synthetic data with
realistic per-LOT shape variation:

1. Do new shape/heat features add signal beyond hold_mean?
2. Does PyTorch (MLP / 1D-CNN) beat scikit-learn RF, and by how much?

## 2. Pilot design

- **N = 500 LOTs**, seed 20261109. DOE: same 12 factors and LHS ranges as
  v9. Channel noise, jet-mill formulas and all quality-panel formulas except
  grain / pre-mill D50 are copied from the v9 generator unchanged.
- **Profile shape**: peak temperature (885 °C) is first reached at zone 13,
  14 or 15 (v9: always 14), split 20/60/20. The split is OUR assumption —
  the user's bound is only "at most ~1 zone" (2026-11-09). Zones 1–5 and
  the cooling tail are v9-identical; the ramp (zones 6..peak) is a straight
  line 700 → 885 °C; the hold (peak+1 .. 22) is 885 °C.
  - Measured ramp slope (least-squares fit over zones 1–14): P=13: 32.98,
    P=14: 31.72, P=15: 30.25 °C/zone. NOTE: this differs from the earlier
    analysis's endpoint convention (T14−T1)/13 = 37.31 °C/zone in v9, which
    cannot distinguish P=13 from P=14 (both are 885 °C at zone 14).
  - hold_mean (zones 15–22) barely moves with P (884.4 / 884.8 / 885.9 °C)
    — as the user said, ramp variation is small.
- **Roller-trip event** (~5% of LOTs, 29/500): the furnace does NOT turn
  off. Rollers stop and trip, the saggar dwells LONGER in the hot zone, so
  heat received INCREASES (over-sintering direction). Modelled as extra
  dwell 6–18 time units (~30–100 min; 1 unit ≈ 5–6 min, calibrated so a
  32-zone transit is ~8–9 h, matching roller-kiln residence ~8 h in patent
  examples) at hold temperature, added to the thermal-work integral. The
  line_speed channel shows ≈0 in hold zones 17–18 (observable signature);
  the furnace_temp channel is unchanged. Trip LOTs: Θ ratio 1.356 vs 1.050,
  residence time 108.7 vs 95.5, hold_speed 0.754 vs 1.008.
- **No explicit fault injection, no defect labelling** in the pilot: it is
  about continuous quality prediction, not cause estimation.

## 3. Heat input — Master Sintering Curve thermal work

Θ = Σ_z (dwell_z / T_z) · exp(−Q / (R·T_z)), Q = 485 kJ/mol, R = 8.314,
T in Kelvin. Dwell per zone = 3.0 / nominal line speed; a trip adds its
extra dwell at the hold temperature. Θ_ref is the thermal work of the
nominal profile (P=14, offset 0, no ambient effects, no noise, speed 1.0,
no trip): Θ_ref = 3.3504e-24 (absolute scale is arbitrary; only the ratio
Θ/Θ_ref is used).

**Q caveat (important):** 485 kJ/mol is the only NCM-fitted Q found
(Chen et al. 2025, Trans. Nonferrous Met. Soc. China 35:3902–3918), a
Sellars–Anelli fit to Ni83 primary-particle growth over a NARROW window
(750–800 °C, 3–9 h), with a garbled parameter table in the PDF extraction.
It is an empirical candidate, NOT a universal NCM constant. If the true Q
differs, Θ's temperature weighting changes. Full literature basis:
`research_notes/ncm-sintering-heat-input-20261109-0530/report.md`.

## 4. Outcome formulas (grain & pre-mill D50 only)

v9: grain = 175·exp((hold_mean−885)/95)·(1+N(0,0.06));
pre_mill_d50 = 3.8 + (hold_mean−885)·0.016 + N(0,0.06).

A +10 K hold rise multiplies Θ by ~1.55 (d lnΘ/dT = Q/(R·T²) ≈ 0.0435/K
at 1158 K). Splitting the v9 temperature response half via hold_mean and
half via ln(Θ/Θ_ref), so the +10 K response matches v9 exactly:

- grain_nm = 175 · exp((hold_mean−885)/190 + 0.12·ln(Θ/Θ_ref)) · (1+N(0,0.06))
- pre_mill_d50 = 3.8 + (hold_mean−885)·0.008 + 0.183·ln(Θ/Θ_ref) + N(0,0.06)

Check: +10 K → grain ×1.054×1.55^0.12 = ×1.111 (v9: ×1.111);
pre-mill D50 +0.08 + 0.183·ln(1.55) = +0.16 µm (v9: +0.16 µm).
d50/fines/BET use the unchanged v9 jet-mill formulas from pre_mill_d50;
ex_li and the rest of the panel use the unchanged v9 formulas.

**Calibration vs v9** (lot_results_v9.csv):

| target | v9 mean ± std | pilot mean ± std |
|---|---|---|
| grain_size_nm | 175.04 ± 16.63 | 176.28 ± 17.84 |
| pre_mill_d50_um | 3.80 ± 0.13 | 3.80 ± 0.13 |
| d50_um | 3.80 ± 0.19 | 3.80 ± 0.19 |
| ex_li_ppm | 2777.94 ± 962.19 | 2785.36 ± 990.69 |

## 5. Features

- **21 features**: exactly as `backend/cause.py` `lot_features()` computes
  them (doe_li, li_mean, hum_mean, hum_max, jm_pressure, jm_feed, jm_bed,
  jm_rpm, jm_airflow, jm_time, hold_t, na_mean, na_max, o2_mean, hold_max,
  hold_speed, feed_std, fe_mean, fe_max, cu_mean, cu_max).
- **5 new features**: ramp_slope (LSQ slope, zones 1–14, °C/zone),
  theta (Θ, raw), log_theta (ln Θ), trip_flag (0/1),
  residence_time (Σ 3/speed + trip extra, time units).
- **ex_li_ppm is a negative control**: its formula does not use Θ, so the
  new features should not help it.

## 6. OOF results (5-fold, KFold shuffle random_state=42)

Mean OOF R² per model (average across the four targets) and per target.
Full numbers: `oof_results.csv`. Main run took 681 s.

| model | grain | pre-mill D50 | D50 | Ex-Li | **mean** |
|---|---:|---:|---:|---:|---:|
| (a) RF hold_mean only | 0.541 | 0.659 | 0.097 | −0.356 | 0.235 |
| (b) RF 21 features | 0.647 | 0.752 | 0.589 | 0.953 | 0.735 |
| (c) RF 21+5 new | 0.661 | 0.771 | 0.596 | 0.952 | **0.745** |
| (d) MLP 21+5 new | 0.462 | 0.623 | 0.410 | 0.934 | 0.607 |
| (e1) CNN temp-only | 0.645 | 0.736 | 0.353 | 0.042 | 0.444 |
| (e2) CNN temp+o2+speed | 0.622 | 0.714 | 0.333 | 0.004 | 0.418 |

Reading:

- **New features (c vs b): +0.010 mean R².** Grain +0.014 (0.647→0.661),
  pre-mill D50 +0.019 (0.752→0.771), D50 +0.007, Ex-Li −0.001. The
  negative control behaves exactly as designed: Ex-Li is unchanged.
- **The signal is real but small, and the importances show why.**
  RF (c) full-data importances — grain: hold_t 0.327, log_theta 0.313,
  hold_max 0.118, ramp_slope 0.020; pre-mill D50: log_theta 0.386,
  hold_max 0.251, hold_t 0.208, ramp_slope 0.009. log_theta is a top-2
  split variable (the trees use it), but it mostly re-encodes the
  temperature that hold_t already carries; the *incremental* information
  is only the shape/time part (peak ±1 zone → Θ ±~7%, trips on 5.8% of
  LOTs). trip_flag and residence_time do not reach the top-8. The 6%
  outcome noise on grain dominates the ~1–2% shape effect.
- **CNN on raw profiles is informative in exactly one place.** (e1)
  matches RF-21 on grain (0.645 vs 0.647) and nearly on pre-mill D50
  (0.736 vs 0.752): it recovers the temperature/shape signal from the raw
  32-zone profile about as well as engineered features do. But it fails
  where its input lacks the variables: D50 needs the jet-mill recipe
  (0.353) and Ex-Li needs Li/humidity (0.042). (e2) is slightly worse
  than (e1) (0.418 vs 0.444): the extra channels add noise, and the trip
  signature in the speed channel does not move aggregate R² (29 LOTs).
- **MLP loses everywhere** (mean 0.607 vs RF 0.745, −0.138).
  Sensitivity check (`mlp_sensitivity.py`, 400 epochs, 128/64 hidden):
  grain 0.546 (main run 0.462), pre-mill D50 0.664 (main run 0.623) —
  better, but still −0.11 behind RF-26 on both targets. The RF advantage
  is not an undertraining artifact.

## 7. Recommendation

**(i) Do the new shape/heat features add signal beyond hold_mean?
Yes — a little.** +0.010 mean OOF R², +0.014/+0.019 on the two
Θ-driven targets, zero on the negative control. The features are
learnable and physically grounded (log_theta is a top-2 split variable),
but the incremental information is thin, for structural reasons: the
shape variation is small by the user's own bound, the outcome noise
dominates, and hold_t already captures most of the temperature. For v10
this means: shape/heat features alone do NOT justify a big rebuild.
Keep them in the design (they cost nothing and add a little), but the
bigger lever for v10 is a LARGER heat-input variation — residence time /
saggar spacing (the user's earlier point), not the ramp slope.

**(ii) Does PyTorch beat RF? No — not on this data.** MLP mean 0.607 vs
RF 0.745; CNN 0.444/0.418. Even with more training the MLP stays ~0.11
behind RF on the main targets, and the CNN only matches RF where its
input happens to contain the signal. This replicates the v9 finding
(MLP ≈0.40 < RF 0.475) at N=500. **Keep the v10 main pipeline on
scikit-learn RF (the approved plan, now evidence-backed) and keep
PyTorch as a side comparison only. Do not switch.** The one PyTorch
bright spot to remember: a 1D-CNN on raw zone profiles recovers the
temperature signal as well as engineered features do — if a future
dataset ever has informative raw profiles and no good engineered
features, a CNN is a viable route; with engineered features available,
RF wins.

## 8. Honesty note (read this before quoting the numbers)

**The pilot's outcome formulas are designed by us, so "new features predict
quality" partly reflects our own design.** We chose the Θ exponent (0.12)
and the pre-mill coefficient (0.183) to reproduce v9's temperature
response, and we chose the trip size (6–18 units) and the 20/60/20 peak
split. The pilot therefore tests LEARNABILITY and MODEL COMPARISON — can a
model recover a heat-input signal of this size from these features, and
does PyTorch beat RF at doing so — NOT whether the real line behaves this
way. Whether the real kiln's shape/trip effects are this big, bigger, or
negligible is a question for real line data, not for this pilot. The
negative-control target (ex_li_ppm) guards against the opposite error:
if the new features "helped" ex_li, something would be leaking.

## 9. Environment

- Python 3.12.3, scikit-learn 1.9.1, numpy 1.26.4, pandas 2.1.4.
- **PyTorch was NOT installed and had to be installed for this pilot:
  torch 2.15.0+cpu** (CPU-only wheel, installed into the project .venv via
  the egress proxy). This is a pilot-only dependency so far; the v9
  pipeline does not use it.
- OOF runtime: see §6.
