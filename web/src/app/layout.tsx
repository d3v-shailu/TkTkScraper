import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "ReelFlow",
  description: "Open-source short-video publishing automation",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen font-sans antialiased">
        <div aria-hidden className="aurora">
          <div className="aurora-grid" />
          <div className="aurora-blob" />
        </div>
        {children}
      </body>
    </html>
  );
}
