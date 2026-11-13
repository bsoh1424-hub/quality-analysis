package com.mes.auth.spc;

import com.mes.auth.predict.FastApiClient;
import java.util.Map;
import org.springframework.stereotype.Service;

/** SPC 관리도: 계산은 FastAPI에 위임하고, Spring은 새 기능으로 제공한다. */
@Service
public class SpcService {

    private final FastApiClient fastApiClient;

    public SpcService(FastApiClient fastApiClient) {
        this.fastApiClient = fastApiClient;
    }

    public Map<String, Object> getSpc(String testItem, int limit, String token) {
        return fastApiClient.getSpc(testItem, limit, token);
    }
}
