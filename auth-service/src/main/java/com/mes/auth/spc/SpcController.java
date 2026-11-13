package com.mes.auth.spc;

import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/** SPC 관리도. 조회만 하므로 토큰만 있으면 된다 (VIEWER 이상). */
@RestController
public class SpcController {

    private final SpcService service;

    public SpcController(SpcService service) {
        this.service = service;
    }

    @GetMapping("/api/spc")
    public Map<String, Object> getSpc(
            // 쿼리 파라미터 이름(test_item)을 명시한다. 이름이 없으면 자바 변수명
            // testItem으로 바인딩돼서 프론트가 보낸 test_item을 못 읽고
            // 기본값 d50_um만 돌려준다.
            @RequestParam(name = "test_item", defaultValue = "d50_um") String testItem,
            @RequestParam(defaultValue = "2000") int limit,
            @RequestHeader("Authorization") String authorization) {
        return service.getSpc(testItem, limit, stripBearer(authorization));
    }

    private String stripBearer(String authorization) {
        return authorization.startsWith("Bearer ")
                ? authorization.substring(7) : authorization;
    }
}
