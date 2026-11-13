package com.mes.auth.predict;

import java.util.Map;
import org.springframework.stereotype.Service;

/** /predict 자동 입력용 특징값 조회. 계산은 FastAPI에 위임한다. */
@Service
public class LotFeaturesService {

    private final FastApiClient fastApiClient;

    public LotFeaturesService(FastApiClient fastApiClient) {
        this.fastApiClient = fastApiClient;
    }

    public Map<String, Object> getLotFeatures(String lotId, String token) {
        return fastApiClient.getLotFeatures(lotId, token);
    }
}
