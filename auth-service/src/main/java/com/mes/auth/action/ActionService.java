package com.mes.auth.action;

import com.mes.auth.predict.FastApiClient;
import java.time.LocalDate;
import java.util.Comparator;
import java.util.List;
import java.util.Map;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

/** 조치 등록·조회·상태 변경. 현재 추정(defectType·1위 원인)은
 *  피드백과 같이 FastAPI에서 가져와 기록한다. */
@Service
public class ActionService {

    /** 상태 전이표. 뒤로 가는 것은 IN_PROGRESS → OPEN만 허용한다. */
    private static final Map<LotAction.Status, List<LotAction.Status>> ALLOWED_TRANSITIONS =
            Map.of(
                    LotAction.Status.OPEN,
                    List.of(LotAction.Status.IN_PROGRESS, LotAction.Status.CLOSED),
                    LotAction.Status.IN_PROGRESS,
                    List.of(LotAction.Status.VERIFIED, LotAction.Status.OPEN),
                    LotAction.Status.VERIFIED,
                    List.of(LotAction.Status.CLOSED),
                    LotAction.Status.CLOSED,
                    List.of());

    /** 큐 정렬용 상태 순서 (열림 → 진행 중 → 검증 완료 → 닫음). */
    private static final Map<LotAction.Status, Integer> STATUS_ORDER = Map.of(
            LotAction.Status.OPEN, 0,
            LotAction.Status.IN_PROGRESS, 1,
            LotAction.Status.VERIFIED, 2,
            LotAction.Status.CLOSED, 3);

    private final LotActionRepository actions;
    private final FastApiClient fastApiClient;

    public ActionService(LotActionRepository actions, FastApiClient fastApiClient) {
        this.actions = actions;
        this.fastApiClient = fastApiClient;
    }

    /** 상태 전이가 허용되는지 확인한다 (단위 테스트용 정적 메서드). */
    public static boolean isTransitionAllowed(LotAction.Status from, LotAction.Status to) {
        if (from == null || to == null || from == to) {
            return false;
        }
        return ALLOWED_TRANSITIONS.getOrDefault(from, List.of()).contains(to);
    }

    public LotAction create(String lotId, String category, String actionType,
                            String detail, String equipment, String assignee,
                            LocalDate dueDate, String author, String token) {
        if (!ActionCatalog.isValidCategory(category)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,
                    "범주는 5M1E 값이어야 합니다");
        }
        if (!ActionCatalog.isValidActionType(category, actionType)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,
                    "조치 종류가 해당 범주의 것이 아닙니다");
        }
        if (!ActionCatalog.isValidEquipment(equipment)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,
                    "설비 값이 올바르지 않습니다");
        }
        String detailText = detail == null ? null : detail.trim();
        if (detailText == null || detailText.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,
                    "조치 상세를 적어야 합니다");
        }
        String assigneeText = trimOrNull(assignee);

        // 현재 추정을 FastAPI에서 가져온다. LOT이 없으면 404가 그대로 나간다.
        Map<String, Object> cause = fastApiClient.getLotCause(lotId, token);
        String defectType = (String) cause.get("defect_type");
        String estimatedCause = null;
        if (Boolean.TRUE.equals(cause.get("supported"))) {
            estimatedCause = topCandidateCode(cause);
        }
        return actions.save(new LotAction(
                lotId, defectType, estimatedCause, category, actionType,
                detailText, equipment, assigneeText, dueDate, author));
    }

    public List<LotAction> listByLot(String lotId) {
        return actions.findByLotIdOrderByCreatedAtDesc(lotId);
    }

    /** 조치 큐. 상태 순서 후 생성일 내림차순으로 정렬하고 페이징한다. */
    public List<LotAction> listQueue(LotAction.Status status, String category,
                                     int limit, int offset) {
        if (category != null && !ActionCatalog.isValidCategory(category)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,
                    "범주는 5M1E 값이어야 합니다");
        }
        List<LotAction> all = actions.findQueue(status, category);
        all.sort(Comparator
                .comparingInt((LotAction a) -> STATUS_ORDER.get(a.getStatus()))
                .thenComparing(LotAction::getCreatedAt, Comparator.reverseOrder()));
        int from = Math.min(offset, all.size());
        int to = Math.min(from + limit, all.size());
        return all.subList(from, to);
    }

    public LotAction update(Long id, LotAction.Status status,
                            String verificationResult, String assignee,
                            LocalDate dueDate) {
        LotAction action = actions.findById(id)
                .orElseThrow(() -> new ResponseStatusException(
                        HttpStatus.NOT_FOUND, "조치가 없습니다"));
        if (status != null && status != action.getStatus()) {
            if (!isTransitionAllowed(action.getStatus(), status)) {
                throw new ResponseStatusException(HttpStatus.BAD_REQUEST,
                        "허용되지 않은 상태 변경입니다: "
                                + action.getStatus() + " → " + status);
            }
            if (status == LotAction.Status.VERIFIED) {
                String result = verificationResult == null
                        ? null : verificationResult.trim();
                if (result == null || result.isEmpty()) {
                    throw new ResponseStatusException(HttpStatus.BAD_REQUEST,
                            "검증 완료로 바꿀 때는 검증 결과를 적어야 합니다");
                }
                action.setVerificationResult(result);
            }
            action.setStatus(status);
        } else if (verificationResult != null) {
            String result = verificationResult.trim();
            action.setVerificationResult(result.isEmpty() ? null : result);
        }
        if (assignee != null) {
            action.setAssignee(trimOrNull(assignee));
        }
        if (dueDate != null) {
            action.setDueDate(dueDate);
        }
        return actions.save(action);
    }

    /** 1위 후보의 원인 코드. 후보가 없으면 null. */
    @SuppressWarnings("unchecked")
    private String topCandidateCode(Map<String, Object> cause) {
        Object candidates = cause.get("candidates");
        if (!(candidates instanceof List<?> list) || list.isEmpty()) {
            return null;
        }
        Object first = list.get(0);
        if (!(first instanceof Map<?, ?> candidate)) {
            return null;
        }
        Object code = candidate.get("code");
        return code == null ? null : code.toString();
    }

    private static String trimOrNull(String value) {
        if (value == null) {
            return null;
        }
        String trimmed = value.trim();
        return trimmed.isEmpty() ? null : trimmed;
    }
}
