import { Suspense } from "react";

import { ReviewsWorkflow } from "./reviews-workflow";

export default function ReviewsPage() {
  return (
    <Suspense fallback={null}>
      <ReviewsWorkflow />
    </Suspense>
  );
}
