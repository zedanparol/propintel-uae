"use client";

/* Landing hero map: the real Downtown Dubai skyline from Overture building footprints (ODbL) on the
   OpenFreeMap positron basemap, extruded to their recorded or estimated heights. A slow orbit
   around the Burj Khalifa that stops for good as soon as the visitor touches the map. */

import "maplibre-gl/dist/maplibre-gl.css";

import { BUILDING_LAYERS, addBuildingLayers, ensureWindowImages, setHighlighted, setSky } from "@/lib/building-style";
import { type BuildingProps, MAP_DATA } from "@/lib/map-data";
import { BASEMAP, type GeoJSONSource, Map as MapLibre, type MapGeoJSONFeature, type MapLayerMouseEvent } from "@/lib/maplibre";
import { useEffect, useRef } from "react";

const CENTER: [number, number] = [55.2744, 25.1972]; // Burj Khalifa
const SPIN = 360 / 240; // degrees per second: one turn in four minutes

export interface PickedBuilding {
  id: string;
  height: number;
  basis: string;
  records: boolean;
  lon: number;
  lat: number;
  props: BuildingProps;
}


export default function RealCityMap({ onPick, reduced, onStatus }: { onPick: (b: PickedBuilding | null) => void; reduced: boolean; onStatus: (s: string | null) => void }) {
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!box.current) return;
    const map = new MapLibre({
      container: box.current,
      style: BASEMAP,
      center: CENTER,
      zoom: 15.1,
      pitch: 62,
      bearing: -20,
      maxPitch: 75,
      attributionControl: { compact: true },
      cooperativeGestures: false,
    });
    // Keep the Burj Khalifa in the open right part of the hero, clear of the copy on the left.
    const pad = () => (window.innerWidth >= 768 ? { left: Math.round(window.innerWidth * 0.36), top: 0, right: Math.round(window.innerWidth * 0.2), bottom: 0 } : { left: 0, top: 0, right: 0, bottom: 0 });
    map.setPadding(pad());
    map.scrollZoom.disable(); // the page scrolls past the hero; zoom with buttons, pinch or double-click
    let spinning = !reduced;
    let frame = 0;
    let last = performance.now();
    let selected: string | number | undefined;
    const stop = () => {
      spinning = false;
    };
    ["mousedown", "touchstart", "dragstart", "wheel"].forEach((e) => map.on(e as "mousedown", stop));

    const tick = (now: number) => {
      const dt = Math.min(0.1, (now - last) / 1000);
      last = now;
      if (spinning && !map.isMoving()) map.setBearing(map.getBearing() + SPIN * dt);
      frame = requestAnimationFrame(tick);
    };

    map.on("load", async () => {
      // Realistic look; buildings with linked DLD records glow copper (design plan 12b).
      setSky(map);
      addBuildingLayers(map, "realistic");
      try {
        const index = await (await fetch(`${MAP_DATA}/index.json`, { cache: "no-cache" })).json();
        const d: number = index.cell_deg;
        const cx = Math.floor(CENTER[0] / d);
        const cy = Math.floor(CENTER[1] / d);
        const keys: string[] = [];
        for (let x = cx - 2; x <= cx + 2; x++) for (let y = cy - 2; y <= cy + 2; y++) if (index.cells[`${x}_${y}`]) keys.push(`${x}_${y}`);
        const parts = await Promise.all(keys.map((k) => fetch(`${MAP_DATA}/cells/${k}.json`, { cache: "no-cache" }).then((r) => (r.ok ? r.json() : null))));
        const features = parts.flatMap((p) => p?.features ?? []);
        ensureWindowImages(map, features);
        (map.getSource("buildings") as GeoJSONSource).setData({ type: "FeatureCollection", features });
        onStatus(features.length ? null : "Building data not exported yet");
      } catch {
        onStatus("Building data unavailable");
      }
      frame = requestAnimationFrame(tick);
    });

    map.on("click", BUILDING_LAYERS, (e: MapLayerMouseEvent) => {
      const f = e.features?.[0] as MapGeoJSONFeature | undefined;
      if (!f) return;
      if (selected !== undefined) map.setFeatureState({ source: "buildings", id: selected }, { selected: false });
      selected = f.id;
      map.setFeatureState({ source: "buildings", id: selected! }, { selected: true });
      setHighlighted(map, "realistic", [String(f.id)]);
      const props = f.properties as BuildingProps;
      onPick({
        id: String(props.pid || props.id),
        height: Number(props.h),
        basis: String(props.b),
        records: props.r === 1,
        lon: e.lngLat.lng,
        lat: e.lngLat.lat,
        props,
      });
    });
    map.on("mouseenter", BUILDING_LAYERS, () => (map.getCanvas().style.cursor = "pointer"));
    map.on("mouseleave", BUILDING_LAYERS, () => (map.getCanvas().style.cursor = ""));

    return () => {
      cancelAnimationFrame(frame);
      map.remove();
    };
  }, [onPick, onStatus, reduced]);

  return <div ref={box} className="h-full w-full" aria-label="3D map of Downtown Dubai buildings" role="region" />;
}
