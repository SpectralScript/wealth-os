import { LoadingState } from "@/components/ui/feedback-state";

export default function WorkspaceLoading() {
  return <div role="status"><LoadingState>正在打开工作区…</LoadingState></div>;
}
