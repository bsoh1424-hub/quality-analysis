package com.mes.auth.action;

import java.security.Principal;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.util.List;
import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/** 조치 등록 (액션 루프). 등록·상태 변경은 OPERATOR·ADMIN만
 *  (SecurityConfig에서 제한한다), 조회는 토큰이 있는 사용자면 누구나 할 수 있다. */
@RestController
public class ActionController {

    private final ActionService service;

    public ActionController(ActionService service) {
        this.service = service;
    }

    public record ActionRequest(String category, String actionType, String detail,
                                String equipment, String assignee,
                                LocalDate dueDate) {
    }

    public record ActionUpdateRequest(LotAction.Status status,
                                      String verificationResult,
                                      String assignee, LocalDate dueDate) {
    }

    public record ActionResponse(Long id, String lotId, String defectType,
                                 String estimatedCause, String category,
                                 String actionType, String detail,
                                 String equipment, String assignee,
                                 LocalDate dueDate, LotAction.Status status,
                                 String verificationResult, String createdBy,
                                 LocalDateTime createdAt, LocalDateTime updatedAt,
                                 LocalDateTime closedAt) {
        static ActionResponse from(LotAction a) {
            return new ActionResponse(a.getId(), a.getLotId(), a.getDefectType(),
                    a.getEstimatedCause(), a.getCategory(), a.getActionType(),
                    a.getDetail(), a.getEquipment(), a.getAssignee(),
                    a.getDueDate(), a.getStatus(), a.getVerificationResult(),
                    a.getCreatedBy(), a.getCreatedAt(), a.getUpdatedAt(),
                    a.getClosedAt());
        }
    }

    /** 선택지 목록 (단일 출처: ActionCatalog). */
    @GetMapping("/api/actions/meta")
    public Map<String, Object> meta() {
        return Map.of(
                "categories", ActionCatalog.CATEGORIES,
                "equipments", ActionCatalog.EQUIPMENTS,
                "statuses", ActionCatalog.STATUSES);
    }

    @PostMapping("/api/lots/{lotId}/actions")
    public ActionResponse create(@PathVariable String lotId,
                                 @RequestBody ActionRequest req,
                                 @RequestHeader("Authorization") String authorization,
                                 Principal principal) {
        String token = authorization.startsWith("Bearer ")
                ? authorization.substring(7) : authorization;
        LotAction saved = service.create(lotId, req.category(), req.actionType(),
                req.detail(), req.equipment(), req.assignee(), req.dueDate(),
                principal.getName(), token);
        return ActionResponse.from(saved);
    }

    @GetMapping("/api/lots/{lotId}/actions")
    public List<ActionResponse> listByLot(@PathVariable String lotId) {
        return service.listByLot(lotId).stream().map(ActionResponse::from).toList();
    }

    /** 조치 큐 (열린 것 먼저). */
    @GetMapping("/api/actions")
    public List<ActionResponse> queue(
            @RequestParam(required = false) LotAction.Status status,
            @RequestParam(required = false) String category,
            @RequestParam(defaultValue = "50") int limit,
            @RequestParam(defaultValue = "0") int offset) {
        return service.listQueue(status, category, limit, offset)
                .stream().map(ActionResponse::from).toList();
    }

    @PatchMapping("/api/actions/{id}")
    public ActionResponse update(@PathVariable Long id,
                                 @RequestBody ActionUpdateRequest req) {
        LotAction updated = service.update(id, req.status(),
                req.verificationResult(), req.assignee(), req.dueDate());
        return ActionResponse.from(updated);
    }
}
