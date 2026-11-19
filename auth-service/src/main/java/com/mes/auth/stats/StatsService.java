package com.mes.auth.stats;

import com.mes.auth.predict.FastApiClient;
import java.util.Map;
import org.springframework.stereotype.Service;

/** 대시보드 통계: 계산은 FastAPI에 위임하고, Spring은 전달만 한다. */
@Service
public class StatsService {

    private final FastApiClient fastApiClient;

    public StatsService(FastApiClient fastApiClient) {
        this.fastApiClient = fastApiClient;
    }

    public Map<String, Object> getStats(String token) {
        return fastApiClient.getStats(token);
    }
}
