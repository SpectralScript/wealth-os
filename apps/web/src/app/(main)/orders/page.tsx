"use client";

import { MainShell } from "@/components/layout/main-shell";
import { useSession } from "@/features/auth/session-context";
import { OrderCenter } from "@/features/orders/order-center";

export default function OrdersPage() {
  const { accessToken } = useSession();

  return (
    <MainShell>
      <OrderCenter accessToken={accessToken} />
    </MainShell>
  );
}
