package com.mes.auth.feedback;

import java.security.Principal;
import java.time.LocalDateTime;
import java.util.List;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** 원인추정 피드백. 작성은 OPERATOR·ADMIN만 (SecurityConfig에서 제한한다),
 *  조회는 토큰이 있는 사용자면 누구나 할 수 있다. */
@RestController
@RequestMapping("/api/lots")
public class FeedbackController {

    private final FeedbackService service;

    public FeedbackController(FeedbackService service) {
        this.service = service;
    }

    public record FeedbackRequest(CauseFeedback.Verdict verdict,
                                  String actualCause, String comment) {
    }

    public record FeedbackResponse(Long id, String lotId, String defectType,
                                   String estimatedCause, CauseFeedback.Verdict verdict,
                                   String actualCause, String comment,
                                   String author, LocalDateTime createdAt) {
        static FeedbackResponse from(CauseFeedback f) {
            return new FeedbackResponse(f.getId(), f.getLotId(), f.getDefectType(),
                    f.getEstimatedCause(), f.getVerdict(), f.getActualCause(),
                    f.getComment(), f.getAuthor(), f.getCreatedAt());
        }
    }

    @PostMapping("/{lotId}/feedback")
    public FeedbackResponse submit(@PathVariable String lotId,
                                   @RequestBody FeedbackRequest req,
                                   @RequestHeader("Authorization") String authorization,
                                   Principal principal) {
        String token = authorization.startsWith("Bearer ")
                ? authorization.substring(7) : authorization;
        CauseFeedback saved = service.submit(lotId, req.verdict(), req.actualCause(),
                req.comment(), principal.getName(), token);
        return FeedbackResponse.from(saved);
    }

    @GetMapping("/{lotId}/feedback")
    public List<FeedbackResponse> list(@PathVariable String lotId) {
        return service.list(lotId).stream().map(FeedbackResponse::from).toList();
    }
}
