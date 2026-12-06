import type { Metadata } from "next";

import AnalystChat from "@/components/analyst/analyst-chat";

export const metadata: Metadata = {
  title: "AI analyst · PropIntel UAE",
  description: "Ask about Dubai property. Every number in the answer cites a record, a calculation or your own assumption.",
};

export default function AnalystPage() {
  return (
    <main className="flex flex-1 flex-col">
      <AnalystChat />
    </main>
  );
}
