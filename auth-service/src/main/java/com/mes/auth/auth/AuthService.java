package com.mes.auth.auth;

import com.mes.auth.audit.AuditService;
import com.mes.auth.security.JwtUtil;
import com.mes.auth.user.AppUser;
import com.mes.auth.user.AppUserRepository;
import jakarta.servlet.http.HttpServletRequest;
import java.util.Optional;
import org.springframework.http.HttpStatus;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

/** 로그인·로그아웃. AuthenticationManager를 쓰지 않고 직접 확인한다 (읽기 쉽게). */
@Service
public class AuthService {

    private final AppUserRepository users;
    private final PasswordEncoder passwordEncoder;
    private final JwtUtil jwtUtil;
    private final AuditService auditService;

    public AuthService(AppUserRepository users, PasswordEncoder passwordEncoder,
                       JwtUtil jwtUtil, AuditService auditService) {
        this.users = users;
        this.passwordEncoder = passwordEncoder;
        this.jwtUtil = jwtUtil;
        this.auditService = auditService;
    }

    public record LoginResult(String token, String username, String role, long expiresInMs) {
    }

    public LoginResult login(String username, String rawPassword, HttpServletRequest request) {
        Optional<AppUser> found = users.findByUsername(username);
        String ip = request.getRemoteAddr();
        if (found.isEmpty() || !found.get().isEnabled()
                || !passwordEncoder.matches(rawPassword, found.get().getPasswordHash())) {
            auditService.record(username, "LOGIN_FAILED", username,
                    "POST", "/api/auth/login", 401, ip);
            throw new ResponseStatusException(HttpStatus.UNAUTHORIZED,
                    "아이디 또는 비밀번호가 올바르지 않습니다");
        }
        AppUser user = found.get();
        String token = jwtUtil.generateToken(user.getUsername(), user.getRole().name());
        auditService.record(user.getUsername(), "LOGIN_SUCCESS", user.getUsername(),
                "POST", "/api/auth/login", 200, ip);
        return new LoginResult(token, user.getUsername(), user.getRole().name(),
                jwtUtil.getExpirationMs());
    }

    public void logout(String username, HttpServletRequest request) {
        // 토큰 블랙리스트는 없다. 만료로 처리하고, 로그아웃 사실만 기록한다.
        auditService.record(username, "LOGOUT", username,
                "POST", "/api/auth/logout", 200, request.getRemoteAddr());
    }
}
