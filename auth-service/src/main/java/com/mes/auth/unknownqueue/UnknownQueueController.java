package com.mes.auth.unknownqueue;

import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/** UNKNOWN 큐 + 유사 LOT 찾기. 조회만 하므로 토큰만 있으면 된다 (VIEWER 이상). */
@RestController
public class UnknownQueueController {

    private final UnknownQueueService service;

    public UnknownQueueController(UnknownQueueService service) {
        this.service = service;
    }

    @GetMapping("/api/unknown-queue")
    public UnknownQueueService.QueueResponse getQueue(
            @RequestParam(defaultValue = "50") int limit,
            @RequestParam(defaultValue = "0") int offset,
            @RequestHeader("Authorization") String authorization) {
        return service.getQueue(limit, offset, stripBearer(authorization));
    }

    @GetMapping("/api/lots/{lotId}/similar")
    public Map<String, Object> getSimilarLots(
            @PathVariable String lotId,
            @RequestParam(defaultValue = "5") int limit,
            @RequestHeader("Authorization") String authorization) {
        return service.getSimilarLots(lotId, limit, stripBearer(authorization));
    }

    private String stripBearer(String authorization) {
        return authorization.startsWith("Bearer ")
                ? authorization.substring(7) : authorization;
    }
}
