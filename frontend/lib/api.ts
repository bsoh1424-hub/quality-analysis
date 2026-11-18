// API 호출 모음 — FastAPI 서버(http://127.0.0.1:8000)와 통신한다.
// 화면 컴포넌트는 이 함수들만 부르면 된다 (fetch 주소가 흩어지지 않게).
// Spring 서비스(http://127.0.0.1:8080)는 인증과 새 기능(LOT 특징값 자동 입력)을 맡는다.
const API_BASE = "http://127.0.0.1:8000";
const AUTH_BASE = "http://127.0.0.1:8080";

const TOKEN_KEY = "mes_token";

// 토큰은 localStorage에 둔다 (슬라이스 1 방식. httpOnly 쿠키는 이후 개선 과제).
export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string) {
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
  window.localStorage.removeItem(TOKEN_KEY);
}

// 401이 오면 토큰을 버리고 로그인 페이지로 보낸다 (로그인 페이지 자체는 제외).
function handleUnauthorized() {
  if (typeof window === "undefined") return;
  clearToken();
  if (window.location.pathname !== "/login") {
    window.location.href = "/login";
  }
}

function authHeaders(): Record<string, string> {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

// 로그인: Spring /api/auth/login → 토큰 저장
export async function login(username: string, password: string): Promise<void> {
  const res = await fetch(`${AUTH_BASE}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (!res.ok) throw new Error("아이디 또는 비밀번호가 올바르지 않습니다");
  const data = await res.json();
  setToken(data.token);
}

export interface Me {
  username: string;
  role: string;
}

export async function getMe(): Promise<Me> {
  const res = await fetch(`${AUTH_BASE}/api/auth/me`, {
    headers: authHeaders(),
  });
  if (res.status === 401) handleUnauthorized();
  if (!res.ok) throw new Error(`/api/auth/me 요청 실패 (${res.status})`);
  return res.json() as Promise<Me>;
}

// 로그아웃: 서버에 기록을 남기고 토큰을 버린다.
export async function logout(): Promise<void> {
  try {
    await fetch(`${AUTH_BASE}/api/auth/logout`, {
      method: "POST",
      headers: authHeaders(),
    });
  } catch {
    // 로그아웃 호출이 실패해도 토큰은 버린다.
  }
  clearToken();
}

export interface CauseEstimateSummary {
  code: string;
  name: string;
  score: number | null;
  source: "estimate" | "mme" | "compound";
}

export interface LotSummary {
  lot_id: string;
  product: string;
  started_at: string;
  ended_at: string;
  result: string;
  defect_type: string | null;
  // 불량 유형 표시명 (defect_type 코드 전체 매핑 — UNKNOWN은 불량 유형이
  // 아니라 null). 정정된 정의 (V13_DESIGN.md §18): 특정됐을 때의 불량 유형.
  defect_type_name: string | null;
  // 원인 판정: 특정 LOT은 추정기 1위 후보, UNKNOWN은 MME 요인 또는
  // "복합원인", PASS는 null (표시 없음).
  cause_estimate: CauseEstimateSummary | null;
  // 품질 위반 유형 (불량 유형 정립): 실측값 + DB quality_specs에서 유도.
  // PASS 행도 계산해서 붙이고, 화면 표시 여부(PASS는 "-")는 컴포넌트에서 정한다.
  quality_defect_types: QualityDefectType[];
}

export interface LotListResponse {
  total: number;
  items: LotSummary[];
}

export interface QualityItem {
  test_item: string;
  value: number;
  spec_min: number | null;
  spec_max: number | null;
  warn_min: number | null;
  warn_max: number | null;
}

export interface QualityDefectType {
  code: string;
  name: string;
}

export interface LotDetailData {
  lot: LotSummary & { equipment_id: string };
  quality: QualityItem[];
  quality_defect_types: QualityDefectType[];
  cause_estimate: CauseEstimateSummary | null;
  hold_zone: { temp_avg: number; temp_max: number; o2_avg: number };
  events: { ts: string; equipment_id: string; event_type: string; code: string; message: string }[];
}

export interface Stats {
  total: number;
  pass: number;
  fail: number;
  fail_rate: number;
  yield_rate: number;
  top_defect: { defect_type: string; count: number } | null;
  top_defect_share: number;
  estimated: number;
  unestimated: number;
  coverage: number;
  by_defect: { defect_type: string; count: number }[];
}

export interface CauseEvidence {
  feature: string;
  unit: string;
  lot_value: number;
  pass_mean: number;
  pass_std: number;
  z: number;
  contribution?: number; // 기여도 모드에서만 존재 (이 유형 쪽으로 미는 정도)
}

export interface CauseCandidate {
  code: string;
  name: string;
  score: number;
  evidence: CauseEvidence[];
}

// 원인 추정 결과. supported=false면 이 불량 유형은 아직 추정 대상이 아니다.
export interface CauseEstimate {
  lot_id: string;
  defect_type: string;
  supported: boolean;
  message?: string;
  mode?: string;
  verdict?: string;
  verdict_level?: string;
  margin?: number | null;
  note?: string;
  candidates?: CauseCandidate[];
}

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, { headers: authHeaders() });
  if (res.status === 401) handleUnauthorized();
  if (!res.ok) throw new Error(`${path} 요청 실패 (${res.status})`);
  return res.json() as Promise<T>;
}

// 품질 현황 집계: 전체 LOT 수, 불량률·수율, 최다 불량 유형,
// 원인 추정 커버리지·미추정 건수, 불량 유형별 건수
export const getStats = () => getJson<Stats>("/api/stats");

// LOT 목록: result 필터(PASS/FAIL), limit/offset 페이지네이션
export function getLots({ result = "", limit = 50, offset = 0 } = {}) {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (result) params.set("result", result);
  return getJson<LotListResponse>(`/api/lots?${params}`);
}

// LOT 상세: 기본 정보 + 품질 패널 + 유지존 요약 + 이벤트
export const getLotDetail = (lotId: string) =>
  getJson<LotDetailData>(`/api/lots/${lotId}`);

// 원인 추정: MES 데이터 기반 (품질 패널·정답키는 쓰지 않는다)
export const getLotCause = (lotId: string) =>
  getJson<CauseEstimate>(`/api/lots/${lotId}/cause`);

// 예측 경고 (Phase 7: 3σ·6σ·규격 3단계 + v11 규격 경고 밴드).
// status는 ok(정상)/warn(주의)/alert(이탈 예상).
export interface PredictWarning {
  status: "ok" | "warn" | "alert";
  z: number;
  target: number;
  sigma: number;
  spec_min: number | null;
  spec_max: number | null;
  warn_min: number | null;
  warn_max: number | null;
  reason: string | null;
  low_confidence: boolean;
}

export interface WarningSummary {
  ok: number;
  warn: number;
  alert: number;
}

// 랩 결과 사전 예측: 실측 집계값 기반 OOF 예측값 + 실제 랩 값 + 항목별 OOF R²/MAE
// v13: prediction_source("oof" | "test"), 학습 R²·간격, 주요 동인(상위 2개) 추가.
export interface Importance {
  feature: string;
  importance: number;
}

export interface PredictItem extends PredictWarning {
  test_item: string;
  predicted: number;
  prediction_source: "oof" | "test" | null;
  actual: number;
  r2: number | null;
  mae: number | null;
  train_r2: number | null;
  gap: number | null;
  importances: Importance[];
}

export interface PredictResponse {
  lot_id: string;
  model: string;
  model_version: string;
  mean_r2: number;
  mean_r2_excl_fe_cu: number;
  mean_train_r2: number | null;
  mean_train_r2_excl_fe_cu: number | null;
  note: string;
  items: PredictItem[];
  summary: WarningSummary;
}

export const getLotPredict = (lotId: string) =>
  getJson<PredictResponse>(`/api/lots/${lotId}/predict`);

// 데이터 예측 페이지용: 폼 기본값·학습 범위·항목별 신뢰도
export interface PredictMetaFeature {
  key: string;
  label: string;
  unit: string;
  default: number;
  min: number;
  max: number;
}

export interface PredictMetaItem {
  test_item: string;
  r2: number | null;
  mae: number | null;
  train_r2: number | null;
  gap: number | null;
  importances: Importance[];
}

export interface PredictMeta {
  model: string;
  model_version: string;
  features: PredictMetaFeature[];
  items: PredictMetaItem[];
  note: string;
  importances_mean_top5: Importance[];
  importances_note: string;
}

export const getPredictMeta = () => getJson<PredictMeta>("/api/predict/meta");

// 데이터 예측 페이지용: 사용자 입력 특징값 → 품질 22개 항목 예측
// v13: 학습 R²·간격, 주요 동인(상위 2개) 추가.
export interface PredictCustomItem extends PredictWarning {
  test_item: string;
  predicted: number;
  r2: number | null;
  mae: number | null;
  train_r2: number | null;
  gap: number | null;
  importances: Importance[];
}

export interface PredictCustomResponse {
  model: string;
  items: PredictCustomItem[];
  warnings: string[];
  summary: WarningSummary;
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(body),
  });
  if (res.status === 401) handleUnauthorized();
  if (!res.ok) throw new Error(`${path} 요청 실패 (${res.status})`);
  return res.json() as Promise<T>;
}

export const postPredict = (features: Record<string, number>) =>
  postJson<PredictCustomResponse>("/api/predict", { features });

// LOT 자동 입력: Spring /api/lots/{id}/features → 그 LOT의 실측 집계 특징 24개.
// (Spring이 FastAPI에 위임해 값을 가져온다.)
// evidence: 특징별 LOT 값·PASS 평균·PASS 표준편차·z (|z| 내림차순).
// sets: DOE 설정값 12개.
export interface LotFeatureRow {
  key: string;
  feature: string;
  unit: string;
  lot_value: number;
  pass_mean: number;
  pass_std: number;
  z: number;
}

export interface LotFeatures {
  lot_id: string;
  features: Record<string, number>;
  evidence: LotFeatureRow[];
  sets: Record<string, number | null>;
}

// DOE 설정값 12개 (표시 순서·라벨·단위). 키는 lot_doe_settings 컬럼명 그대로 쓴다.
export const DOE_SET_VALUES: { key: string; label: string; unit: string }[] = [
  { key: "temp_offset", label: "소성 온도 오프셋", unit: "℃" },
  { key: "o2_set", label: "산소 설정", unit: "%" },
  { key: "li_ratio_set", label: "Li 투입비 설정", unit: "" },
  { key: "speed_factor", label: "이송속도 계수", unit: "" },
  { key: "feed_set", label: "공급속도 설정", unit: "kg/min" },
  { key: "mixer_set", label: "혼합기 설정", unit: "" },
  { key: "jm_pressure", label: "분쇄 압력 설정", unit: "bar" },
  { key: "jm_feed", label: "분체 공급속도 설정", unit: "kg/min" },
  { key: "jm_bed", label: "베드량 설정", unit: "kg" },
  { key: "jm_rpm", label: "분급휠 속도 설정", unit: "rpm" },
  { key: "jm_airflow", label: "에어 유량 설정", unit: "m³/min" },
  { key: "jm_time", label: "분쇄 시간 설정", unit: "분" },
];

async function getAuthJson<T>(path: string): Promise<T> {
  const res = await fetch(`${AUTH_BASE}${path}`, { headers: authHeaders() });
  if (res.status === 401) handleUnauthorized();
  if (!res.ok) throw new Error(`${path} 요청 실패 (${res.status})`);
  return res.json() as Promise<T>;
}

export const getLotFeatures = (lotId: string) =>
  getAuthJson<LotFeatures>(`/api/lots/${lotId}/features`);

// 추정 피드백: Spring /api/lots/{id}/feedback (새 기능이라 Spring이 맡는다).
// 작성은 OPERATOR·ADMIN만, 조회는 토큰이 있으면 누구나 할 수 있다.
export type FeedbackVerdict = "AGREE" | "DISAGREE" | "UNSURE";

export interface CauseFeedbackItem {
  id: number;
  lot_id: string;
  defect_type: string;
  estimated_cause: string | null;
  verdict: FeedbackVerdict;
  actual_cause: string | null;
  comment: string | null;
  author: string;
  created_at: string;
}

export const getLotFeedback = (lotId: string) =>
  getAuthJson<CauseFeedbackItem[]>(`/api/lots/${lotId}/feedback`);

async function postAuthJson<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${AUTH_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(body),
  });
  if (res.status === 401) handleUnauthorized();
  if (!res.ok) throw new Error(`${path} 요청 실패 (${res.status})`);
  return res.json() as Promise<T>;
}

export const postLotFeedback = (
  lotId: string,
  // Spring API는 snake_case로 주고받는다 (FastAPI와 같은 관례).
  body: { verdict: FeedbackVerdict; actual_cause?: string; comment?: string },
) => postAuthJson<CauseFeedbackItem>(`/api/lots/${lotId}/feedback`, body);

// 조치 등록 (Phase 9): 5M1E 구조화 조치. Spring /api/actions (새 기능이라 Spring이 맡는다).
// 범주·조치 종류는 선택지로 고정하고, 상세 설명만 String으로 적는다.
export interface ActionMetaOption {
  code: string;
  label: string;
}

export interface ActionMetaCategory {
  code: string;
  label: string;
  action_types: ActionMetaOption[];
}

export interface ActionMeta {
  categories: ActionMetaCategory[];
  equipments: ActionMetaOption[];
  statuses: ActionMetaOption[];
}

export type ActionStatus = "OPEN" | "IN_PROGRESS" | "VERIFIED" | "CLOSED";

export interface LotActionItem {
  id: number;
  lot_id: string;
  defect_type: string;
  estimated_cause: string | null;
  category: string;
  action_type: string;
  detail: string;
  equipment: string | null;
  assignee: string | null;
  due_date: string | null;
  status: ActionStatus;
  verification_result: string | null;
  created_by: string;
  created_at: string;
  updated_at: string;
  closed_at: string | null;
}

export const getActionsMeta = () =>
  getAuthJson<ActionMeta>("/api/actions/meta");

export const getLotActions = (lotId: string) =>
  getAuthJson<LotActionItem[]>(`/api/lots/${lotId}/actions`);

export const postLotAction = (
  lotId: string,
  // Spring API는 snake_case로 주고받는다 (FastAPI와 같은 관례).
  body: {
    category: string;
    action_type: string;
    detail: string;
    equipment?: string;
    assignee?: string;
    due_date?: string;
  },
) => postAuthJson<LotActionItem>(`/api/lots/${lotId}/actions`, body);

export const getActionQueue = (status = "", category = "", limit = 50, offset = 0) => {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  });
  if (status) params.set("status", status);
  if (category) params.set("category", category);
  return getAuthJson<LotActionItem[]>(`/api/actions?${params}`);
};

async function patchAuthJson<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${AUTH_BASE}${path}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(body),
  });
  if (res.status === 401) handleUnauthorized();
  if (!res.ok) throw new Error(`${path} 요청 실패 (${res.status})`);
  return res.json() as Promise<T>;
}

export const patchAction = (
  id: number,
  body: {
    status?: ActionStatus;
    verification_result?: string;
    assignee?: string;
    due_date?: string;
  },
) => patchAuthJson<LotActionItem>(`/api/actions/${id}`, body);

// UNKNOWN 큐: 미추정 LOT 목록 + 피드백 여부 (새 기능이라 Spring이 맡는다).
// quality_defect_types는 품질 규격 위반으로 유도한 품질 불량 유형
// (v13 표시 패치 — 원인 미특정 옆에 함께 보여준다).
// cause_estimate는 FastAPI /api/lots/unestimated의 원인 판정을 Spring이
// 그대로 옮긴 것 (MME 요인 또는 "복합원인" — 정정된 정의, V13_DESIGN.md §18).
export interface UnknownQueueItem {
  lot_id: string;
  defect_type: string;
  result: string;
  ended_at: string;
  has_feedback: boolean;
  feedback_count: number;
  cause_estimate: CauseEstimateSummary | null;
  quality_defect_types: QualityDefectType[];
}

export interface UnknownQueueResponse {
  total: number;
  items: UnknownQueueItem[];
}

export const getUnknownQueue = (limit = 50, offset = 0) =>
  getAuthJson<UnknownQueueResponse>(
    `/api/unknown-queue?limit=${limit}&offset=${offset}`,
  );

// 유사 LOT: 한 LOT과 가장 비슷한 LOT들 (Spring이 FastAPI에 위임해 계산한다).
export interface SimilarLotDiff {
  feature: string;
  unit: string;
  target_value: number;
  similar_value: number;
  z_diff: number;
}

export interface SimilarLot {
  lot_id: string;
  result: string;
  defect_type: string;
  distance: number;
  top_diffs: SimilarLotDiff[];
}

export interface SimilarLotsResponse {
  lot_id: string;
  similar: SimilarLot[];
}

export const getSimilarLots = (lotId: string, limit = 5) =>
  getAuthJson<SimilarLotsResponse>(`/api/lots/${lotId}/similar?limit=${limit}`);

// SPC 관리도: 개별값 관리도 데이터 (Spring이 FastAPI에 위임해 계산한다).
export interface SpcPoint {
  lot_id: string;
  index: number;
  value: number;
  result: string;
  out_of_control: boolean;
  rules: string[];
}

export interface SpcViolation {
  lot_id: string;
  index: number;
  value: number;
  rule: string;
}

export interface SpcResponse {
  test_item: string;
  n: number;
  center: number;
  ucl: number;
  lcl: number;
  spec_min: number | null;
  spec_max: number | null;
  points: SpcPoint[];
  violations: SpcViolation[];
}

export const getSpc = (testItem: string, limit = 2000) =>
  getAuthJson<SpcResponse>(`/api/spc?test_item=${testItem}&limit=${limit}`);

// 품질 항목 22개 (드롭다운용). 키는 DB 컬럼명 그대로 쓴다.
export const QUALITY_ITEMS: { key: string; label: string }[] = [
  { key: "d50_um", label: "D50" },
  { key: "pre_mill_d50_um", label: "분쇄 전 D50" },
  { key: "fines_pct", label: "미분율" },
  { key: "bet_m2g", label: "BET 비표면적" },
  { key: "li2co3_ppm", label: "Li2CO3" },
  { key: "lioh_ppm", label: "LiOH" },
  { key: "moisture_ppm", label: "수분" },
  { key: "xrd_a_axis", label: "a축" },
  { key: "xrd_c_axis", label: "c축" },
  { key: "xrd_i003_i104", label: "I003/I104" },
  { key: "li_ni_mixing_pct", label: "Li/Ni 혼합" },
  { key: "grain_size_nm", label: "결정립 크기" },
  { key: "eds_ni_pct", label: "EDS Ni" },
  { key: "eds_co_pct", label: "EDS Co" },
  { key: "eds_mn_pct", label: "EDS Mn" },
  { key: "eds_ni_std", label: "EDS Ni 편차" },
  { key: "sem_single_pct", label: "SEM 단결정 비율" },
  { key: "fe_mag_ppb", label: "Fe (자성)" },
  { key: "cu_ppb", label: "Cu" },
  { key: "psd_span", label: "PSD span" },
  { key: "discharge_capacity_mah_g", label: "방전 용량" },
  { key: "initial_efficiency_pct", label: "초기 효율" },
];

// v13 MLOps — 모델 모니터링·재학습·롤백. 제어/이력/감사는 Spring이 맡는다.
// 조회는 FastAPI 직접, 트리거·이력·롤백은 Spring 경유.
export interface ModelMetricsItem {
  r2: number | null;
  mae: number | null;
  train_r2: number | null;
  gap: number | null;
}

export interface ModelMetrics {
  model_version: string;
  oof: {
    mean_r2: number;
    mean_r2_excl_fe_cu: number;
    mean_train_r2: number | null;
    mean_train_r2_excl_fe_cu: number | null;
    items: Record<string, ModelMetricsItem>;
  };
  test: {
    mean_r2: number;
    mean_r2_excl_fe_cu: number;
    mean_mae: number;
    items: Record<string, { r2: number; mae: number }>;
  };
  warnings: WarningMetrics;
}

export interface WarningMetrics {
  definition: string;
  oof_train: {
    counts: { tp: number; fp: number; fn: number; tn: number };
    recall: number;
    precision: number;
    false_warning_rate: number;
    per_defect_recall: Record<
      string,
      { warned: number; total: number; recall: number }
    >;
  };
  test: {
    counts: { tp: number; fp: number; fn: number; tn: number };
    recall: number;
    precision: number;
    false_warning_rate: number;
    per_defect_recall: Record<
      string,
      { warned: number; total: number; recall: number }
    >;
  };
}

// 경고 정확도 = (TP+TN)/(TP+FP+FN+TN). counts에서 계산한다 (백엔드 수치 변경 없음).
// 소수 3자리로 표시한다 (재현율·정밀도와 같은 자리수).
export function warningAccuracy(c: {
  tp: number;
  fp: number;
  fn: number;
  tn: number;
}): string {
  return ((c.tp + c.tn) / (c.tp + c.fp + c.fn + c.tn)).toFixed(3);
}

export const getModelMetrics = () =>
  getJson<ModelMetrics>("/api/model/metrics");

export const getModelWarnings = () =>
  getJson<WarningMetrics>("/api/model/warnings");

export interface ModelMonitoring {
  model_version: string;
  recent_lots: number;
  drift: {
    out_of_range_ratio: number;
    top_features: { feature: string; count: number; rate: number }[];
  };
  coverage: {
    total: number;
    failed: number;
    estimated: number;
    coverage_rate: number;
  };
  warning_rate_oof: {
    warned_lots: number;
    n: number;
    rate: number;
    warned_fail: number;
  };
  oof_mean_r2_excl_fe_cu: number;
  test_mean_r2_excl_fe_cu: number | null;
}

export const getModelMonitoring = () =>
  getAuthJson<ModelMonitoring>("/api/model/monitoring");

export interface ModelVersionHistory {
  id: number;
  version: string | null;
  job_id: string | null;
  status: string;
  triggered_by: string;
  oof_r2_excl: number | null;
  test_r2_excl: number | null;
  gate_passed: boolean | null;
  note: string | null;
  created_at: string;
  updated_at: string;
}

export interface ModelVersions {
  current: string;
  backups: string[];
  history: ModelVersionHistory[];
}

export const getModelVersions = () =>
  getAuthJson<ModelVersions>("/api/model/versions");

export interface RetrainJob {
  job_id: string;
  status: "RUNNING" | "APPROVED" | "REJECTED" | "FAILED";
  note: string;
  gate: {
    oof_excl: number;
    oof_excl_old: number;
    test_excl: number;
    test_excl_old: number | null;
    passed: boolean;
  } | null;
  new_version: string | null;
  message: string;
}

export const postModelRetrain = (note = "") =>
  postAuthJson<RetrainJob>("/api/model/retrain", { note });

export const getModelRetrainStatus = (jobId: string) =>
  getAuthJson<RetrainJob>(`/api/model/retrain/${jobId}`);

export const postModelRollback = (version: string) =>
  postAuthJson<{ current: string; message: string }>("/api/model/rollback", {
    version,
  });

// RAG: 양극재 Q&A (가벼운 방식, 벡터 DB 없음). FastAPI 직접.
// 질문 → 상위 3개 청크 검색 → Ollama(exaone3.5:2.4b) 생성. 답 + 출처 반환.
export interface RagDocument {
  id: string;
  title: string;
  source: string;
  chunks: number;
}

export interface RagSource {
  doc_title: string;
  section: string;
  score: number;
}

export interface RagAskResponse {
  answer: string;
  sources: RagSource[];
  model: string;
}

export const getRagDocuments = () =>
  getJson<{ documents: RagDocument[] }>("/api/rag/documents");

export const postRagAsk = (question: string) =>
  postJson<RagAskResponse>("/api/rag/ask", { question });
