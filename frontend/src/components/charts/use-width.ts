"use client";

import { useCallback, useRef, useState } from "react";

/** Width of an element, kept current with a ResizeObserver. Returns a callback ref and the width. */
export function useWidth(initial = 640): [(el: HTMLDivElement | null) => void, number] {
  const [width, setWidth] = useState(initial);
  const observer = useRef<ResizeObserver | null>(null);
  const ref = useCallback((el: HTMLDivElement | null) => {
    observer.current?.disconnect();
    if (!el) return;
    setWidth(el.clientWidth || initial);
    observer.current = new ResizeObserver(([entry]) => setWidth(Math.round(entry.contentRect.width) || initial));
    observer.current.observe(el);
  }, [initial]);
  return [ref, width];
}
