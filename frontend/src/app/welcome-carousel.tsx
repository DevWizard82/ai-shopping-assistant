import type { ImageSource } from "expo-image";
import { useRouter } from "expo-router";
import { StatusBar } from "expo-status-bar";
import React, { useEffect, useState } from "react";

import {
  listingsApi,
  priceHistoryApi,
  productsApi,
  retailersApi,
  type ListingRead,
  type ProductRead,
} from "@/api";
import WelcomeCarouselScreen, {
  type WelcomeCarouselData,
} from "@/components/patterns/welcome-carousel";
import { useApp } from "@/context/AppContext";
import { useColorScheme } from "@/hooks/use-color-scheme";
import { formatMoney, toNumber } from "@/lib/format";

const PROD_HEADPHONES_IMG = require("../../assets/images/editorial/prod-headphones.jpg");
const PROD_MOUSE_IMG = require("../../assets/images/editorial/prod-mouse.jpg");
const PROD_MONITOR_IMG = require("../../assets/images/editorial/prod-monitor.jpg");

function pickProductImage(product: ProductRead): ImageSource {
  const hay =
    `${product.name} ${product.category ?? ""} ${product.brand ?? ""}`.toLowerCase();
  if (
    hay.includes("headphone") ||
    hay.includes("audio") ||
    hay.includes("xm5") ||
    hay.includes("sony")
  ) {
    return PROD_HEADPHONES_IMG;
  }
  if (
    hay.includes("monitor") ||
    hay.includes("display") ||
    hay.includes("ultrafine") ||
    hay.includes("lg")
  ) {
    return PROD_MONITOR_IMG;
  }
  return PROD_MOUSE_IMG;
}

function formatCompactPrice(value: string | number, currency: string): string {
  const num = toNumber(value);
  if (num === null) return formatMoney(value, currency);
  const rounded = Math.round(num).toLocaleString("en-US");
  return `${rounded} ${currency.toUpperCase()}`;
}

