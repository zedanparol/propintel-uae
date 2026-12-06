import type { Metadata } from "next";

import MapLoader from "./map-loader";

export const metadata: Metadata = {
  title: "Property map · PropIntel UAE",
  description: "Every Dubai building in 3D, with height sources and, once imported, registered DLD sales and rents.",
};

export default function PropertyMapPage() {
  return <MapLoader />;
}
