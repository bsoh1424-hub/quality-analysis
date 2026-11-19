package com.mes.auth.lots;

import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/** LOT 목록·상세·원인추정·예측 조회. 조회만 하므로 토큰만 있으면 된다
 *  (VIEWER 이상). 계산은 FastAPI에 위임한다. */
@RestController
public class LotsController {

    private final LotsService service;

    public LotsController(LotsService service) {
        this.service = service;
    }

    @GetMapping("/api/lots")
    public Map<String, Object> listLots(
            @RequestParam(name = "result", required = false) String result,
            @RequestParam(name = "limit", defaultValue = "50") int limit,
            @RequestParam(name = "offset", defaultValue = "0") int offset,
            @RequestHeader("Authorization") String authorization) {
        return service.listLots(result, limit, offset, stripBearer(authorization));
    }

    @GetMapping("/api/lots/{lotId}")
    public Map<String, Object> lotDetail(
            @PathVariable String lotId,
            @RequestHeader("Authorization") String authorization) {
        return service.lotDetail(lotId, stripBearer(authorization));
    }

    @GetMapping("/api/lots/{lotId}/cause")
    public Map<String, Object> lotCause(
            @PathVariable String lotId,
            @RequestHeader("Authorization") String authorization) {
        return service.lotCause(lotId, stripBearer(authorization));
    }

    @GetMapping("/api/lots/{lotId}/predict")
    public Map<String, Object> lotPredict(
            @PathVariable String lotId,
            @RequestHeader("Authorization") String authorization) {
        return service.lotPredict(lotId, stripBearer(authorization));
    }

    private String stripBearer(String authorization) {
        return authorization.startsWith("Bearer ")
                ? authorization.substring(7) : authorization;
    }
}
