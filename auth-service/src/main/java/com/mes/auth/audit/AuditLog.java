package com.mes.auth.audit;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.PrePersist;
import jakarta.persistence.Table;
import java.time.LocalDateTime;

@Entity
@Table(name = "audit_log")
public class AuditLog {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    /** 행위를 한 사용자 (로그인 실패처럼 사용자가 확정되지 않으면 null). */
    @Column(length = 50)
    private String username;

    /** LOGIN_SUCCESS, LOGIN_FAILED, LOGOUT, USER_CREATED, ROLE_CHANGED, API_CALL. */
    @Column(nullable = false, length = 30)
    private String action;

    /** 대상 (예: 사용자명, 경로). */
    @Column(length = 200)
    private String resource;

    @Column(length = 10)
    private String method;

    @Column(length = 200)
    private String path;

    private Integer status;

    @Column(length = 45)
    private String ip;

    @Column(nullable = false, updatable = false)
    private LocalDateTime createdAt;

    protected AuditLog() {
    }

    public AuditLog(String username, String action, String resource,
                    String method, String path, Integer status, String ip) {
        this.username = username;
        this.action = action;
        this.resource = resource;
        this.method = method;
        this.path = path;
        this.status = status;
        this.ip = ip;
    }

    @PrePersist
    void onCreate() {
        this.createdAt = LocalDateTime.now();
    }

    public Long getId() {
        return id;
    }

    public String getUsername() {
        return username;
    }

    public String getAction() {
        return action;
    }

    public String getResource() {
        return resource;
    }

    public String getMethod() {
        return method;
    }

    public String getPath() {
        return path;
    }

    public Integer getStatus() {
        return status;
    }

    public String getIp() {
        return ip;
    }

    public LocalDateTime getCreatedAt() {
        return createdAt;
    }
}
