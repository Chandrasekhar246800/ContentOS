import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ContentOS — Nightclub",
  description: "Multi-Tenant Creator Intelligence & Revenue Operating System (Phase 1 Foundation)",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>): React.ReactElement {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
