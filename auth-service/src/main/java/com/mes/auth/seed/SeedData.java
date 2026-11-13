package com.mes.auth.seed;

import com.mes.auth.user.AppUser;
import com.mes.auth.user.AppUserRepository;
import com.mes.auth.user.Role;
import org.springframework.boot.CommandLineRunner;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Component;

/**
 * 개발용 시드 사용자. app_user가 비어 있을 때만 만든다.
 * 비밀번호는 개발용이다. 실배포 시 반드시 바꾸고, 이 계정들을 그대로 두지 말 것.
 */
@Component
public class SeedData implements CommandLineRunner {

    private final AppUserRepository users;
    private final PasswordEncoder passwordEncoder;

    public SeedData(AppUserRepository users, PasswordEncoder passwordEncoder) {
        this.users = users;
        this.passwordEncoder = passwordEncoder;
    }

    @Override
    public void run(String... args) {
        if (users.count() > 0) {
            return;
        }
        users.save(new AppUser("admin", passwordEncoder.encode("admin1234"), Role.ADMIN));
        users.save(new AppUser("operator", passwordEncoder.encode("op1234"), Role.OPERATOR));
        users.save(new AppUser("viewer", passwordEncoder.encode("view1234"), Role.VIEWER));
    }
}
