# V14 데이터 모델 재설계 (초안, 2026-11-15)

## 배경
사용자 지적(2026-11-14, 실제 NCM 소성 공정 기준): 가상 데이터의 존별 채널 중
Li 투입비·공급속도·Na·Fe·Cu는 실제로 LOT 단위 값이다. 투입 시 고정되고,
Fe/Cu/Na는 랩 ICP 분석으로 확인하며 실시간 존별 측정이 불가능하다.
mixer_load(혼합기 부하)는 혼합 단계 LOT 단위 값이라 존별 자체가 성립하지 않는다.
생성기는 LOT당 기준값에 작은 노이즈를 뿌리는 방식으로 존별 차이를 흉내 냈을 뿐이다.
결정(2026-11-15): 불필요한 존별 데이터를 만들지 않고, 존별 채널을 실제 존별로
의미 있는 것만으로 축소한다. v14급 변경(생성기·스키마·cause.py·재검증·예측 재학습·문서 전부 영향).

## 원칙
- 존별 채널: 소성로 32개 존을 지나며 실제로 달라지는 측정값만.
- LOT 단위 값: 투입·혼합 시 고정되거나 랩 분석으로 확인하는 값.
- 품질 패널(quality_results)은 원인추정에 쓰지 않는다(누수 방지) — 기존 규칙 유지.

## 존별 채널 (5개, process_params)
| 채널 | 현재 | 비고 |
|---|---|---|
| furnace_temp (소성 온도) | 있음 | 유지. ramp_slope·hold_t·hold_max·theta의 원천 |
| ambient_humidity (습도) | 있음 | 유지. 투입 단계 수분 노출(hum_exposure, 1~5존)·hum_max의 원천 |
| o2_conc (산소 농도) | 있음 | 유지. o2_mean의 원천 |
| line_speed (이송속도) | 있음 | 유지. dwell·theta·trip_flag·residence_time·hold_speed의 원천. 존별로 진짜 달라짐(트립은 특정 존에서 멈춤) |
| pressure (내부압력/기압) | 없음, 신규 | 로내 압력. 사용자 실제 공정: 외기 유입 방지 위해 반응기 온도 영역에서 내부 압력 10~20 유지. 산소를 불어넣어 내부를 산소로 채움. 단위 mmH2O(사용자 확인, 2026-11-15). 측정 구간은 유지존(15~22존)만(사용자 확인, 2026-11-15). 그 구간 최저값(atm_min)이 10 mmH2O 밑으로 떨어지면 외기 유입, 치명적. |

## LOT 단위 값으로 이동 (존별 채널에서 제외)
| 값 | 현재 | 이동 후 |
|---|---|---|
| li_ratio (Li 투입비) | 존별 채널 + li_mean 특징 | LOT 단위 값. doe_li(설정값)는 lot_doe_settings에 이미 있음. li_mean은 LOT 실측값(칭량·혼합 기록)으로 |
| feed_rate (공급속도) | 존별 채널 + feed_std 특징 | LOT 단위 값. jm_feed(설정값)는 lot_doe_settings에 이미 있음. feed_std는 폐기하고 mix_li_std로 대체 |
| na_ppm (Na) | 존별 채널 + na_mean/na_max 특징 | LOT 단위 랩 분석값(ICP). 단일값으로 확정(사용자 확인, 2026-11-15). na_max 특징 폐기 |
| fe_ppb (Fe) | 존별 채널 + fe_mean/fe_max 특징 | LOT 단위 랩 분석값(ICP). 단일값으로 확정. fe_max 특징 폐기 |
| cu_ppb (Cu) | 존별 채널 + cu_mean/cu_max 특징 | LOT 단위 랩 분석값(ICP). 단일값으로 확정. cu_max 특징 폐기 |
| mixer_load (혼합기 부하) | 존별 채널(특징 미사용) | LOT 단위 값(혼합 단계) 또는 폐기. cause.py 특징에 없음 |
| ambient_temp (외기 온도) | 존별 채널(특징 미사용) | 폐기 또는 LOT 단위 외기 기록. cause.py 특징에 없음 |

## 특징 26개 매핑
- 유지 (존별 채널에서 계산, 11개): hum_exposure, hum_max, hold_t, o2_mean,
  hold_max, hold_speed, ramp_slope, theta, log_theta, trip_flag, residence_time
- LOT 단위 값으로 변경 (7개): li_mean, na_mean, na_max, fe_mean, fe_max,
  cu_mean, cu_max — "최대"의 의미는 재정의 필요(단일 값 또는 다회 샘플 최대)
- DOE 설정값 (7개, 변경 없음): doe_li, jm_pressure, jm_feed, jm_bed, jm_rpm,
  jm_airflow, jm_time
