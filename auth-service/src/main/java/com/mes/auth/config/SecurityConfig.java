package com.mes.auth.config;

import com.mes.auth.audit.AuditFilter;
import com.mes.auth.security.JwtAuthFilter;
import java.util.List;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configurers.AbstractHttpConfigurer;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.authentication.UsernamePasswordAuthenticationFilter;
import org.springframework.web.cors.CorsConfiguration;
import org.springframework.web.cors.CorsConfigurationSource;
import org.springframework.web.cors.UrlBasedCorsConfigurationSource;

@Configuration
public class SecurityConfig {

    @Bean
    PasswordEncoder passwordEncoder() {
        return new BCryptPasswordEncoder();
    }

    @Bean
    CorsConfigurationSource corsConfigurationSource() {
        CorsConfiguration config = new CorsConfiguration();
        // Next.js 개발 서버 (FastAPI와 같은 허용 목록).
        config.setAllowedOrigins(List.of(
                "http://localhost:3000", "http://127.0.0.1:3000",
                "http://localhost:5173", "http://127.0.0.1:5173"));
        config.setAllowedMethods(List.of("GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"));
        config.setAllowedHeaders(List.of("*"));
        UrlBasedCorsConfigurationSource source = new UrlBasedCorsConfigurationSource();
        source.registerCorsConfiguration("/**", config);
        return source;
    }

    @Bean
    SecurityFilterChain filterChain(HttpSecurity http,
                                    JwtAuthFilter jwtAuthFilter,
                                    AuditFilter auditFilter) throws Exception {
        http
                .csrf(AbstractHttpConfigurer::disable)
                .cors(cors -> cors.configurationSource(corsConfigurationSource()))
                .sessionManagement(s -> s.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
                // 미인증 요청은 401을 돌려준다 (기본값은 빈 403).
                .exceptionHandling(e -> e.authenticationEntryPoint(
                        new org.springframework.security.web.authentication.HttpStatusEntryPoint(
                                HttpStatus.UNAUTHORIZED)))
                .authorizeHttpRequests(auth -> auth
                        .requestMatchers(HttpMethod.POST, "/api/auth/login").permitAll()
                        // /error는 꼭 열어둬야 한다. 컨트롤러가 401 같은 에러를 던지면
                        // DispatcherServlet이 /error로 디스패치하는데, 여기가 막히면
                        // 401이 빈 403으로 바뀌어 버린다.
                        .requestMatchers("/error").permitAll()
                        .requestMatchers("/api/auth/users/**").hasRole("ADMIN")
                        .requestMatchers("/api/audit-logs/**").hasRole("ADMIN")
                        // 피드백 작성은 OPERATOR·ADMIN만. 조회는 토큰만 있으면 된다.
                        .requestMatchers(HttpMethod.POST, "/api/lots/*/feedback")
                        .hasAnyRole("OPERATOR", "ADMIN")
                        // 조치 등록·상태 변경도 OPERATOR·ADMIN만.
                        .requestMatchers(HttpMethod.POST, "/api/lots/*/actions")
                        .hasAnyRole("OPERATOR", "ADMIN")
                        .requestMatchers(HttpMethod.PATCH, "/api/actions/**")
                        .hasAnyRole("OPERATOR", "ADMIN")
                        // 모델 재학습 트리거·롤백은 ADMIN만 (v13 MLOps).
                        .requestMatchers(HttpMethod.POST, "/api/model/retrain")
                        .hasRole("ADMIN")
                        .requestMatchers(HttpMethod.POST, "/api/model/rollback")
                        .hasRole("ADMIN")
                        // 직접 예측은 OPERATOR·ADMIN만 (FastAPI도 같은 제한).
                        .requestMatchers(HttpMethod.POST, "/api/predict")
                        .hasAnyRole("OPERATOR", "ADMIN")
                        .requestMatchers("/api/**").authenticated()
                        .anyRequest().denyAll())
                .addFilterBefore(jwtAuthFilter, UsernamePasswordAuthenticationFilter.class)
                .addFilterAfter(auditFilter, JwtAuthFilter.class);
        return http.build();
    }
}
