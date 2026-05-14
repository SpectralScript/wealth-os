import type { Metadata } from "next";

import { AuthProvider } from "@/features/auth/session-context";

import "./globals.css";

export const metadata: Metadata = {
  title: "WealthQuant",
  description: "Personal trading system foundation.",
  icons: {
    icon: "/favicon.svg",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
