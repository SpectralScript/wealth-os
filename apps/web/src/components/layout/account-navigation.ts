import { createContext } from "react";

// 仅在已核验的账户页面挂载期间共享，退出工作区后清除。
export const AccountNavigation = createContext<((scope: string) => void) | null>(null);
