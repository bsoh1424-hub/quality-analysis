package com.mes.auth.predict;

import java.util.Map;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.web.client.HttpStatusCodeException;
import org.springframework.web.client.RestClient;
import org.springframework.web.server.ResponseStatusException;

/** FastAPI 분석 엔진을 부르는 클라이언트. Spring은 분석 로직을 직접 구현하지 않고
 *  FastAPI에 위임한다 (원인추정 규칙·RF 모델이 FastAPI에 있기 때문). */
@Component
public class FastApiClient {

    private final RestClient restClient;

    public FastApiClient(@Value("${app.fastapi.base-url}") String baseUrl) {
        // RestClient.Builder 빈은 Boot 4 webmvc에서 자동 등록되지 않아
        // 정적 팩토리로 직접 만든다.
        this.restClient = RestClient.builder().baseUrl(baseUrl).build();
    }

    /** 한 LOT의 원인추정 결과를 FastAPI에서 가져온다 (피드백 기록용).
     *  호출자의 토큰을 그대로 전달한다 (FastAPI도 토큰을 검사한다). */
    @SuppressWarnings("unchecked")
    public Map<String, Object> getLotCause(String lotId, String token) {
        try {
            return restClient.get()
                    .uri("/api/lots/{lotId}/cause", lotId)
                    .header("Authorization", "Bearer " + token)
                    .retrieve()
                    .body(Map.class);
        } catch (HttpStatusCodeException e) {
            // FastAPI의 상태 코드를 그대로 돌려준다 (없는 LOT이면 404).
            throw new ResponseStatusException(e.getStatusCode(), "FastAPI 호출 실패");
        }
    }

    /** 미추정 LOT 목록을 FastAPI에서 가져온다 (UNKNOWN 큐용). */
    @SuppressWarnings("unchecked")
    public Map<String, Object> getUnestimatedLots(int limit, int offset, String token) {
        try {
            return restClient.get()
                    .uri(uri -> uri.path("/api/lots/unestimated")
                            .queryParam("limit", limit)
                            .queryParam("offset", offset)
                            .build())
                    .header("Authorization", "Bearer " + token)
                    .retrieve()
                    .body(Map.class);
        } catch (HttpStatusCodeException e) {
            throw new ResponseStatusException(e.getStatusCode(), "FastAPI 호출 실패");
        }
    }

    /** 한 LOT과 가장 비슷한 LOT들을 FastAPI에서 가져온다. */
    @SuppressWarnings("unchecked")
    public Map<String, Object> getSimilarLots(String lotId, int limit, String token) {
        try {
            return restClient.get()
                    .uri(uri -> uri.pathSegment("api", "lots", lotId, "similar")
                            .queryParam("limit", limit)
                            .build())
                    .header("Authorization", "Bearer " + token)
                    .retrieve()
                    .body(Map.class);
        } catch (HttpStatusCodeException e) {
            // FastAPI의 상태 코드를 그대로 돌려준다 (없는 LOT이면 404).
            throw new ResponseStatusException(e.getStatusCode(), "FastAPI 호출 실패");
        }
    }

    /** SPC 관리도 데이터를 FastAPI에서 가져온다. */
    @SuppressWarnings("unchecked")
    public Map<String, Object> getSpc(String testItem, int limit, String token) {
        try {
            return restClient.get()
                    .uri(uri -> uri.path("/api/spc")
                            .queryParam("test_item", testItem)
                            .queryParam("limit", limit)
                            .build())
                    .header("Authorization", "Bearer " + token)
                    .retrieve()
                    .body(Map.class);
        } catch (HttpStatusCodeException e) {
            throw new ResponseStatusException(e.getStatusCode(), "FastAPI 호출 실패");
        }
    }

    /** 모델 모니터링 결과를 FastAPI에서 가져온다 (v13 MLOps). */
    @SuppressWarnings("unchecked")
    public Map<String, Object> getModelMonitoring(String token) {
        try {
            return restClient.get()
                    .uri("/api/model/monitoring")
                    .header("Authorization", "Bearer " + token)
                    .retrieve()
                    .body(Map.class);
        } catch (HttpStatusCodeException e) {
            throw new ResponseStatusException(e.getStatusCode(), "FastAPI 호출 실패");
        }
    }

    /** 모델 버전 목록을 FastAPI에서 가져온다 (v13 MLOps). */
    @SuppressWarnings("unchecked")
    public Map<String, Object> getModelVersions(String token) {
        try {
            return restClient.get()
                    .uri("/api/model/versions")
                    .header("Authorization", "Bearer " + token)
                    .retrieve()
                    .body(Map.class);
        } catch (HttpStatusCodeException e) {
            throw new ResponseStatusException(e.getStatusCode(), "FastAPI 호출 실패");
        }
    }

    /** 재학습을 FastAPI에 트리거한다 (v13 MLOps). 202 {job_id, status}를 돌려준다. */
    @SuppressWarnings("unchecked")
    public Map<String, Object> postModelRetrain(String token) {
        try {
            return restClient.post()
                    .uri("/api/model/retrain")
                    .header("Authorization", "Bearer " + token)
                    .body(Map.of())
                    .retrieve()
                    .body(Map.class);
        } catch (HttpStatusCodeException e) {
            throw new ResponseStatusException(e.getStatusCode(), "FastAPI 호출 실패");
        }
    }

    /** 재학습 잡 상태를 FastAPI에서 가져온다 (v13 MLOps). */
    @SuppressWarnings("unchecked")
    public Map<String, Object> getModelRetrainStatus(String jobId, String token) {
        try {
            return restClient.get()
                    .uri("/api/model/retrain/{jobId}", jobId)
                    .header("Authorization", "Bearer " + token)
                    .retrieve()
                    .body(Map.class);
        } catch (HttpStatusCodeException e) {
            throw new ResponseStatusException(e.getStatusCode(), "FastAPI 호출 실패");
        }
    }

    /** 이전 버전으로 롤백한다 (v13 MLOps). */
    @SuppressWarnings("unchecked")
    public Map<String, Object> postModelRollback(String version, String token) {
        try {
            return restClient.post()
                    .uri("/api/model/rollback")
                    .header("Authorization", "Bearer " + token)
                    .body(Map.of("version", version))
                    .retrieve()
                    .body(Map.class);
        } catch (HttpStatusCodeException e) {
            throw new ResponseStatusException(e.getStatusCode(), "FastAPI 호출 실패");
        }
    }

    /** 한 LOT의 실측 집계 특징 21개를 FastAPI에서 가져온다.
     *  호출자의 토큰을 그대로 전달한다 (FastAPI도 토큰을 검사한다). */
    @SuppressWarnings("unchecked")
    public Map<String, Object> getLotFeatures(String lotId, String token) {
        try {
            return restClient.get()
                    .uri("/api/lots/{lotId}/features", lotId)
                    .header("Authorization", "Bearer " + token)
                    .retrieve()
                    .body(Map.class);
        } catch (HttpStatusCodeException e) {
            // FastAPI의 상태 코드를 그대로 돌려준다 (없는 LOT이면 404).
            throw new ResponseStatusException(e.getStatusCode(), "FastAPI 호출 실패");
        }
    }
}
