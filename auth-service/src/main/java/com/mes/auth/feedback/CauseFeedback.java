package com.mes.auth.feedback;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.PrePersist;
import jakarta.persistence.Table;
import java.time.LocalDateTime;

/** 원인추정에 대한 현장 피드백 1건. 추정이 맞았는지, 실제 원인이 무엇인지 기록한다. */
@Entity
@Table(name = "cause_feedback")
public class CauseFeedback {

    public enum Verdict {
        /** 추정이 맞다. */
        AGREE,
        /** 추정이 틀리다. actualCause에 실제 원인을 적는다. */
        DISAGREE,
        /** 맞는지 틀린지 모르겠다. */
        UNSURE
    }

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(nullable = false, length = 20)
    private String lotId;

    /** LOT의 불량 유형 (품질 패널 기준). */
    @Column(nullable = false, length = 30)
    private String defectType;

    /** 피드백 당시 시스템이 1위로 추정한 원인 코드. 미추정 LOT이면 null. */
    @Column(length = 30)
    private String estimatedCause;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private Verdict verdict;

    /** 현장에서 확인한 실제 원인 코드. AGREE면 1위 코드와 같다. */
    @Column(length = 30)
    private String actualCause;

    @Column(length = 1000)
    private String comment;

    /** 작성자 아이디. */
    @Column(nullable = false, length = 50)
    private String author;

    @Column(nullable = false, updatable = false)
    private LocalDateTime createdAt;

    protected CauseFeedback() {
    }

    public CauseFeedback(String lotId, String defectType, String estimatedCause,
                         Verdict verdict, String actualCause, String comment,
                         String author) {
        this.lotId = lotId;
        this.defectType = defectType;
        this.estimatedCause = estimatedCause;
        this.verdict = verdict;
        this.actualCause = actualCause;
        this.comment = comment;
        this.author = author;
    }

    @PrePersist
    void onCreate() {
        this.createdAt = LocalDateTime.now();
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

    public Verdict getVerdict() {
        return verdict;
    }

    public String getActualCause() {
        return actualCause;
    }

    public String getComment() {
        return comment;
    }

    public String getAuthor() {
        return author;
    }

    public LocalDateTime getCreatedAt() {
        return createdAt;
    }
}
