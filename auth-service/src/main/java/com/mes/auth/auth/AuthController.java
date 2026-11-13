package com.mes.auth.auth;

import com.mes.auth.user.AppUserRepository;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import java.security.Principal;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

@RestController
@RequestMapping("/api/auth")
public class AuthController {

    private final AuthService authService;
    private final AppUserRepository users;

    public AuthController(AuthService authService, AppUserRepository users) {
        this.authService = authService;
        this.users = users;
    }

    public record LoginRequest(@NotBlank String username, @NotBlank String password) {
    }

    public record LoginResponse(String token, String username, String role, long expiresInMs) {
    }

    public record MeResponse(String username, String role) {
    }

    @PostMapping("/login")
    public LoginResponse login(@Valid @RequestBody LoginRequest request,
                               HttpServletRequest httpRequest) {
        AuthService.LoginResult result = authService.login(
                request.username(), request.password(), httpRequest);
        return new LoginResponse(result.token(), result.username(),
                result.role(), result.expiresInMs());
    }

    @PostMapping("/logout")
    public void logout(Principal principal, HttpServletRequest httpRequest) {
        authService.logout(principal.getName(), httpRequest);
    }

    @GetMapping("/me")
    public MeResponse me(Principal principal) {
        return users.findByUsername(principal.getName())
                .map(u -> new MeResponse(u.getUsername(), u.getRole().name()))
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.UNAUTHORIZED));
    }
}
