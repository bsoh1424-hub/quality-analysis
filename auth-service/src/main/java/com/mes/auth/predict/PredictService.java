package com.mes.auth.predict;

import java.util.Map;
import org.springframework.stereotype.Service;

/** 직접 예측: 계산은 FastAPI에 위임하고, Spring은 전달만 한다.
 *  요청 본문({"features": {...}})은 그대로 FastAPI에 넘긴다. */
@Service
public class PredictService {

    private final FastApiClient fastApiClient;

    public PredictService(FastApiClient fastApiClient) {
        this.fastApiClient = fastApiClient;
    }

    public Map<String, Object> predict(Map<String, Object> body, String token) {
        return fastApiClient.postPredict(body, token);
    }

    public Map<String, Object> predictMeta(String token) {
        return fastApiClient.getPredictMeta(token);
    }
}
