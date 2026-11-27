import type { Metadata } from "next";

import { NotificationProvider } from "@/components/ui/notification";
import { AuthProvider } from "@/features/auth/session-context";
import { DataPlatformQueryProvider } from "@/features/data-platform/data-platform-query-provider";

import "./globals.css";

export const metadata: Metadata = {
  title: { default: "WealthOS", template: "%s | WealthOS" },
  description: "面向个人投资研究、组合管理与决策复盘。",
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
      <body className="font-sans">
        <NotificationProvider>
          <DataPlatformQueryProvider>
            <AuthProvider>{children}</AuthProvider>
          </DataPlatformQueryProvider>
        </NotificationProvider>
      </body>
    </html>
  );
}
