package com.mes.auth.unknownqueue;

import com.mes.auth.feedback.CauseFeedback;
import com.mes.auth.feedback.CauseFeedbackRepository;
import com.mes.auth.predict.FastApiClient;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;
import org.springframework.stereotype.Service;

/** UNKNOWN 큐: 미추정 LOT 목록에 피드백 여부를 붙여, 아직 안 본 LOT부터 보여준다. */
@Service
public class UnknownQueueService {

    private final FastApiClient fastApiClient;
    private final CauseFeedbackRepository feedbacks;

    public UnknownQueueService(FastApiClient fastApiClient,
                               CauseFeedbackRepository feedbacks) {
        this.fastApiClient = fastApiClient;
        this.feedbacks = feedbacks;
    }

    public record QualityDefectType(String code, String name) {
    }

    public record CauseEstimate(String code, String name, Double score,
                                String source) {
    }

    public record QueueItem(String lotId, String defectType, String result,
                            String endedAt, boolean hasFeedback, int feedbackCount,
                            CauseEstimate causeEstimate,
                            List<QualityDefectType> qualityDefectTypes) {
    }

    public record QueueResponse(int total, List<QueueItem> items) {
    }

    /** 미처리(피드백 없음)가 먼저, 그 안에서는 오래된 LOT부터. */
    @SuppressWarnings("unchecked")
    public QueueResponse getQueue(int limit, int offset, String token) {
        // 미추정 LOT은 수십 건 수준이라 전체를 가져와 정렬한 뒤 페이지를 자른다.
        // (FastAPI는 오래된 순으로 주는데, 피드백 여부를 먼저 보려면 전체 정렬이 필요하다.)
        Map<String, Object> page = fastApiClient.getUnestimatedLots(500, 0, token);
        int total = (Integer) page.get("total");
        List<Map<String, Object>> items = (List<Map<String, Object>>) page.get("items");
        List<String> lotIds = items.stream()
                .map(it -> (String) it.get("lot_id"))
                .toList();
        Map<String, Long> counts = feedbacks.findByLotIdIn(lotIds).stream()
                .collect(Collectors.groupingBy(CauseFeedback::getLotId,
                        Collectors.counting()));
        List<QueueItem> enriched = new ArrayList<>();
        for (Map<String, Object> it : items) {
            String lotId = (String) it.get("lot_id");
            long count = counts.getOrDefault(lotId, 0L);
            enriched.add(new QueueItem(
                    lotId,
                    (String) it.get("defect_type"),
                    (String) it.get("result"),
                    (String) it.get("ended_at"),
                    count > 0,
                    (int) count,
                    toCauseEstimate(it.get("cause_estimate")),
                    toQualityDefectTypes(it.get("quality_defect_types"))));
        }
        enriched.sort(Comparator.comparing(QueueItem::hasFeedback)
                .thenComparing(QueueItem::endedAt));
        int from = Math.min(offset, enriched.size());
        int to = Math.min(offset + limit, enriched.size());
        return new QueueResponse(total, enriched.subList(from, to));
    }

    /** FastAPI cause_estimate({code, name, score, source})를 그대로 옮긴다.
        필드가 없는 옛 응답이면 null (방어). score는 MME·복합원인에서 null이다. */
    @SuppressWarnings("unchecked")
    private static CauseEstimate toCauseEstimate(Object raw) {
        if (!(raw instanceof Map<?, ?> m)) return null;
        if (!(m.get("code") instanceof String code)
                || !(m.get("name") instanceof String name)) return null;
        Object scoreRaw = m.get("score");
        Double score = scoreRaw instanceof Number n ? n.doubleValue() : null;
        String source = m.get("source") instanceof String s ? s : null;
        return new CauseEstimate(code, name, score, source);
    }

    /** FastAPI quality_defect_types({code, name} 목록)를 그대로 옮긴다.
        필드가 없는 옛 응답이면 빈 목록 (방어). */
    @SuppressWarnings("unchecked")
    private static List<QualityDefectType> toQualityDefectTypes(Object raw) {
        if (!(raw instanceof List<?> list)) return List.of();
        List<QualityDefectType> out = new ArrayList<>();
        for (Object e : list) {
            if (e instanceof Map<?, ?> m
                    && m.get("code") instanceof String code
                    && m.get("name") instanceof String name) {
                out.add(new QualityDefectType(code, name));
            }
        }
        return out;
    }

    /** 한 LOT과 가장 비슷한 LOT들. 계산은 FastAPI에 위임한다. */
    public Map<String, Object> getSimilarLots(String lotId, int limit, String token) {
        return fastApiClient.getSimilarLots(lotId, limit, token);
    }
}
