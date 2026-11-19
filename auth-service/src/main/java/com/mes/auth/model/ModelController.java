package com.mes.auth.model;

import com.mes.auth.audit.AuditService;
import com.mes.auth.predict.FastApiClient;
import jakarta.servlet.http.HttpServletRequest;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

/** v13 MLOps — 모델 모니터링·재학습·롤백.
 *  학습은 FastAPI가 하고, 이 컨트롤러는 제어·이력·감사를 맡는다.
 *  재학습 트리거·롤백은 ADMIN만. 조회는 토큰만 있으면 된다. */
@RestController
@RequestMapping("/api/model")
public class ModelController {

    private final FastApiClient fastApiClient;
    private final ModelVersionRepository repository;
    private final AuditService auditService;

    public ModelController(FastApiClient fastApiClient,
                           ModelVersionRepository repository,
                           AuditService auditService) {
        this.fastApiClient = fastApiClient;
        this.repository = repository;
        this.auditService = auditService;
    }

    private static String tokenOf(String authorization) {
        return authorization.startsWith("Bearer ")
                ? authorization.substring(7) : authorization;
    }

    private static String username() {
        return SecurityContextHolder.getContext().getAuthentication().getName();
    }

    /** 모니터링 결과를 FastAPI에서 가져온다 (드리프트·커버리지·경고율). */
    @GetMapping("/monitoring")
    public Map<String, Object> monitoring(
            @RequestHeader("Authorization") String authorization) {
        return fastApiClient.getModelMonitoring(tokenOf(authorization));
    }

    /** 모델 성능 요약 (OOF·테스트 R² + 경고 지표). 계산은 FastAPI에 위임한다. */
    @GetMapping("/metrics")
    public Map<String, Object> metrics(
            @RequestHeader("Authorization") String authorization) {
        return fastApiClient.getModelMetrics(tokenOf(authorization));
    }

    /** 경고 재현율·정밀도·거짓 경고율. 계산은 FastAPI에 위임한다. */
    @GetMapping("/warnings")
    public Map<String, Object> warnings(
            @RequestHeader("Authorization") String authorization) {
        return fastApiClient.getModelWarnings(tokenOf(authorization));
    }

    /** 모델 버전 이력 (Spring DB) + 현행·백업 목록 (FastAPI). */
    @GetMapping("/versions")
    public Map<String, Object> versions(
            @RequestHeader("Authorization") String authorization) {
        Map<String, Object> fastApi = fastApiClient.getModelVersions(
                tokenOf(authorization));
        List<ModelVersion> history = repository.findAllByOrderByCreatedAtDesc();
        Map<String, Object> out = new HashMap<>();
        out.put("current", fastApi.get("current"));
        out.put("backups", fastApi.get("backups"));
        out.put("history", history);
        return out;
    }

    /** 재학습 트리거 (ADMIN). FastAPI에 잡을 만들고 PENDING 행을 남긴다.
     *  FastAPI는 즉시 202 {job_id, status: RUNNING}을 돌려준다. */
    @PostMapping("/retrain")
    @Transactional
    public Map<String, Object> retrain(
            @RequestHeader("Authorization") String authorization,
            @RequestBody(required = false) Map<String, Object> body) {
        Map<String, Object> job = fastApiClient.postModelRetrain(
                tokenOf(authorization));
        String jobId = String.valueOf(job.get("job_id"));
        String note = body != null && body.get("note") != null
                ? String.valueOf(body.get("note")) : "";
        repository.save(new ModelVersion(null, jobId,
                ModelVersion.Status.PENDING, username(), note));
        return job;
    }

    /** 재학습 잡 상태 조회. FastAPI를 폴링하고, 잡이 끝났으면
     *  이력 행을 갱신하고 감사 로그(RETRAIN_APPROVED/REJECTED/FAILED)를 남긴다. */
    @GetMapping("/retrain/{jobId}")
    @Transactional
    public Map<String, Object> retrainStatus(
            @PathVariable String jobId,
            @RequestHeader("Authorization") String authorization,
            HttpServletRequest request) {
        Map<String, Object> job = fastApiClient.getModelRetrainStatus(
                jobId, tokenOf(authorization));
        String status = String.valueOf(job.get("status"));
        if (List.of("APPROVED", "REJECTED", "FAILED").contains(status)) {
            repository.findByJobId(jobId).ifPresent(row -> {
                if (row.getStatus() == ModelVersion.Status.PENDING
                        || row.getStatus() == ModelVersion.Status.RUNNING) {
                    row.setVersion(String.valueOf(job.get("new_version")));
                    row.setStatus(ModelVersion.Status.valueOf(status));
                    Map<?, ?> gate = (Map<?, ?>) job.get("gate");
                    if (gate != null) {
                        Object passed = gate.get("passed");
                        row.setGatePassed(passed instanceof Boolean b ? b : null);
                        Object oof = gate.get("oof_excl");
                        Object test = gate.get("test_excl");
                        if (oof instanceof Number n) {
                            row.setOofR2Excl(n.doubleValue());
                        }
                        if (test instanceof Number n) {
                            row.setTestR2Excl(n.doubleValue());
                        }
                    }
                    row.setNote(String.valueOf(job.get("message")));
                    repository.save(row);
                    auditService.record(username(), "RETRAIN_" + status,
                            String.valueOf(job.get("new_version")),
                            "GET", "/api/model/retrain/" + jobId, 200,
                            request.getRemoteAddr());
                }
            });
        }
        return job;
    }

    /** 이전 버전으로 롤백 (ADMIN). FastAPI에 복원을 맡기고,
     *  ROLLED_BACK 이력 행을 남긴다. */
    @PostMapping("/rollback")
    @Transactional
    public Map<String, Object> rollback(
            @RequestHeader("Authorization") String authorization,
            @RequestBody Map<String, Object> body) {
        String version = String.valueOf(body.get("version"));
        if (version == null || version.isBlank()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,
                    "version이 필요합니다");
        }
        Map<String, Object> result = fastApiClient.postModelRollback(
                version, tokenOf(authorization));
        repository.save(new ModelVersion(version, null,
                ModelVersion.Status.ROLLED_BACK, username(),
                "롤백: " + version + "로 복원"));
        return result;
    }
}