export default function WelcomeCarouselRoute() {
  const router = useRouter();
  const colorScheme = useColorScheme();
  const { apiBaseUrl, isAuthenticated, completeOnboarding } = useApp();
  const [liveData, setLiveData] = useState<WelcomeCarouselData | undefined>(
    undefined,
  );

  useEffect(() => {
    let active = true;

    async function hydrateFromCatalogue() {
      try {
        const [products, retailers, listings] = await Promise.all([
          productsApi.list(0, 20),
          retailersApi.list(0, 20, false),
          listingsApi.list(0, 40),
        ]);
        if (!active || products.length === 0 || listings.length === 0) return;

        const retailerMap = new Map(retailers.map((r) => [r.id, r]));
        const byProduct = new Map<string, ListingRead[]>();
        for (const l of listings) {
          if (!l.product_id) continue;
          const arr = byProduct.get(l.product_id) ?? [];
          arr.push(l);
          byProduct.set(l.product_id, arr);
        }

        // Pick the product with the most competing offers
        const ranked = products
          .map((product) => {
            const offers = (byProduct.get(product.id) ?? [])
              .slice()
              .sort(
                (a, b) => (toNumber(a.price) ?? 0) - (toNumber(b.price) ?? 0),
              );
            return { product, offers };
          })
          .filter((entry) => entry.offers.length > 0)
          .sort((a, b) => b.offers.length - a.offers.length);

        const top = ranked[0];
        if (!top) return;

        const lowest = top.offers[0];
        const highest = top.offers[top.offers.length - 1];
        const lowNum = toNumber(lowest.price);
        const highNum = toNumber(highest.price);
        const pct =
          lowNum !== null && highNum !== null && highNum > lowNum
            ? Math.round(((highNum - lowNum) / highNum) * 100)
            : 11;

        const nextData: WelcomeCarouselData = {
          featuredProduct: {
            name: top.product.name,
            subtitle: `${top.offers.length} ${top.offers.length === 1 ? "retailer" : "retailers"} compared`,
            image: pickProductImage(top.product),
            savingsBadge: pct > 0 ? `Save ${pct}% today` : "Live MAD tracking",
            retailerCountLabel: `${Math.max(retailers.length, top.offers.length)} verified stores`,
            cityLabel: `Morocco · ${lowest.currency.toUpperCase()}`,
            offers: top.offers.slice(0, 3).map((offer, idx) => ({
              retailer:
                retailerMap.get(offer.retailer_id)?.name ??
                offer.seller_name ??
                "Local Retailer",
              price: formatCompactPrice(offer.price, offer.currency),
              best: idx === 0,
            })),
          },
          briefSummary: {
            matchScore: "94%",
            budgetLabel: `from ${formatCompactPrice(lowest.price, lowest.currency)}`,
            checksPassed: 3,
            checksTotal: 4,
            deliveryCity: "Casablanca delivery",
          },
        };

        // Enrich slide 3 with live price history if recorded for the best offer
        const history = await priceHistoryApi
          .byListing(lowest.id)
          .catch(() => []);
        if (!active) return;

        if (history.length >= 2) {
          const vals = history
            .map((h) => toNumber(h.price))
            .filter((n): n is number => n !== null);
          const minVal = Math.min(...vals);
          const maxVal = Math.max(...vals);
          const dropPct =
            maxVal > minVal
              ? Math.round(((maxVal - minVal) / maxVal) * 100)
              : pct;
          const labels = ["M", "T", "W", "T", "F", "S", "S"];
          const padded =
            vals.length >= 7
              ? vals.slice(-7)
              : [
                  ...Array.from(
                    { length: 7 - vals.length },
                    (_, i) => maxVal - (maxVal - minVal) * (i / 10),
                  ),
                  ...vals,
                ];
          const minIdx = padded.indexOf(Math.min(...padded));
          nextData.priceHistory = {
            headlinePrice: formatCompactPrice(minVal, lowest.currency),
            dropPercentLabel: `-${Math.max(1, dropPct)}%`,
            alertLabel: "Drop alerts ready",
            points: padded.map((v, idx) => ({
              label: labels[idx % labels.length],
              ratio:
                maxVal > 0 ? Math.max(0.32, Math.min(1, v / maxVal)) : 0.65,
              best: idx === minIdx,
            })),
          };
        } else if (lowNum !== null) {
          nextData.priceHistory = {
            headlinePrice: formatCompactPrice(lowNum, lowest.currency),
            dropPercentLabel: `-${Math.max(1, pct)}%`,
            alertLabel: "Drop alerts ready",
            points: [
              { label: "M", ratio: 0.92 },
              { label: "T", ratio: 0.87 },
              { label: "W", ratio: 0.8 },
              { label: "T", ratio: 0.74 },
              { label: "F", ratio: 0.68 },
              { label: "S", ratio: 0.52, best: true },
              { label: "S", ratio: 0.61 },
            ],
          };
        }

        setLiveData(nextData);
      } catch {
        // Offline or empty catalog gracefully uses bundled Moroccan defaults
      }
    }

    void hydrateFromCatalogue();
    return () => {
      active = false;
    };
  }, [apiBaseUrl]);

  const handleGetStarted = () => {
    completeOnboarding();
    if (isAuthenticated) {
      router.replace("/");
    } else {
      router.replace("/sign-up");
    }
  };

  const handleSignIn = () => {
    completeOnboarding();
    if (isAuthenticated) {
      router.replace("/");
    } else {
      router.replace("/sign-in");
    }
  };

  return (
    <>
      <StatusBar style={colorScheme === "dark" ? "light" : "dark"} />
      <WelcomeCarouselScreen
        data={liveData}
        finalCtaLabel={isAuthenticated ? "Back to Home" : "Get started"}
        on={{
          getStarted: handleGetStarted,
          skip: handleGetStarted,
          signIn: isAuthenticated ? undefined : handleSignIn,
        }}
      />
    </>
  );
}
