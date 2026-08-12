import { notFound } from "next/navigation";

import ReviewsPage from "../page";

const reviewWorkspaces = new Set(["overview", "journal", "trades", "performance"]);

export default async function ReviewWorkspacePage({
  params,
}: {
  params: Promise<{ workspace: string }>;
}) {
  const { workspace } = await params;
  if (!reviewWorkspaces.has(workspace)) {
    notFound();
  }

  return <ReviewsPage />;
}
