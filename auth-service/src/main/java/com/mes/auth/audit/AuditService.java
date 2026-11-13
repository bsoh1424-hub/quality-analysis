package com.mes.auth.audit;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** 감사 기록을 남기는 단일 진입점. 컨트롤러·필터는 직접 저장하지 않고 여기를 쓴다. */
@Service
public class AuditService {

    private final AuditLogRepository repository;

    public AuditService(AuditLogRepository repository) {
        this.repository = repository;
    }

    @Transactional
    public void record(String username, String action, String resource,
                       String method, String path, Integer status, String ip) {
        repository.save(new AuditLog(username, action, resource,
                method, path, status, ip));
    }
}
