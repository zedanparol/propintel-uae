import type { Metadata } from "next";

import DataSources from "@/components/pages/data-sources";

export const metadata: Metadata = { title: "Data sources · PropIntel UAE" };

export default function DataSourcesPage() {
  return <DataSources />;
}
