import "./globals.css";
import Link from "next/link";

export const metadata = {
  title: "CAD Automation ML — PoC",
  description: "잔넬 CAD 자동 견적 AI PoC 프로토타입",
};

export default function RootLayout({ children }) {
  return (
    <html lang="ko">
      <body>
        <nav className="nav">
          <span className="brand">CAD Automation ML PoC</span>
          <Link href="/upload">① CAD 업로드</Link>
          <Link href="/">도면 목록</Link>
          <Link href="/agent">AI Agent 질의</Link>
        </nav>
        {children}
      </body>
    </html>
  );
}
