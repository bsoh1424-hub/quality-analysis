package com.mes.auth.auth;

import com.mes.auth.audit.AuditLog;
import com.mes.auth.audit.AuditLogRepository;
import com.mes.auth.audit.AuditService;
import com.mes.auth.user.AppUser;
import com.mes.auth.user.AppUserRepository;
import com.mes.auth.user.Role;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import java.security.Principal;
import java.time.LocalDateTime;
import java.util.List;
import org.springframework.data.domain.PageRequest;
import org.springframework.http.HttpStatus;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

/** 관리자 전용: 사용자 관리 + 감사 로그 조회. (SecurityConfig에서 ADMIN으로 제한한다.) */
@RestController
@RequestMapping("/api")
public class AdminController {

    private final AppUserRepository users;
    private final AuditLogRepository auditLogs;
    private final AuditService auditService;
    private final PasswordEncoder passwordEncoder;

    public AdminController(AppUserRepository users, AuditLogRepository auditLogs,
                           AuditService auditService, PasswordEncoder passwordEncoder) {
        this.users = users;
        this.auditLogs = auditLogs;
        this.auditService = auditService;
        this.passwordEncoder = passwordEncoder;
    }

    public record CreateUserRequest(@NotBlank String username,
                                    @NotBlank String password,
                                    @NotNull Role role) {
    }

    public record RoleChangeRequest(@NotNull Role role) {
    }

    public record UserResponse(Long id, String username, String role,
                               boolean enabled, LocalDateTime createdAt) {
        static UserResponse from(AppUser u) {
            return new UserResponse(u.getId(), u.getUsername(), u.getRole().name(),
                    u.isEnabled(), u.getCreatedAt());
        }
    }

    public record AuditLogResponse(Long id, String username, String action, String resource,
                                   String method, String path, Integer status, String ip,
                                   LocalDateTime createdAt) {
        static AuditLogResponse from(AuditLog a) {
            return new AuditLogResponse(a.getId(), a.getUsername(), a.getAction(),
                    a.getResource(), a.getMethod(), a.getPath(), a.getStatus(),
                    a.getIp(), a.getCreatedAt());
        }
    }

    @GetMapping("/auth/users")
    public List<UserResponse> listUsers() {
        return users.findAll().stream().map(UserResponse::from).toList();
    }

    @PostMapping("/auth/users")
    public UserResponse createUser(@Valid @RequestBody CreateUserRequest request,
                                   Principal principal, HttpServletRequest httpRequest) {
        if (users.existsByUsername(request.username())) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "이미 있는 아이디입니다");
        }
        AppUser user = new AppUser(request.username(),
                passwordEncoder.encode(request.password()), request.role());
        AppUser saved = users.save(user);
        auditService.record(principal.getName(), "USER_CREATED", request.username(),
                "POST", "/api/auth/users", 200, httpRequest.getRemoteAddr());
        return UserResponse.from(saved);
    }

    @PatchMapping("/auth/users/{id}/role")
    public UserResponse changeRole(@PathVariable Long id,
                                   @Valid @RequestBody RoleChangeRequest request,
                                   Principal principal, HttpServletRequest httpRequest) {
        AppUser user = users.findById(id)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND));
        Role before = user.getRole();
        user.setRole(request.role());
        AppUser saved = users.save(user);
        auditService.record(principal.getName(), "ROLE_CHANGED",
                user.getUsername() + ": " + before + " -> " + request.role(),
                "PATCH", "/api/auth/users/" + id + "/role", 200,
                httpRequest.getRemoteAddr());
        return UserResponse.from(saved);
    }

    @GetMapping("/audit-logs")
    public List<AuditLogResponse> listAuditLogs(
            @RequestParam(defaultValue = "0") int page,
            @RequestParam(defaultValue = "50") int size) {
        return auditLogs.findAllByOrderByCreatedAtDesc(PageRequest.of(page, size))
                .stream().map(AuditLogResponse::from).toList();
    }
}