- 변경 (1개): feed_std 폐기 → mix_li_std (혼합품 Li/메탈비 산포)로 대체.
  혼합 종료·공급 직전 혼합품을 여러 차례 샘플링해 ICP로 Li/메탈비를 측정하고
  샘플 간 표준편차를 구한다. 산포가 크면 혼합 불균일 → 편석(SEGREGATION)
  근거로 사용. CONTRIBUTION_SETS의 EDS_RATIO_OFF 계수를 {"mix_li_std": 1}로
  교체. 샘플링 횟수는 미정 (사용자 실제 공정: 혼합 종료·공급 직전 다회 샘플링 ICP Li/메탈비).
- 신규: 압력 특징 — 유지존(15~22존) 최저 압력 atm_min 하나만 사용. 10 mmH2O 밑으로
  떨어지면 외기 유입, 치명적. 외기 유입 시 수분이 LiOH와 반응해 잔류 리튬을
  만들어 최악의 경우(사용자 확인, 2026-11-15). 매핑은 EXLI_HIGH의 MOISTURE_EXPOSURE
  후보 방향으로 확정(사용자 확인, 2026-11-15). 단, 실제 공정에선 이슈가 거의 발생하지
  않는 희귀 케이스. 이름은 press_min이 아니라 atm_min(사용자 지정, 2026-11-15).
  유지존 평균 압력(press_hold_mean)은 불필요. 단위 mmH2O.
  점수 방식 확정(사용자 결정, 2026-11-15): 임계 보너스 +10(atm_min<10일 때만 +10).
  연속 z-score(계수 -1) 적용 시 EXLI_HIGH 61/68(89.7%)로 떨어졌고, 대안 측정에서
  +6 → 68/68, +4 → 66/68, atm_min 제외 → 64/68. 이진 사건엔 이진 항이 맞는 구조.
  +10은 +6보다 여유를 둔 값.

## 영향 범위
1. 생성기 (validation_seed2/generate_mes_data_seed2.py 계열): 존별 프로파일은
   5개 채널만 생성. LOT 단위 값은 LOT당 1개씩 생성. 압력 프로파일 신규
   (미소 양압, 구간/지점별 변동).
2. 스키마 (backend/gen_wide_schema.py, schema_mariadb.sql): process_params
   컬럼 축소. LOT 단위 랩값 저장 위치 결정 필요(새 테이블 또는 기존 LOT 단위
   테이블 확장).
3. cause.py: lot_features() 재작성 — ch() 호출은 5개 존별 채널만.
   LOT 단위 값은 별도 조회. FEATURES·RANKING_SETS·CONTRIBUTION_SETS의
   계수/특징 재검토 (특히 feed_std, na/fe/cu_max).
4. 검증: 원인추정 재검증(validate_cause.py) — v13 수치(197/197 등)는 무효화되고
   새로 측정. 예측 모듈 재학습(특징 변경).
5. 문서·포트폴리오: v13 수치·RAG 문서·스크린샷 중 데이터 모델 언급 부분 업데이트.

## 미정 사항 (사용자 결정 필요)
1. ~~feed_std 대체: 편석(SEGREGATION) 근거 특징을 무엇으로 할 것인가.~~ → 해결: mix_li_std. 샘플링 5회로 확정(사용자 확인, 2026-11-15).
2. ~~압력 특징: 반응기 온도 영역(유지존) 압력 10~20 유지가 정상(사용자 실제 공정), 낮아지면 외기 유입 위험 → press_hold_mean(유지존 평균 압력)/press_min(최저 압력) 후보. 단위 mmH2O(사용자 확인, 2026-11-15).~~ → 해결: atm_min(유지존 최저 압력) 하나만 사용. 임계값 10 mmH2O, 이하 시 외기 유입 치명적. press_hold_mean은 불필요. 매핑은 EXLI_HIGH의 MOISTURE_EXPOSURE 방향으로 확정(실제론 희귀 케이스).
3. ~~압력 측정 단위: 32존 전부 vs 구간/지점별 몇 개 포인트.~~ → 해결: 유지존(15~22존)만 측정(사용자 확인, 2026-11-15).
4. ~~LOT 단위 랩값(Na/Fe/Cu/Li 실측) 저장 위치: 새 테이블 vs 기존 테이블 확장. 사용자가 "LOT 랩값" 용어를 이해 못함 — 설명 후 결정 필요.~~ → 해결: 새 테이블로 확정(사용자 확인, 2026-11-15). LOT당 1행, 가칭 lot_lab.
5. ~~na/fe/cu의 "최대" 특징 유지 여부: 단일 값으로 둘지, 다회 샘플 최대값으로 할지.~~ → 해결: 이물분석(Na/Fe/Cu)은 단일값으로 확정(사용자 확인, 2026-11-15). _max 특징 폐기.
