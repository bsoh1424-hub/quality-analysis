package com.mes.auth.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.PrePersist;
import jakarta.persistence.PreUpdate;
import jakarta.persistence.Table;
import java.time.LocalDateTime;

/** 예측 모델 버전 이력 1건. 재학습 잡의 durable 기록이다.
 *  FastAPI의 잡 상태는 메모리 한정이라 재시작 시 사라지지만,
 *  이 테이블은 Spring DB(mes_auth)에 남아 이력을 보존한다. */
@Entity
@Table(name = "model_version")
public class ModelVersion {

    /** 재학습 잡 상태. PENDING → RUNNING → APPROVED/REJECTED/FAILED.
     *  ROLLED_BACK은 롤백으로 복원된 버전을 가리키는 이력 행이다. */
    public enum Status {
        PENDING,
        RUNNING,
        APPROVED,
        REJECTED,
        FAILED,
        ROLLED_BACK
    }

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    /** 모델 버전 (예: v13.0, v13.1). 재학습이 만든 새 버전.
     *  트리거 시점에는 아직 모르니 null로 두고, 잡이 끝나면 채운다. */
    @Column(length = 20)
    private String version;

    /** FastAPI 재학습 잡 id (UUID). */
    @Column(length = 50)
    private String jobId;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private Status status;

    /** 트리거한 관리자 아이디. */
    @Column(nullable = false, length = 50)
    private String triggeredBy;

    /** 게이트 통과 시 새 모델의 OOF 평균 R² (Fe/Cu 제외). */
    private Double oofR2Excl;

    /** 게이트 통과 시 새 모델의 테스트 평균 R² (Fe/Cu 제외). */
    private Double testR2Excl;

    /** 게이트 통과 여부 (null = 아직 판정 전). */
    private Boolean gatePassed;

    /** 비고 (거부 사유·실패 메시지 등). */
    @Column(length = 1000)
    private String note;

    @Column(nullable = false, updatable = false)
    private LocalDateTime createdAt;

    @Column(nullable = false)
    private LocalDateTime updatedAt;

    protected ModelVersion() {
    }

    public ModelVersion(String version, String jobId, Status status,
                        String triggeredBy, String note) {
        this.version = version;
        this.jobId = jobId;
        this.status = status;
        this.triggeredBy = triggeredBy;
        this.note = note;
    }

    @PrePersist
    void onCreate() {
        this.createdAt = LocalDateTime.now();
        this.updatedAt = this.createdAt;
    }

    @PreUpdate
    void onUpdate() {
        this.updatedAt = LocalDateTime.now();
    }

    public Long getId() {
        return id;
    }

    public String getVersion() {
        return version;
    }

    public String getJobId() {
        return jobId;
    }

    public Status getStatus() {
        return status;
    }

    public String getTriggeredBy() {
        return triggeredBy;
    }

    public Double getOofR2Excl() {
        return oofR2Excl;
    }

    public Double getTestR2Excl() {
        return testR2Excl;
    }

    public Boolean getGatePassed() {
        return gatePassed;
    }

    public String getNote() {
        return note;
    }

    public LocalDateTime getCreatedAt() {
        return createdAt;
    }

    public LocalDateTime getUpdatedAt() {
        return updatedAt;
    }

    public void setVersion(String version) {
        this.version = version;
    }

    public void setStatus(Status status) {
        this.status = status;
    }

    public void setOofR2Excl(Double oofR2Excl) {
        this.oofR2Excl = oofR2Excl;
    }

    public void setTestR2Excl(Double testR2Excl) {
        this.testR2Excl = testR2Excl;
    }

    public void setGatePassed(Boolean gatePassed) {
        this.gatePassed = gatePassed;
    }

    public void setNote(String note) {
        this.note = note;
    }
}
