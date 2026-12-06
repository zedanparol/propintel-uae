import type { Metadata } from "next";

import Valuation from "@/components/pages/valuation";

export const metadata: Metadata = { title: "Property Valuation · PropIntel UAE" };

export default function ValuationPage() {
  return <Valuation />;
}
