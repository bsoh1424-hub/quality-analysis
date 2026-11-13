package com.mes.auth.predict;

import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** /predict 자동 입력: LOT 번호를 주면 그 LOT의 실측 집계 특징 21개를 돌려준다.
 *  토큰 검사는 SecurityConfig가 먼저 한다 (VIEWER 이상이면 통과). */
@RestController
@RequestMapping("/api/lots")
public class LotFeaturesController {

    private final LotFeaturesService service;

    public LotFeaturesController(LotFeaturesService service) {
        this.service = service;
    }

    @GetMapping("/{lotId}/features")
    public Map<String, Object> getLotFeatures(
            @PathVariable String lotId,
            @RequestHeader("Authorization") String authorization) {
        String token = authorization.startsWith("Bearer ")
                ? authorization.substring(7) : authorization;
        return service.getLotFeatures(lotId, token);
    }
}
