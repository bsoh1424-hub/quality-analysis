package com.mes.auth.stats;

import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RestController;

/** 대시보드 통계. 조회만 하므로 토큰만 있으면 된다 (VIEWER 이상).
 *  계산은 FastAPI에 위임한다. */
@RestController
public class StatsController {

    private final StatsService service;

    public StatsController(StatsService service) {
        this.service = service;
    }

    @GetMapping("/api/stats")
    public Map<String, Object> getStats(
            @RequestHeader("Authorization") String authorization) {
        return service.getStats(stripBearer(authorization));
    }

    private String stripBearer(String authorization) {
        return authorization.startsWith("Bearer ")
                ? authorization.substring(7) : authorization;
    }
}
