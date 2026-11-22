import type { Metadata, Viewport } from "next";
import { cookies } from "next/headers";
import { UPDOWN_COOKIE, parseUpDown } from "@/lib/updown";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Fudan EMF Global Investment Challenge", template: "%s · Fudan EMF Challenge" },
  description: "A virtual global stock trading competition for the Fudan University EMF program.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f3f4f6" },
    { media: "(prefers-color-scheme: dark)", color: "#0b0f17" },
  ],
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  // Read on the server, so gains and losses are drawn in the right colour from the first paint.
  const updown = parseUpDown((await cookies()).get(UPDOWN_COOKIE)?.value);
  return (
    <html lang="en" data-updown={updown}>
      <body className="min-h-dvh">{children}</body>
    </html>
  );
}
