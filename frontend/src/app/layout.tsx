import type { Metadata, Viewport } from "next";
import { Archivo, Newsreader } from "next/font/google";
import "./globals.css";

// Archivo carries the record voice (UI, figures, headings) and its width axis condenses long
// DLD area names; Newsreader is reserved for prose such as AI interpretations (docs/design-plan.md).
const archivo = Archivo({ variable: "--font-archivo", subsets: ["latin"], axes: ["wdth"] });
const newsreader = Newsreader({ variable: "--font-newsreader", subsets: ["latin"], axes: ["opsz"] });

export const metadata: Metadata = {
  title: "PropIntel UAE · Dubai property, judged by registered deals",
  description:
    "Estimates of value, rent and yield built from Dubai Land Department records. Informational, not an official valuation.",
};

export const viewport: Viewport = {
  themeColor: "#FAF8F5",
  viewportFit: "cover",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${archivo.variable} ${newsreader.variable} h-full antialiased`}>
      <body className="min-h-full bg-bg text-ink">{children}</body>
    </html>
  );
}
