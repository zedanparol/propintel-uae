import type { Metadata } from "next";

import Inflation from "@/components/pages/inflation";

export const metadata: Metadata = { title: "Inflation Analysis · PropIntel UAE" };

export default function InflationPage() {
  return <Inflation />;
}
