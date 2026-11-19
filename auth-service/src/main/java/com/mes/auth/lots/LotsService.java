package com.mes.auth.lots;

import com.mes.auth.predict.FastApiClient;
import java.util.Map;
import org.springframework.stereotype.Service;

/** LOT 목록·상세·원인추정·예측 조회: 계산은 FastAPI에 위임하고,
 *  Spring은 전달만 한다. */
@Service
public class LotsService {

    private final FastApiClient fastApiClient;

    public LotsService(FastApiClient fastApiClient) {
        this.fastApiClient = fastApiClient;
    }

    public Map<String, Object> listLots(String result, int limit, int offset,
                                        String token) {
        return fastApiClient.getLots(result, limit, offset, token);
    }

    public Map<String, Object> lotDetail(String lotId, String token) {
        return fastApiClient.getLotDetail(lotId, token);
    }

    public Map<String, Object> lotCause(String lotId, String token) {
        return fastApiClient.getLotCause(lotId, token);
    }

    public Map<String, Object> lotPredict(String lotId, String token) {
        return fastApiClient.getLotPredict(lotId, token);
    }
}
