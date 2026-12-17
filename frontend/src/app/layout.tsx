import type { Metadata } from "next";
import { Cormorant_Garamond, Jost } from "next/font/google";
import Link from "next/link";
import "./globals.css";

const cormorant = Cormorant_Garamond({
  variable: "--font-cormorant",
  subsets: ["latin"],
  weight: ["300", "400", "500", "600"],
  style: ["normal", "italic"],
  display: "swap",
});

const jost = Jost({
  variable: "--font-jost",
  subsets: ["latin"],
  weight: ["300", "400", "500"],
  display: "swap",
});

export const metadata: Metadata = {
  title: "Osa Scout",
  description: "Land intelligence for the Osa Peninsula and Golfito: flood, landslide, seismic and climate risk per parcel.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${cormorant.variable} ${jost.variable} h-full antialiased`}>
      <body className="h-full flex flex-col overflow-hidden">
        <header className="flex items-center justify-between gap-4 px-4 md:px-6 h-14 border-b hairline shrink-0">
          <Link href="/" className="flex items-baseline gap-3 shrink-0">
            <span className="font-display text-xl md:text-2xl tracking-wide text-beige whitespace-nowrap">Osa <em className="text-chartreuse not-italic font-light">Scout</em></span>
            <span className="eyebrow hidden sm:inline">Península de Osa · Golfito</span>
          </Link>
          <nav className="flex items-center gap-4 md:gap-6 text-[11px] md:text-xs tracking-[0.14em] md:tracking-[0.18em] uppercase text-mist overflow-x-auto whitespace-nowrap scroll-thin">
            <Link href="/" className="hover:text-chartreuse transition">Map</Link>
            <Link href="/listings" className="hover:text-chartreuse transition">Listings</Link>
            <Link href="/feed" className="hover:text-chartreuse transition">Feed</Link>
            <Link href="/parcels" className="hover:text-chartreuse transition">Collection</Link>
            <Link href="/compare" className="hover:text-chartreuse transition">Compare</Link>
            <Link href="/resources" className="hover:text-chartreuse transition">Resources</Link>
          </nav>
        </header>
        <main className="flex-1 min-h-0 flex flex-col">{children}</main>
      </body>
    </html>
  );
}
