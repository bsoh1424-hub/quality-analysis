import type { Metadata } from "next";
import Link from "next/link";
// Bootstrap 5 CSS만 사용 (모달·드롭다운 같은 JS 컴포넌트는 아직 안 씀)
import "bootstrap/dist/css/bootstrap.min.css";
import "./globals.css";
import AuthGuard from "@/components/AuthGuard";
import HeaderUser from "@/components/HeaderUser";

export const metadata: Metadata = {
  title: "불량 원인 추정 및 품질 예측 분석 대시보드",
  description: "LOT 단위 공정·품질 추적 대시보드 (슬라이스 1)",
};

// 루트 레이아웃 (서버 컴포넌트): 모든 페이지에 공통 헤더 + 내비게이션
export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ko">
      <body>
        <header className="app-header mb-4">
          <div className="container d-flex justify-content-between align-items-center py-3">
            <h1 className="h4 mb-0">불량 원인 추정 및 품질 예측 분석 대시보드</h1>
            <nav className="nav align-items-center">
              <Link className="nav-link" href="/">품질 현황</Link>
              <Link className="nav-link" href="/lots">LOT 목록</Link>
              <Link className="nav-link" href="/predict">데이터 예측</Link>
              <Link className="nav-link" href="/model">모델 관리</Link>
              <Link className="nav-link" href="/unknown">UNKNOWN 큐</Link>
              <Link className="nav-link" href="/spc">SPC 관리도</Link>
              <Link className="nav-link" href="/actions">조치 목록</Link>
              <Link className="nav-link" href="/rag">양극재 Q&amp;A</Link>
              <HeaderUser />
            </nav>
          </div>
        </header>
        <div className="container pb-2">
          <main>
            <AuthGuard>{children}</AuthGuard>
          </main>
        </div>
        <footer className="container pb-4 pt-2 text-muted small">
          가상 MES 데이터 기반 분석 도구 · 불량 원인추정 포트폴리오
        </footer>
      </body>
    </html>
  );
}
