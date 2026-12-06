import type { ReactNode } from "react";

import Sidebar from "@/components/shell/sidebar";

/* App shell for the market, analysis and data pages (design plan 6). */
export default function AppLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col lg:flex-row">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">{children}</div>
    </div>
  );
}
