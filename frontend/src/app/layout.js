// frontend/src/app/layout.js
import "./globals.css";
import Sidebar from "../components/ui/Sidebar";

export const metadata = { title: "PentestAI", description: "AI-powered pentest platform" };

export default function RootLayout({ children }) {
  return (
    <html lang="th">
      <body style={{ display: "flex", minHeight: "100vh" }}>
        <Sidebar />
        <main style={{ flex: 1, overflowY: "auto", padding: "1.5rem" }}>
          {children}
        </main>
      </body>
    </html>
  );
}
