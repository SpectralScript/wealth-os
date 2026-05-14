import type { Metadata } from "next";

import { AuthProvider } from "@/features/auth/session-context";

import "./globals.css";

export const metadata: Metadata = {
  title: "WealthQuant",
  description: "个人交易系统基础框架。",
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
    <html lang="zh-CN">
      <body>
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
