package com.mes.auth.feedback;

import com.mes.auth.predict.FastApiClient;
import java.util.List;
import java.util.Map;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

/** 추정 피드백 작성·조회. 현재 추정은 FastAPI에서 가져와 기록한다. */
@Service
public class FeedbackService {

    private final CauseFeedbackRepository feedbacks;
    private final FastApiClient fastApiClient;

    public FeedbackService(CauseFeedbackRepository feedbacks, FastApiClient fastApiClient) {
        this.feedbacks = feedbacks;
        this.fastApiClient = fastApiClient;
    }

    public CauseFeedback submit(String lotId, CauseFeedback.Verdict verdict,
                                String actualCause, String comment,
                                String author, String token) {
        if (verdict == null) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "verdict가 필요합니다");
        }
        String actual = actualCause == null ? null : actualCause.trim();
        if (actual != null && actual.isEmpty()) {
            actual = null;
        }
        if (verdict == CauseFeedback.Verdict.DISAGREE && actual == null) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,
                    "틀리다고 할 때는 실제 원인을 적어야 합니다");
        }

        // 현재 추정을 FastAPI에서 가져온다. LOT이 없으면 404가 그대로 나간다.
        Map<String, Object> cause = fastApiClient.getLotCause(lotId, token);
        String defectType = (String) cause.get("defect_type");
        String estimatedCause = null;
        if (Boolean.TRUE.equals(cause.get("supported"))) {
            estimatedCause = topCandidateCode(cause);
        }
        if (verdict == CauseFeedback.Verdict.AGREE && estimatedCause == null) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,
                    "추정이 없는 LOT에는 '맞다'를 남길 수 없습니다");
        }
        // 맞다고 하면 실제 원인은 1위 코드와 같다.
        if (verdict == CauseFeedback.Verdict.AGREE) {
            actual = estimatedCause;
        }

        String commentText = comment == null ? null : comment.trim();
        if (commentText != null && commentText.isEmpty()) {
            commentText = null;
        }
        return feedbacks.save(new CauseFeedback(
                lotId, defectType, estimatedCause, verdict, actual, commentText, author));
    }

    public List<CauseFeedback> list(String lotId) {
        return feedbacks.findByLotIdOrderByCreatedAtDesc(lotId);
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
}
