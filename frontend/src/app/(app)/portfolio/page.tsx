import type { Metadata } from "next";

import Portfolio from "@/components/pages/portfolio";

export const metadata: Metadata = { title: "Portfolio Simulator · PropIntel UAE" };

export default function PortfolioPage() {
  return <Portfolio />;
}
