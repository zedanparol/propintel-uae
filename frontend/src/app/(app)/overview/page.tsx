import type { Metadata } from "next";

import Overview from "@/components/pages/overview";

export const metadata: Metadata = { title: "Overview · PropIntel UAE" };

export default function OverviewPage() {
  return <Overview />;
}
