"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { getToken } from "@/lib/api";

// 라우트 가드 (클라이언트 측). 토큰이 없으면 로그인 페이지로 보낸다.
// /login 페이지는 검사에서 제외한다. 마운트 전에는 아무것도 그리지 않는다
// (서버 렌더링과 토큰 유무가 어긋나 화면이 깜빡이는 것을 막기 위함).
export default function AuthGuard({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    if (pathname === "/login") {
      setChecked(true);
      return;
    }
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    setChecked(true);
  }, [pathname, router]);

  if (!checked) return null;
  return <>{children}</>;
}
