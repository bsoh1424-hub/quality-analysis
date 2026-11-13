import LoginForm from "@/components/LoginForm";

// 로그인 페이지 (서버 컴포넌트 — 폼은 components/LoginForm.tsx).
// Next 16 instant 네비게이션 검증에서 클라이언트 페이지를 통째로 쓰면
// 세그먼트가 누락돼 빈 화면이 되길래, LOT 상세 페이지와 같은 방식으로
// 서버 페이지 + 클라이언트 폼으로 나눴다.
export const instant = false;

export default function LoginPage() {
  return <LoginForm />;
}
