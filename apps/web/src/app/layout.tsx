import type { Metadata } from "next";

import { NotificationProvider } from "@/components/ui/notification";
import { AuthProvider } from "@/features/auth/session-context";

import "./globals.css";

export const metadata: Metadata = {
  title: "WealthQuant",
  description: "面向个人投资者的日常投资系统。",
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
          <AuthProvider>{children}</AuthProvider>
        </NotificationProvider>
      </body>
    </html>
  );
}
