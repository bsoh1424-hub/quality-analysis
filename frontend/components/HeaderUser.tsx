"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { getMe, getToken, logout, type Me } from "@/lib/api";

// 헤더 우측 사용자 표시: 아이디·역할 + 로그아웃 버튼.
// 토큰이 없으면(로그인 페이지) 아무것도 그리지 않는다.
// 레이아웃은 페이지 이동 때 다시 마운트되지 않으므로, 경로가 바뀔 때마다
// 토큰을 다시 확인한다 (로그인 직후 /로 이동해도 표시가 뜨게).
export default function HeaderUser() {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<Me | null>(null);

  useEffect(() => {
    if (!getToken()) {
      setMe(null);
      return;
    }
    getMe()
      .then(setMe)
      .catch(() => setMe(null));
  }, [pathname]);

  async function onLogout() {
    await logout();
    router.push("/login");
  }

  if (!me) return null;
  return (
    <span className="d-flex align-items-center gap-2">
      <span className="text-muted small">
        {me.username} ({me.role})
      </span>
      <button type="button" className="btn btn-sm btn-outline-secondary" onClick={onLogout}>
        로그아웃
      </button>
    </span>
  );
}
