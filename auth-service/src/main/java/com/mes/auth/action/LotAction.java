package com.mes.auth.action;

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
import java.time.LocalDate;
import java.time.LocalDateTime;

/** 불량 LOT에 대한 조치 1건. 추정 → 조치 → 검증 루프의 기록이다.
 *  범주·조치 종류는 5M1E 선택지로 고정하고(String 자유 입력이 아님),
 *  상세 설명만 String으로 적는다 (PHASE9_ACTION_DESIGN.md §2). */
@Entity
@Table(name = "lot_action")
public class LotAction {

    /** 조치 상태. 열림 → 진행 중 → 검증 완료 → 닫음. */
    public enum Status {
        OPEN,
        IN_PROGRESS,
        VERIFIED,
        CLOSED
    }

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(nullable = false, length = 20)
    private String lotId;

    /** LOT의 불량 유형 (품질 패널 기준). 서버가 FastAPI /cause에서 채운다. */
    @Column(nullable = false, length = 30)
    private String defectType;

    /** 조치 등록 당시 시스템이 1위로 추정한 원인 코드. 미추정 LOT이면 null. */
    @Column(length = 30)
    private String estimatedCause;

    /** 5M1E 범주 코드 (MATERIAL/MACHINE/METHOD/MAN/MEASUREMENT/ENVIRONMENT). */
    @Column(nullable = false, length = 20)
    private String category;

    /** 범주별 조치 종류 코드 (ActionCatalog 참조). */
    @Column(nullable = false, length = 40)
    private String actionType;

    /** 조치 상세 설명 (String 자유 입력). */
    @Column(nullable = false, length = 1000)
    private String detail;

    /** 설비/존 코드 (FURNACE/MILL/MIXER/COOLER/LAB/OTHER). 선택 사항. */
    @Column(length = 20)
    private String equipment;

    /** 담당자. 선택 사항. */
    @Column(length = 50)
    private String assignee;

    /** 기한. 선택 사항. */
    private LocalDate dueDate;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private Status status;

    /** 검증 결과 (VERIFIED로 갈 때 필수). 예: "센서 교체 후 다음 20 LOT 정상". */
    @Column(length = 1000)
    private String verificationResult;

    /** 작성자 아이디. */
    @Column(nullable = false, length = 50)
    private String createdBy;

    @Column(nullable = false, updatable = false)
    private LocalDateTime createdAt;

    @Column(nullable = false)
    private LocalDateTime updatedAt;

    /** 닫은 시각 (CLOSED 때 기록). */
    private LocalDateTime closedAt;

    protected LotAction() {
    }

    public LotAction(String lotId, String defectType, String estimatedCause,
                     String category, String actionType, String detail,
                     String equipment, String assignee, LocalDate dueDate,
                     String createdBy) {
        this.lotId = lotId;
        this.defectType = defectType;
        this.estimatedCause = estimatedCause;
        this.category = category;
        this.actionType = actionType;
        this.detail = detail;
        this.equipment = equipment;
        this.assignee = assignee;
        this.dueDate = dueDate;
        this.status = Status.OPEN;
        this.createdBy = createdBy;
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

    public String getLotId() {
        return lotId;
    }

    public String getDefectType() {
        return defectType;
    }

    public String getEstimatedCause() {
        return estimatedCause;
    }

    public String getCategory() {
        return category;
    }

    public String getActionType() {
        return actionType;
    }

    public String getDetail() {
        return detail;
    }

    public String getEquipment() {
        return equipment;
    }

    public String getAssignee() {
        return assignee;
    }

    public LocalDate getDueDate() {
        return dueDate;
    }

    public Status getStatus() {
        return status;
    }

    public String getVerificationResult() {
        return verificationResult;
    }

    public String getCreatedBy() {
        return createdBy;
    }

    public LocalDateTime getCreatedAt() {
        return createdAt;
    }

    public LocalDateTime getUpdatedAt() {
        return updatedAt;
    }

    public LocalDateTime getClosedAt() {
        return closedAt;
    }

    public void setStatus(Status status) {
        this.status = status;
        if (status == Status.CLOSED) {
            this.closedAt = LocalDateTime.now();
        }
    }

    public void setVerificationResult(String verificationResult) {
        this.verificationResult = verificationResult;
    }

    public void setAssignee(String assignee) {
        this.assignee = assignee;
    }

    public void setDueDate(LocalDate dueDate) {
        this.dueDate = dueDate;
    }
}
