import { redirect } from "next/navigation";

export const metadata = { title: "政策资金监测" };

export default function PolicyCapitalPage() {
  redirect("/market/overview#policy-capital");
}
