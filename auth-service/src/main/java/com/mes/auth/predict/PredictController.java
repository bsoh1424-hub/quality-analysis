package com.mes.auth.predict;

import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RestController;

/** 직접 예측 (사용자 입력 특징값 → 품질 예측).
 *  계산은 FastAPI에 위임한다. 직접 예측은 OPERATOR·ADMIN만
 *  (SecurityConfig에서 제한, FastAPI도 같은 제한). */
@RestController
public class PredictController {

    private final PredictService service;

    public PredictController(PredictService service) {
        this.service = service;
    }

    @PostMapping("/api/predict")
    public Map<String, Object> predict(
            @RequestHeader("Authorization") String authorization,
            @RequestBody Map<String, Object> body) {
        return service.predict(body, stripBearer(authorization));
    }

    @GetMapping("/api/predict/meta")
    public Map<String, Object> predictMeta(
            @RequestHeader("Authorization") String authorization) {
        return service.predictMeta(stripBearer(authorization));
    }

    private String stripBearer(String authorization) {
        return authorization.startsWith("Bearer ")
                ? authorization.substring(7) : authorization;
    }
}
