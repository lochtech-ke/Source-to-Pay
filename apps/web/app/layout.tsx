import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Procura — Enterprise Agentic Procurement & Financial Operations",
  description: "Multi-tenant enterprise procurement and governed financial transaction platform",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
