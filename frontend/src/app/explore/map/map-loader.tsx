"use client";

/* MapLibre touches window on import, so the map loads on the client only. */

import dynamic from "next/dynamic";

const PropertyMap = dynamic(() => import("@/components/map/property-map"), {
  ssr: false,
  loading: () => <div className="fixed inset-0 bg-muted" aria-busy="true" aria-label="Loading the property map" />,
});

export default function MapLoader() {
  return <PropertyMap />;
}
