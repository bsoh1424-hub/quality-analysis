package com.mes.auth.audit;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.util.Set;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

/**
 * 인증된 변경 요청(POST/PUT/PATCH/DELETE)을 감사 로그로 남긴다.
 * 로그인·로그아웃·사용자 관리는 AuthService·AdminController에서 의미 있는
 * action 이름으로 직접 기록하므로, 여기서 중복 기록하지 않는다.
 * 조회(GET)는 기록하지 않는다.
 */
@Component
public class AuditFilter extends OncePerRequestFilter {

    private static final Set<String> MUTATING = Set.of("POST", "PUT", "PATCH", "DELETE");

    /** 직접 기록하는 경로들 (필터에서 제외). */
    private static final Set<String> EXCLUDED = Set.of(
            "/api/auth/login",
            "/api/auth/logout",
            "/api/auth/users",
            "/api/audit-logs");

    private final AuditService auditService;

    public AuditFilter(AuditService auditService) {
        this.auditService = auditService;
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request,
                                    HttpServletResponse response,
                                    FilterChain chain)
            throws ServletException, IOException {
        chain.doFilter(request, response);
        if (!MUTATING.contains(request.getMethod())) {
            return;
        }
        String path = request.getRequestURI();
        if (!path.startsWith("/api/") || EXCLUDED.stream().anyMatch(path::startsWith)) {
            return;
        }
        Authentication auth = SecurityContextHolder.getContext().getAuthentication();
        if (auth == null || !auth.isAuthenticated()
                || "anonymousUser".equals(auth.getPrincipal())) {
            return;
        }
        auditService.record(auth.getName(), "API_CALL", path,
                request.getMethod(), path, response.getStatus(),
                request.getRemoteAddr());
    }
}
