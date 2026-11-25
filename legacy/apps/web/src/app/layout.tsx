import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {
  title: "TikTokUploader — Content operations for agencies",
  description: "Discover ideas, shape content, and coordinate publishing across every client workspace.",
};
export default function RootLayout({ children }: Readonly<{children: React.ReactNode}>) {
  return <html lang="en"><body>{children}</body></html>;
}
