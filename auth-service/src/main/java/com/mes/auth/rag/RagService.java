package com.mes.auth.rag;

import com.mes.auth.predict.FastApiClient;
import java.util.Map;
import org.springframework.stereotype.Service;

/** 양극재 Q&A (RAG): 검색·생성은 FastAPI에 위임하고, Spring은 전달만 한다.
 *  요청 본문({"question": "..."})은 그대로 FastAPI에 넘긴다. */
@Service
public class RagService {

    private final FastApiClient fastApiClient;

    public RagService(FastApiClient fastApiClient) {
        this.fastApiClient = fastApiClient;
    }

    public Map<String, Object> documents(String token) {
        return fastApiClient.getRagDocuments(token);
    }

    public Map<String, Object> ask(Map<String, Object> body, String token) {
        return fastApiClient.postRagAsk(body, token);
    }
}
