package com.mes.auth.rag;

import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RestController;

/** 양극재 Q&A (RAG). 조회·질문은 토큰만 있으면 된다 (VIEWER 이상).
 *  검색·생성은 FastAPI(Python)에 위임한다 — TF-IDF·임베딩·Ollama는
 *  Spring에서 구동되지 않는다. Spring은 전달만 한다. */
@RestController
public class RagController {

    private final RagService service;

    public RagController(RagService service) {
        this.service = service;
    }

    @GetMapping("/api/rag/documents")
    public Map<String, Object> documents(
            @RequestHeader("Authorization") String authorization) {
        return service.documents(stripBearer(authorization));
    }

    @PostMapping("/api/rag/ask")
    public Map<String, Object> ask(
            @RequestHeader("Authorization") String authorization,
            @RequestBody Map<String, Object> body) {
        return service.ask(body, stripBearer(authorization));
    }

    private String stripBearer(String authorization) {
        return authorization.startsWith("Bearer ")
                ? authorization.substring(7) : authorization;
    }
}
