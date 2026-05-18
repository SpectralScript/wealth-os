"use client";

import { createContext, useCallback, useContext, useMemo } from "react";
import { toast } from "sonner";

import { Toaster } from "@/components/ui/sonner";

type NotificationVariant = "success" | "error" | "info";

type NotifyInput = {
  message: string;
  variant?: NotificationVariant;
};

type NotificationContextValue = {
  notify: (input: NotifyInput) => void;
};

const NOTIFICATION_DURATION = 5000;

const NotificationContext = createContext<NotificationContextValue | null>(null);

type NotificationProviderProps = {
  children: React.ReactNode;
};

export function NotificationProvider({ children }: NotificationProviderProps) {
  const notify = useCallback((input: NotifyInput) => {
    const message = input.message.trim();
    if (!message) {
      return;
    }

    const options = { duration: NOTIFICATION_DURATION };
    if (input.variant === "success") {
      toast.success(message, options);
      return;
    }
    if (input.variant === "error") {
      toast.error(message, options);
      return;
    }
    toast.info(message, options);
  }, []);

  const value = useMemo<NotificationContextValue>(() => ({ notify }), [notify]);

  return (
    <NotificationContext.Provider value={value}>
      {children}
      <Toaster closeButton position="top-right" richColors />
    </NotificationContext.Provider>
  );
}

export function useNotifications() {
  const value = useContext(NotificationContext);
  if (!value) {
    throw new Error("useNotifications must be used within NotificationProvider.");
  }
  return value;
}
