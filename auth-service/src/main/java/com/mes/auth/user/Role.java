package com.mes.auth.user;

/** 사용자 역할. 권한은 큰 쪽이 작은 쪽을 포함한다 (ADMIN > OPERATOR > VIEWER). */
public enum Role {
    VIEWER,
    OPERATOR,
    ADMIN
}
