import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Chesstrainer — osobisty trener szachowy",
  description: "Analiza partii, diagnoza błędów i trening w drodze do 1800 Elo",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="pl" className="dark">
      <body className="min-h-screen font-sans antialiased">{children}</body>
    </html>
  );
}
