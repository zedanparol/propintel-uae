import type { Metadata } from "next";

import InvestmentExplorer from "@/components/pages/investment-explorer";

export const metadata: Metadata = { title: "Investment Explorer · PropIntel UAE" };

export default function ExplorePage() {
  return <InvestmentExplorer />;
}
