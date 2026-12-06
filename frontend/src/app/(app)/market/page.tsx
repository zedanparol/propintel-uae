import type { Metadata } from "next";

import MarketIntelligence from "@/components/pages/market-intelligence";

export const metadata: Metadata = { title: "Market Intelligence · PropIntel UAE" };

export default function MarketPage() {
  return <MarketIntelligence />;
}
