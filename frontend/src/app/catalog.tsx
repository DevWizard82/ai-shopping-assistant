import { Image } from "expo-image";
import { useLocalSearchParams, useRouter } from "expo-router";
import {
  Calculator,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Heart,
  History,
  LayoutGrid,
  List,
  Plus,
  Search,
  SlidersHorizontal,
  Store,
  Tag,
  Trash2,
} from "lucide-react-native";
import React, {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { Linking, Pressable, StyleSheet, Text, View } from "react-native";

import {
  discoveryApi,
  listingsApi,
  priceHistoryApi,
  productsApi,
  retailersApi,
  wishlistApi,
  type ListingRead,
  type DiscoveryListingRead,
  type NormalizedProductRead,
  type PriceHistoryRead,
  type ProductOffersRead,
  type ProductRead,
  type RetailerRead,
  type WishlistItemRead,
} from "@/api";
import {
  Badge,
  Banner,
  Button,
  Card,
  Divider,
  EmptyState,
  Field,
  LoadingState,
  MonoText,
  PriceText,
  ScreenShell,
  SectionTitle,
  SegmentedControl,
} from "@/components/ui/basic";
import { LandedCostForm } from "@/components/ui/landed-cost-form";
import { LandedCostHistory } from "@/components/ui/landed-cost-history";
import { LandedCostInsightPanel } from "@/components/ui/landed-cost-insight";
import { NormalizedProductPanel } from "@/components/ui/normalized-product";
import { PriceHistoryPanel } from "@/components/ui/price-history";
import { ProductMatchingPanel } from "@/components/ui/product-matching";
import { RetailerIngestionPanel } from "@/components/ui/retailer-ingestion";
import { Fonts, Radii, Spacing } from "@/constants/theme";
import { useApp } from "@/context/AppContext";
import { useTheme } from "@/hooks/use-theme";
import { formatAvailability, formatMoney, toNumber } from "@/lib/format";
import { getProductImage, getShortModelName } from "@/lib/product-media";
import { createRequestGate } from "@/lib/request-gate";

type CatalogTab = "products" | "listings" | "retailers" | "estimates";
type ProductViewMode = "list" | "grid";

export default function CatalogScreen() {
  const theme = useTheme();
  const router = useRouter();
  const params = useLocalSearchParams<{
    tab?: string;
    product?: string;
    listing?: string;
  }>();
  const { apiBaseUrl, isAuthenticated, canManageCatalogue } = useApp();

  const [tab, setTab] = useState<CatalogTab>(
    params.tab === "estimates" ||
      params.tab === "listings" ||
      params.tab === "retailers"
      ? params.tab
      : "products",
  );
  const [productView, setProductView] = useState<ProductViewMode>("grid");

  useEffect(() => {
    if (
      params.tab === "products" ||
      params.tab === "listings" ||
      params.tab === "estimates" ||
      (params.tab === "retailers" && canManageCatalogue)
    ) {
      setTab(params.tab);
    }
  }, [params.tab, canManageCatalogue]);
  const [selectedCategory, setSelectedCategory] = useState<string>("ALL");
  const [selectedBrand, setSelectedBrand] = useState<string>("ALL");
  const [minPriceFilter, setMinPriceFilter] = useState("");
  const [maxPriceFilter, setMaxPriceFilter] = useState("");
  const [sortBy, setSortBy] = useState<
    "relevance" | "price_asc" | "price_desc"
  >("relevance");
  const [visibleLimit, setVisibleLimit] = useState(24);
  const [filterText, setFilterText] = useState("");
  const [products, setProducts] = useState<ProductRead[]>([]);
  const [retailers, setRetailers] = useState<RetailerRead[]>([]);
  const [listings, setListings] = useState<ListingRead[]>([]);
  const [discoveryListings, setDiscoveryListings] = useState<
    DiscoveryListingRead[]
  >([]);
  const [wishlist, setWishlist] = useState<WishlistItemRead[]>([]);
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState<{
    tone: "success" | "danger";
    message: string;
  } | null>(null);

  // Create Product form
  const [showProductForm, setShowProductForm] = useState(false);
  const [prodName, setProdName] = useState("");
  const [prodBrand, setProdBrand] = useState("");
  const [prodCategory, setProdCategory] = useState("");
  const [prodModel, setProdModel] = useState("");
  const [prodDesc, setProdDesc] = useState("");

  // Create Retailer form
  const [showRetailerForm, setShowRetailerForm] = useState(false);
  const [retName, setRetName] = useState("");
  const [retUrl, setRetUrl] = useState("");
  const [retCountry, setRetCountry] = useState("MA");

  // Create Listing form
  const [showListingForm, setShowListingForm] = useState(false);
  const [listProductId, setListProductId] = useState("");
  const [listRetailerId, setListRetailerId] = useState("");
  const [listTitle, setListTitle] = useState("");
  const [listUrl, setListUrl] = useState("");
  const [listPrice, setListPrice] = useState("");
  const [listCurrency, setListCurrency] = useState("MAD");
  const [listExternalId, setListExternalId] = useState("");
  const [listSeller, setListSeller] = useState("");

  // Expanded Product -> normalized details and paginated offers
  const [expandedProductId, setExpandedProductId] = useState<string | null>(
    null,
  );
  const [normalizedProduct, setNormalizedProduct] =
    useState<NormalizedProductRead | null>(null);
  const [productOffers, setProductOffers] = useState<ProductOffersRead | null>(
    null,
  );
  const [loadingNormalizedProduct, setLoadingNormalizedProduct] =
    useState(false);
  const [loadingProductOffers, setLoadingProductOffers] = useState(false);
  const [normalizedProductError, setNormalizedProductError] = useState<
    string | null
  >(null);
  const [productOffersError, setProductOffersError] = useState<string | null>(
    null,
  );
  const requestGate = useRef(createRequestGate<string>());

  // Expanded Retailer -> search and ingestion workflow
  const [expandedRetailerId, setExpandedRetailerId] = useState<string | null>(
    null,
  );

  // Landed-cost estimation from an offer, plus history refresh.
  const [estimateListing, setEstimateListing] = useState<ListingRead | null>(
    null,
  );
  const [estimateRefreshKey, setEstimateRefreshKey] = useState(0);
  const [insightListing, setInsightListing] = useState<ListingRead | null>(
    null,
  );

  // Expanded Listing -> price history
  const [expandedListingId, setExpandedListingId] = useState<string | null>(
    null,
  );
  const consumedDeepLink = useRef<string | null>(null);

  useEffect(() => {
    const key = params.product || params.listing;
    if (!key || consumedDeepLink.current === key) return;
    if (params.product && products.some((p) => p.id === params.product)) {
      consumedDeepLink.current = key;
      setTab("products");
      setExpandedProductId(params.product);
    } else if (
      params.listing &&
      listings.some((l) => l.id === params.listing)
    ) {
      consumedDeepLink.current = key;
      setTab("listings");
      setExpandedListingId(params.listing);
    }
  }, [params.product, params.listing, products, listings]);
  const [pricePoints, setPricePoints] = useState<PriceHistoryRead[]>([]);
  const [loadingPriceHistory, setLoadingPriceHistory] = useState(false);
  const [newPricePoint, setNewPricePoint] = useState("");
  const [newPriceCurrency, setNewPriceCurrency] = useState("MAD");

  const [submitting, setSubmitting] = useState(false);

  const productMap = useMemo(
    () => new Map(products.map((p) => [p.id, p])),
    [products],
  );
  const retailerMap = useMemo(
    () => new Map(retailers.map((r) => [r.id, r])),
    [retailers],
  );
  const wishlistByProduct = useMemo(
    () => new Map(wishlist.map((w) => [w.product_id, w])),
    [wishlist],
  );

  const offersByProduct = useMemo(() => {
    const map = new Map<string, ListingRead[]>();
    for (const l of listings) {
      if (!l.product_id) continue;
      const arr = map.get(l.product_id) ?? [];
      arr.push(l);
      map.set(l.product_id, arr);
    }
    for (const arr of map.values()) {
      arr.sort((a, b) => (toNumber(a.price) ?? 0) - (toNumber(b.price) ?? 0));
    }
    return map;
  }, [listings]);

  const offerCountByRetailer = useMemo(() => {
    const map = new Map<string, number>();
    for (const l of listings) {
      map.set(l.retailer_id, (map.get(l.retailer_id) ?? 0) + 1);
    }
    return map;
  }, [listings]);

  const productCategories = useMemo(() => {
    const set = new Set<string>();
    for (const p of products) {
      if (p.category) set.add(p.category);
    }
    for (const listing of discoveryListings) {
      if (listing.category) set.add(listing.category);
    }
    return ["ALL", ...Array.from(set)];
  }, [products, discoveryListings]);

  const productBrands = useMemo(() => {
    const set = new Set<string>();
    for (const p of products) {
      if (p.brand) set.add(p.brand);
    }
    for (const listing of discoveryListings) {
      if (listing.brand) set.add(listing.brand);
    }
    return ["ALL", ...Array.from(set).sort((a, b) => a.localeCompare(b))];
  }, [products, discoveryListings]);

  const needle = filterText.trim().toLowerCase();

  const filteredProducts = useMemo(() => {
    const minVal = toNumber(minPriceFilter);
    const maxVal = toNumber(maxPriceFilter);
    const list = products.filter((p) => {
      if (selectedCategory !== "ALL" && p.category !== selectedCategory) {
        return false;
      }
      if (
        selectedBrand !== "ALL" &&
        (p.brand ?? "").toLowerCase() !== selectedBrand.toLowerCase()
      ) {
        return false;
      }
      if (minVal !== null || maxVal !== null) {
        const lowestNum = toNumber(offersByProduct.get(p.id)?.[0]?.price);
        if (lowestNum === null) return false;
        if (minVal !== null && lowestNum < minVal) return false;
        if (maxVal !== null && lowestNum > maxVal) return false;
      }
      if (!needle) return true;
      return [p.name, p.brand, p.category, p.model_number]
        .filter(Boolean)
        .some((v) => v!.toLowerCase().includes(needle));
    });

    if (sortBy === "price_asc") {
      return list.slice().sort((a, b) => {
        const pa =
          toNumber(offersByProduct.get(a.id)?.[0]?.price) ??
          Number.POSITIVE_INFINITY;
        const pb =
          toNumber(offersByProduct.get(b.id)?.[0]?.price) ??
          Number.POSITIVE_INFINITY;
        return pa - pb;
      });
    }
    if (sortBy === "price_desc") {
      return list.slice().sort((a, b) => {
        const pa = toNumber(offersByProduct.get(a.id)?.[0]?.price) ?? -1;
        const pb = toNumber(offersByProduct.get(b.id)?.[0]?.price) ?? -1;
        return pb - pa;
      });
    }
    return list;
  }, [
    products,
    needle,
    selectedCategory,
    selectedBrand,
    minPriceFilter,
    maxPriceFilter,
    sortBy,
    offersByProduct,
  ]);

  const filteredListings = useMemo(() => {
    const list = !needle
      ? listings
      : listings.filter((l) =>
          [
            l.title,
            l.seller_name,
            l.product_id ? productMap.get(l.product_id)?.name : null,
            retailerMap.get(l.retailer_id)?.name,
          ]
            .filter(Boolean)
            .some((v) => v!.toLowerCase().includes(needle)),
        );
    return list
      .slice()
      .sort((a, b) => (toNumber(a.price) ?? 0) - (toNumber(b.price) ?? 0));
  }, [listings, needle, productMap, retailerMap]);

  const standaloneDiscoveries = useMemo(() => {
    const minVal = toNumber(minPriceFilter);
    const maxVal = toNumber(maxPriceFilter);
    const filtered = discoveryListings.filter((listing) => {
      if (listing.product_id !== null) return false;
      if (selectedCategory !== "ALL" && listing.category !== selectedCategory) {
        return false;
      }
      if (
        selectedBrand !== "ALL" &&
        (listing.brand ?? "").toLowerCase() !== selectedBrand.toLowerCase()
      ) {
        return false;
      }
      const price = toNumber(listing.price);
      if (minVal !== null && (price === null || price < minVal)) return false;
      if (maxVal !== null && (price === null || price > maxVal)) return false;
      return (
        !needle ||
        [listing.title, listing.brand, listing.category, listing.retailer_name]
          .filter(Boolean)
          .some((value) => value!.toLowerCase().includes(needle))
      );
    });
    if (sortBy === "price_asc") {
      return filtered.slice().sort((a, b) => Number(a.price) - Number(b.price));
    }
    if (sortBy === "price_desc") {
      return filtered.slice().sort((a, b) => Number(b.price) - Number(a.price));
    }
    return filtered;
  }, [
    discoveryListings,
    selectedCategory,
    selectedBrand,
    minPriceFilter,
    maxPriceFilter,
    needle,
    sortBy,
  ]);

  const filteredRetailers = useMemo(() => {
    if (!needle) return retailers;
    return retailers.filter((r) =>
      [r.name, r.country_code, r.website_url]
        .filter(Boolean)
        .some((v) => v!.toLowerCase().includes(needle)),
    );
  }, [retailers, needle]);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [prods, rets, lists, discoveries] = await Promise.all([
        productsApi.list(0, 100),
        retailersApi.list(0, 100, false),
        listingsApi.list(0, 100),
        discoveryApi.listAll(),
      ]);
      setProducts(prods);
      setRetailers(rets);
      setListings(lists);
      setDiscoveryListings(discoveries);
      if (prods.length > 0 && !listProductId) setListProductId(prods[0].id);
      if (rets.length > 0 && !listRetailerId) setListRetailerId(rets[0].id);

      if (isAuthenticated) {
        const wl = await wishlistApi.list().catch(() => []);
        setWishlist(wl);
      } else {
        setWishlist([]);
      }
    } catch (err) {
      setFeedback({
        tone: "danger",
        message:
          err instanceof Error ? err.message : "Could not load catalogue",
      });
    } finally {
      setLoading(false);
    }
  }, [isAuthenticated, listProductId, listRetailerId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll, apiBaseUrl]);

  const requireCatalogueAccess = useCallback(() => {
    if (!canManageCatalogue) {
      setFeedback({
        tone: "danger",
        message: "Curator or admin access is required to modify the catalogue.",
      });
      return false;
    }
    return true;
  }, [canManageCatalogue]);

  const handleCreateProduct = async () => {
    if (!requireCatalogueAccess()) return;
    if (prodName.trim().length < 2) {
      setFeedback({
        tone: "danger",
        message: "Product name must be at least 2 characters.",
      });
      return;
    }
    setSubmitting(true);
    setFeedback(null);
    try {
      await productsApi.create({
        name: prodName.trim(),
        brand: prodBrand.trim() || null,
        category: prodCategory.trim() || null,
        model_number: prodModel.trim() || null,
        description: prodDesc.trim() || null,
      });
      setProdName("");
      setProdBrand("");
      setProdCategory("");
      setProdModel("");
      setProdDesc("");
      setShowProductForm(false);
      setFeedback({ tone: "success", message: "Product added to catalogue." });
      await loadAll();
    } catch (err) {
      setFeedback({
        tone: "danger",
        message:
          err instanceof Error ? err.message : "Could not create product",
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteProduct = async (productId: string) => {
    if (!requireCatalogueAccess()) return;
    setFeedback(null);
    try {
      await productsApi.remove(productId);
      setFeedback({ tone: "success", message: "Product removed." });
      if (expandedProductId === productId) {
        setExpandedProductId(null);
        requestGate.current.deactivate();
      }
      await loadAll();
    } catch (err) {
      setFeedback({
        tone: "danger",
        message:
          err instanceof Error
            ? err.message
            : "Remove linked offers before deleting this product.",
      });
    }
  };

  const handleToggleWishlist = async (productId: string) => {
    if (!isAuthenticated) {
      setFeedback({
        tone: "danger",
        message: "Sign in on the Account tab to save wishlist items.",
      });
      return;
    }
    setFeedback(null);
    const existing = wishlistByProduct.get(productId);
    try {
      if (existing) {
        await wishlistApi.remove(existing.id);
        setFeedback({ tone: "success", message: "Removed from wishlist." });
      } else {
        await wishlistApi.add({ product_id: productId });
        setFeedback({ tone: "success", message: "Saved to wishlist." });
      }
      const wl = await wishlistApi.list();
      setWishlist(wl);
    } catch (err) {
      setFeedback({
        tone: "danger",
        message: err instanceof Error ? err.message : "Wishlist update failed",
      });
    }
  };

  const loadNormalizedProduct = useCallback(async (productId: string) => {
    setLoadingNormalizedProduct(true);
    setNormalizedProductError(null);
    try {
      const data = await productsApi.normalized(productId);
      if (requestGate.current.isActive(productId)) setNormalizedProduct(data);
    } catch (err) {
      if (requestGate.current.isActive(productId)) {
        setNormalizedProductError(
          err instanceof Error
            ? err.message
            : "Could not load normalized product",
        );
      }
    } finally {
      if (requestGate.current.isActive(productId)) {
        setLoadingNormalizedProduct(false);
      }
    }
  }, []);

  const loadProductOffers = useCallback(async (productId: string, skip = 0) => {
    setLoadingProductOffers(true);
    setProductOffersError(null);
    try {
      const data = await productsApi.offers(productId, skip);
      if (requestGate.current.isActive(productId)) setProductOffers(data);
    } catch (err) {
      if (requestGate.current.isActive(productId)) {
        setProductOffersError(
          err instanceof Error ? err.message : "Could not load retailer offers",
        );
      }
    } finally {
      if (requestGate.current.isActive(productId)) {
        setLoadingProductOffers(false);
      }
    }
  }, []);

  const handleToggleProductOffers = (productId: string) => {
    if (expandedProductId === productId) {
      setExpandedProductId(null);
      requestGate.current.deactivate();
      return;
    }
    setExpandedProductId(productId);
    requestGate.current.activate(productId);
    setNormalizedProduct(null);
    setProductOffers(null);
    setNormalizedProductError(null);
    setProductOffersError(null);
    void loadNormalizedProduct(productId);
    void loadProductOffers(productId);
  };

  const handleCreateRetailer = async () => {
    if (!requireCatalogueAccess()) return;
    if (retName.trim().length < 2) {
      setFeedback({
        tone: "danger",
        message: "Retailer name must be at least 2 characters.",
      });
      return;
    }
    setSubmitting(true);
    setFeedback(null);
    try {
      await retailersApi.create({
        name: retName.trim(),
        website_url: retUrl.trim() || null,
        country_code: retCountry.trim().toUpperCase() || null,
        is_active: true,
      });
      setRetName("");
      setRetUrl("");
      setRetCountry("MA");
      setShowRetailerForm(false);
      setFeedback({ tone: "success", message: "Retailer added." });
      await loadAll();
    } catch (err) {
      setFeedback({
        tone: "danger",
        message:
          err instanceof Error ? err.message : "Could not create retailer",
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteRetailer = async (retailerId: string) => {
    if (!requireCatalogueAccess()) return;
    setFeedback(null);
    try {
      await retailersApi.remove(retailerId);
      setFeedback({ tone: "success", message: "Retailer removed." });
      await loadAll();
    } catch (err) {
      setFeedback({
        tone: "danger",
        message:
          err instanceof Error ? err.message : "Could not delete retailer",
      });
    }
  };

  const handleCreateListing = async () => {
    if (!requireCatalogueAccess()) return;
    if (!listProductId || !listRetailerId) {
      setFeedback({
        tone: "danger",
        message: "Select both a product and a retailer first.",
      });
      return;
    }
    if (listTitle.trim().length < 2 || !listUrl.trim() || !listPrice.trim()) {
      setFeedback({
        tone: "danger",
        message: "Offer title, URL, and positive price are required.",
      });
      return;
    }
    setSubmitting(true);
    setFeedback(null);
    try {
      await listingsApi.create({
        product_id: listProductId,
        retailer_id: listRetailerId,
        title: listTitle.trim(),
        url: listUrl.trim(),
        price: listPrice.trim(),
        currency: (listCurrency.trim() || "MAD").toUpperCase(),
        external_id: listExternalId.trim() || null,
        seller_name: listSeller.trim() || null,
        availability: "in_stock",
        condition: "new",
      });
      setListTitle("");
      setListUrl("");
      setListPrice("");
      setListExternalId("");
      setListSeller("");
      setShowListingForm(false);
      setFeedback({ tone: "success", message: "Offer published." });
      await loadAll();
    } catch (err) {
      setFeedback({
        tone: "danger",
        message: err instanceof Error ? err.message : "Could not create offer",
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteListing = async (listingId: string) => {
    if (!requireCatalogueAccess()) return;
    setFeedback(null);
    try {
      await listingsApi.remove(listingId);
      setFeedback({ tone: "success", message: "Offer removed." });
      if (expandedListingId === listingId) setExpandedListingId(null);
      await loadAll();
    } catch (err) {
      setFeedback({
        tone: "danger",
        message: err instanceof Error ? err.message : "Could not delete offer",
      });
    }
  };

  const handleTogglePriceHistory = async (listing: ListingRead) => {
    if (expandedListingId === listing.id) {
      setExpandedListingId(null);
      return;
    }
    setExpandedListingId(listing.id);
    setNewPriceCurrency(listing.currency);
    setNewPricePoint(listing.price);
    setLoadingPriceHistory(true);
    try {
      const history = await priceHistoryApi.byListing(listing.id);
      setPricePoints(history);
    } catch (err) {
      setFeedback({
        tone: "danger",
        message:
          err instanceof Error ? err.message : "Could not load price history",
      });
    } finally {
      setLoadingPriceHistory(false);
    }
  };

  const handleRecordPrice = async (listingId: string) => {
    if (!requireCatalogueAccess()) return;
    if (!newPricePoint.trim()) return;
    setSubmitting(true);
    setFeedback(null);
    try {
      await priceHistoryApi.create({
        listing_id: listingId,
        price: newPricePoint.trim(),
        currency: (newPriceCurrency.trim() || "MAD").toUpperCase(),
      });
      const history = await priceHistoryApi.byListing(listingId);
      setPricePoints(history);
      setFeedback({ tone: "success", message: "Price snapshot recorded." });
    } catch (err) {
      setFeedback({
        tone: "danger",
        message:
          err instanceof Error ? err.message : "Could not record price point",
      });
    } finally {
      setSubmitting(false);
    }
  };

  const activeAddLabel =
    tab === "products"
      ? showProductForm
        ? "Close"
        : "Add Product"
      : tab === "listings"
        ? showListingForm
          ? "Close"
          : "Add Offer"
        : tab === "retailers"
          ? showRetailerForm
            ? "Close"
            : "Add Retailer"
          : null;

  const handleToggleAdd = () => {
    if (!requireCatalogueAccess()) return;
    if (tab === "products") setShowProductForm((v) => !v);
    else if (tab === "listings") setShowListingForm((v) => !v);
    else if (tab === "retailers") setShowRetailerForm((v) => !v);
  };

  return (
    <ScreenShell
      eyebrow={canManageCatalogue ? "CATALOGUE STUDIO" : "COLLECTION INDEX"}
      title={canManageCatalogue ? "Catalogue" : "Explore Deals"}
      subtitle={
        canManageCatalogue
          ? "Curate tracked products, manage retailers, estimate landed costs in MAD, and inspect snapshots"
          : "Compare live retail offers, estimate landed costs in MAD, and inspect price & estimate history"
      }
      refreshing={loading}
      onRefresh={() => void loadAll()}
      rightAction={
        canManageCatalogue && activeAddLabel ? (
          <Button
            label={activeAddLabel}
            icon={<Plus size={14} color={theme.ctaText} strokeWidth={1.8} />}
            onPress={handleToggleAdd}
          />
        ) : (
          <Button
            label="Search & Filters"
            size="sm"
            icon={
              <SlidersHorizontal
                size={14}
                color={theme.ctaText}
                strokeWidth={1.9}
              />
            }
            onPress={() => router.push("/search")}
          />
        )
      }
    >
      {feedback ? (
        <Banner
          tone={feedback.tone}
          message={feedback.message}
          onDismiss={() => setFeedback(null)}
        />
      ) : null}

      <View style={styles.toolbarRow}>
        <View style={styles.segmentedFlex}>
          <SegmentedControl
            value={tab}
            onChange={setTab}
            options={
              canManageCatalogue
                ? [
                    {
                      value: "products",
                      label: `Products (${products.length})`,
                    },
                    { value: "listings", label: `Offers (${listings.length})` },
                    {
                      value: "retailers",
                      label: `Retailers (${retailers.length})`,
                    },
                    { value: "estimates", label: "Estimates" },
                  ]
                : [
                    { value: "products", label: `Deals (${products.length})` },
                    { value: "listings", label: `Offers (${listings.length})` },
                    { value: "estimates", label: "My Estimates" },
                  ]
            }
          />
        </View>
        <View style={styles.filterWrap}>
          <Field
            value={filterText}
            onChangeText={setFilterText}
            placeholder="Filter by name, brand, or store..."
            leadingIcon={
              <Search size={15} color={theme.inkTertiary} strokeWidth={1.6} />
            }
          />
        </View>
      </View>

      {loading &&
      products.length === 0 &&
      listings.length === 0 &&
      retailers.length === 0 ? (
        <LoadingState label="Loading catalogue..." />
      ) : null}

      {/* PRODUCTS TAB */}
      {tab === "products" ? (
        <View style={styles.listGap}>
          {/* Open Fashion Filter & View Bar (Category_Grid view 669:724) */}
          <View style={styles.subToolbar}>
            <View style={styles.categoryPillsRow}>
              <Text style={[styles.countLabel, { color: theme.inkBody }]}>
                {filteredProducts.length + standaloneDiscoveries.length}{" "}
                {filteredProducts.length === 1 ? "ITEM" : "ITEMS"}
              </Text>
              {productCategories.map((cat) => {
                const active = selectedCategory === cat;
                return (
                  <Pressable
                    key={cat}
                    onPress={() => setSelectedCategory(cat)}
                    style={[
                      styles.categoryTag,
                      {
                        backgroundColor: active
                          ? theme.surfaceWarm
                          : theme.surface,
                        borderColor: active ? theme.primary : theme.borderLight,
                      },
                    ]}
                  >
                    <Text
                      style={[
                        styles.categoryTagText,
                        { color: active ? theme.ink : theme.inkSecondary },
                      ]}
                    >
                      {cat === "ALL" ? "All" : cat}
                    </Text>
                  </Pressable>
                );
              })}
            </View>

            <View
              style={[
                styles.viewToggle,
                {
                  borderColor: theme.borderLight,
                  backgroundColor: theme.surface,
                },
              ]}
            >
              <Pressable
                onPress={() => setProductView("list")}
                accessibilityLabel="List view"
                style={[
                  styles.viewToggleBtn,
                  productView === "list" && {
                    backgroundColor: theme.surfaceWarm,
                  },
                ]}
              >
                <List
                  size={15}
                  color={productView === "list" ? theme.ink : theme.inkTertiary}
                  strokeWidth={1.7}
                />
              </Pressable>
              <Pressable
                onPress={() => setProductView("grid")}
                accessibilityLabel="Grid view"
                style={[
                  styles.viewToggleBtn,
                  productView === "grid" && {
                    backgroundColor: theme.surfaceWarm,
                  },
                ]}
              >
                <LayoutGrid
                  size={15}
                  color={productView === "grid" ? theme.ink : theme.inkTertiary}
                  strokeWidth={1.7}
                />
              </Pressable>
            </View>
          </View>

          {/* Brand, Price & Sort Controls */}
          <View style={styles.categoryPillsRow}>
            {productBrands.length > 1
              ? productBrands.map((brandName) => {
                  const active = selectedBrand === brandName;
                  return (
                    <Pressable
                      key={brandName}
                      onPress={() => setSelectedBrand(brandName)}
                      style={[
                        styles.categoryTag,
                        {
                          backgroundColor: active
                            ? theme.surfaceWarm
                            : theme.surface,
                          borderColor: active
                            ? theme.primary
                            : theme.borderLight,
                        },
                      ]}
                    >
                      <Text
                        style={[
                          styles.categoryTagText,
                          { color: active ? theme.ink : theme.inkSecondary },
                        ]}
                      >
                        {brandName === "ALL" ? "All brands" : brandName}
                      </Text>
                    </Pressable>
                  );
                })
              : null}
            {(
              [
                { key: "relevance", label: "Relevance" },
                { key: "price_asc", label: "Price: Low → High" },
                { key: "price_desc", label: "Price: High → Low" },
              ] as const
            ).map((opt) => {
              const active = sortBy === opt.key;
              return (
                <Pressable
                  key={opt.key}
                  onPress={() => setSortBy(opt.key)}
                  style={[
                    styles.categoryTag,
                    {
                      backgroundColor: active
                        ? theme.surfaceWarm
                        : theme.surface,
                      borderColor: active ? theme.primary : theme.borderLight,
                    },
                  ]}
                >
                  <Text
                    style={[
                      styles.categoryTagText,
                      { color: active ? theme.ink : theme.inkSecondary },
                    ]}
                  >
                    {opt.label}
                  </Text>
                </Pressable>
              );
            })}
          </View>

          <View style={styles.twoCol}>
            <View style={styles.flexOne}>
              <Field
                value={minPriceFilter}
                onChangeText={setMinPriceFilter}
                placeholder="Min price (MAD)"
                keyboardType="numeric"
              />
            </View>
            <View style={styles.flexOne}>
              <Field
                value={maxPriceFilter}
                onChangeText={setMaxPriceFilter}
                placeholder="Max price (MAD)"
                keyboardType="numeric"
              />
            </View>
          </View>

          {canManageCatalogue && showProductForm ? (
            <Card variant="elevated" padding="md">
              <SectionTitle title="New Product" ornament />
              <Field
                label="Product name"
                value={prodName}
                onChangeText={setProdName}
                placeholder="Sony WH-1000XM5 Wireless Headphones"
              />
              <View style={styles.twoCol}>
                <View style={styles.flexOne}>
                  <Field
                    label="Brand"
                    value={prodBrand}
                    onChangeText={setProdBrand}
                    placeholder="Sony"
                  />
                </View>
                <View style={styles.flexOne}>
                  <Field
                    label="Category"
                    value={prodCategory}
                    onChangeText={setProdCategory}
                    placeholder="Audio"
                  />
                </View>
              </View>
              <Field
                label="Model number"
                value={prodModel}
                onChangeText={setProdModel}
                placeholder="WH1000XM5"
              />
              <Field
                label="Description"
                value={prodDesc}
                onChangeText={setProdDesc}
                placeholder="Key specifications or buying notes"
                multiline
              />
              <View style={styles.formFooter}>
                <Button
                  label="Cancel"
                  variant="ghost"
                  onPress={() => setShowProductForm(false)}
                />
                <Button
                  label="Save Product"
                  loading={submitting}
                  onPress={() => void handleCreateProduct()}
                />
              </View>
            </Card>
          ) : null}

          {standaloneDiscoveries.length > 0 ? (
            <View style={styles.listGap}>
              <Text style={[styles.itemTitle, { color: theme.ink }]}>
                Unmatched retailer listings
              </Text>
              {standaloneDiscoveries.slice(0, visibleLimit).map((listing) => (
                <Card key={listing.id} padding="md">
                  <View style={styles.rowBetween}>
                    <View style={styles.tagRow}>
                      <Image
                        source={getProductImage(null, listing.image_url)}
                        style={{
                          width: 64,
                          height: 64,
                          borderRadius: Radii.sm,
                        }}
                        contentFit="contain"
                      />
                      <View style={styles.titleBlock}>
                        <Text style={[styles.itemTitle, { color: theme.ink }]}>
                          {listing.title}
                        </Text>
                        <Text
                          style={[
                            styles.descText,
                            { color: theme.inkSecondary },
                          ]}
                        >
                          {[
                            listing.brand,
                            listing.category,
                            listing.retailer_name,
                          ]
                            .filter(Boolean)
                            .join(" · ")}
                        </Text>
                        <Badge
                          label={formatAvailability(listing.availability)}
                          tone={
                            formatAvailability(listing.availability) ===
                            "In stock"
                              ? "success"
                              : "neutral"
                          }
                        />
                      </View>
                    </View>
                    <View style={styles.priceBlock}>
                      <PriceText size="lg">
                        {formatMoney(listing.price, listing.currency)}
                      </PriceText>
                      <Button
                        label="Store Page"
                        variant="ghost"
                        size="sm"
                        icon={
                          <ExternalLink
                            size={12}
                            color={theme.ink}
                            strokeWidth={1.7}
                          />
                        }
                        onPress={() => void Linking.openURL(listing.url)}
                      />
                    </View>
                  </View>
                </Card>
              ))}
              {standaloneDiscoveries.length > visibleLimit ? (
                <Button
                  label={`Show more (${standaloneDiscoveries.length - visibleLimit} remaining)`}
                  variant="secondary"
                  size="sm"
                  onPress={() => setVisibleLimit((previous) => previous + 24)}
                />
              ) : null}
            </View>
          ) : null}

          {filteredProducts.length === 0 &&
          standaloneDiscoveries.length === 0 ? (
            <EmptyState
              icon={<Tag size={22} color={theme.primary} strokeWidth={1.6} />}
              title={
                needle ? "No matching products" : "No products in catalogue"
              }
              description={
                needle
                  ? `Nothing matched "${filterText}".`
                  : "Add a product to start attaching retail offers and tracking prices."
              }
            />
          ) : filteredProducts.length === 0 ? null : productView === "grid" ? (
            <View style={styles.gridWrap}>
              {filteredProducts.slice(0, visibleLimit).map((product) => {
                const saved = wishlistByProduct.has(product.id);
                const knownOffers = offersByProduct.get(product.id) ?? [];
                const cheapest = knownOffers[0] ?? null;
                return (
                  <Card
                    key={product.id}
                    padding="sm"
                    style={styles.gridProductCard}
                  >
                    <View
                      style={[
                        styles.gridPhotoWrap,
                        { backgroundColor: theme.surfaceSubtle },
                      ]}
                    >
                      <Image
                        source={getProductImage(product, cheapest?.image_url)}
                        style={styles.gridPhoto}
                        contentFit="cover"
                        transition={180}
                      />
                      {product.category ? (
                        <View
                          style={[
                            styles.gridCatBadge,
                            { backgroundColor: theme.surface },
                          ]}
                        >
                          <Text
                            style={[styles.gridCatLabel, { color: theme.ink }]}
                          >
                            {product.category}
                          </Text>
                        </View>
                      ) : null}
                      <Pressable
                        onPress={() => void handleToggleWishlist(product.id)}
                        hitSlop={8}
                        accessibilityLabel={
                          saved ? "Remove from list" : "Save to list"
                        }
                        style={[
                          styles.gridHeartBtn,
                          { backgroundColor: theme.surface },
                        ]}
                      >
                        <Heart
                          size={16}
                          color={saved ? theme.primary : theme.ink}
                          fill={saved ? theme.primary : "transparent"}
                          strokeWidth={1.9}
                        />
                      </Pressable>
                    </View>

                    <View style={styles.gridInfo}>
                      {product.brand ? (
                        <Text
                          style={[
                            styles.brandMeta,
                            { color: theme.inkSecondary },
                          ]}
                        >
                          {product.brand}
                        </Text>
                      ) : null}
                      <Text
                        numberOfLines={2}
                        style={[styles.gridTitle, { color: theme.ink }]}
                      >
                        {getShortModelName(product)}
                      </Text>
                      <View style={styles.gridPriceRow}>
                        {cheapest ? (
                          <PriceText size="md">
                            {formatMoney(cheapest.price, cheapest.currency)}
                          </PriceText>
                        ) : (
                          <Badge label="No offers yet" />
                        )}
                        {knownOffers.length > 0 ? (
                          <Text
                            style={[
                              styles.offerCountMeta,
                              { color: theme.inkTertiary },
                            ]}
                          >
                            {knownOffers.length}{" "}
                            {knownOffers.length === 1 ? "store" : "stores"}
                          </Text>
                        ) : null}
                      </View>
                    </View>

                    <View style={styles.actionRow}>
                      <Button
                        label="Compare & MAD cost"
                        variant="secondary"
                        size="sm"
                        onPress={() => {
                          setProductView("list");
                          void handleToggleProductOffers(product.id);
                        }}
                      />
                      {canManageCatalogue ? (
                        <Button
                          label="Delete"
                          variant="danger"
                          size="sm"
                          onPress={() => void handleDeleteProduct(product.id)}
                        />
                      ) : null}
                    </View>
                  </Card>
                );
              })}
            </View>
          ) : (
            filteredProducts.slice(0, visibleLimit).map((product) => {
              const saved = wishlistByProduct.has(product.id);
              const expanded = expandedProductId === product.id;
              const knownOffers = offersByProduct.get(product.id) ?? [];
              const cheapest = knownOffers[0] ?? null;

              return (
                <Card key={product.id} padding="md">
                  <View style={styles.rowBetween}>
                    <View style={styles.listThumbRow}>
                      <View
                        style={[
                          styles.listThumb,
                          { backgroundColor: theme.surfaceSubtle },
                        ]}
                      >
                        <Image
                          source={getProductImage(product, cheapest?.image_url)}
                          style={styles.gridPhoto}
                          contentFit="cover"
                          transition={180}
                        />
                      </View>
                      <View style={styles.titleBlock}>
                        <View style={styles.tagRow}>
                          {product.brand ? (
                            <Text
                              style={[
                                styles.brandMeta,
                                { color: theme.inkSecondary },
                              ]}
                            >
                              {product.brand}
                            </Text>
                          ) : null}
                          {product.category ? (
                            <Badge label={product.category} variant="border" />
                          ) : null}
                          {canManageCatalogue && product.model_number ? (
                            <MonoText>{product.model_number}</MonoText>
                          ) : null}
                        </View>
                        <Text style={[styles.itemTitle, { color: theme.ink }]}>
                          {product.name}
                        </Text>
                      </View>
                    </View>

                    <View style={styles.priceBlock}>
                      {cheapest ? (
                        <>
                          <Text
                            style={[
                              styles.priceCaption,
                              { color: theme.inkTertiary },
                            ]}
                          >
                            From ({knownOffers.length}{" "}
                            {knownOffers.length === 1 ? "store" : "stores"})
                          </Text>
                          <PriceText size="lg">
                            {formatMoney(cheapest.price, cheapest.currency)}
                          </PriceText>
                        </>
                      ) : (
                        <Badge label="No offers yet" />
                      )}
                    </View>
                  </View>

                  {product.description ? (
                    <Text
                      style={[styles.descText, { color: theme.inkSecondary }]}
                    >
                      {product.description}
                    </Text>
                  ) : null}

                  <View style={styles.actionRow}>
                    <Button
                      label={expanded ? "Hide offers" : "Compare offers"}
                      variant="secondary"
                      size="sm"
                      icon={
                        expanded ? (
                          <ChevronUp
                            size={13}
                            color={theme.ink}
                            strokeWidth={1.8}
                          />
                        ) : (
                          <ChevronDown
                            size={13}
                            color={theme.ink}
                            strokeWidth={1.8}
                          />
                        )
                      }
                      onPress={() => void handleToggleProductOffers(product.id)}
                    />
                    <Button
                      label={saved ? "On my list" : "Add to list"}
                      variant={saved ? "accent" : "ghost"}
                      size="sm"
                      icon={
                        <Heart
                          size={13}
                          color={saved ? theme.ctaText : theme.primary}
                          fill={saved ? theme.ctaText : "transparent"}
                          strokeWidth={1.8}
                        />
                      }
                      onPress={() => void handleToggleWishlist(product.id)}
                    />
                    {canManageCatalogue ? (
                      <Button
                        label="Delete"
                        variant="danger"
                        size="sm"
                        icon={
                          <Trash2
                            size={12}
                            color={theme.crimson}
                            strokeWidth={1.8}
                          />
                        }
                        onPress={() => void handleDeleteProduct(product.id)}
                      />
                    ) : null}
                  </View>

                  {expanded ? (
                    <View style={styles.nestedWrap}>
                      <Divider />
                      {canManageCatalogue ? (
                        <>
                          {normalizedProductError ? (
                            <Banner
                              tone="danger"
                              message={normalizedProductError}
                              onDismiss={() => setNormalizedProductError(null)}
                            />
                          ) : null}
                          {loadingNormalizedProduct && !normalizedProduct ? (
                            <LoadingState label="Loading normalized product..." />
                          ) : null}
                          {normalizedProduct ||
                          productOffers ||
                          loadingProductOffers ||
                          productOffersError ? (
                            <NormalizedProductPanel
                              product={normalizedProduct}
                              offers={productOffers}
                              offersLoading={loadingProductOffers}
                              offersError={productOffersError}
                              onOffersPage={(skip) =>
                                void loadProductOffers(product.id, skip)
                              }
                            />
                          ) : null}
                          <Divider />
                          <ProductMatchingPanel
                            key={product.id}
                            product={product}
                            products={products}
                            isAuthenticated={isAuthenticated}
                          />
                        </>
                      ) : knownOffers.length === 0 ? (
                        <Text
                          style={[
                            styles.descText,
                            { color: theme.inkSecondary },
                          ]}
                        >
                          No store offers tracked for this item yet.
                        </Text>
                      ) : (
                        <View
                          style={[
                            styles.shopperOffersBox,
                            {
                              borderColor: theme.border,
                              backgroundColor: theme.surfaceSubtle,
                            },
                          ]}
                        >
                          {knownOffers.map((offer, idx) => {
                            const storeName =
                              retailerMap.get(offer.retailer_id)?.name ??
                              offer.seller_name ??
                              "Tracked store";
                            const isBest = idx === 0;
                            const isEstimating =
                              estimateListing?.id === offer.id;
                            return (
                              <View
                                key={offer.id}
                                style={[
                                  styles.shopperOfferWrap,
                                  idx > 0 && {
                                    borderTopWidth: 1,
                                    borderTopColor: theme.border,
                                  },
                                ]}
                              >
                                <View style={styles.shopperOfferRow}>
                                  <View style={styles.titleBlock}>
                                    <View style={styles.tagRow}>
                                      <Text
                                        style={[
                                          styles.offerStoreName,
                                          { color: theme.ink },
                                        ]}
                                      >
                                        {storeName}
                                      </Text>
                                      {isBest ? (
                                        <Badge
                                          label="Best price"
                                          tone="success"
                                        />
                                      ) : null}
                                    </View>
                                    <Text
                                      numberOfLines={1}
                                      style={[
                                        styles.descText,
                                        { color: theme.inkSecondary },
                                      ]}
                                    >
                                      {offer.title}
                                    </Text>
                                  </View>

                                  <View style={styles.shopperOfferRight}>
                                    <PriceText size="md">
                                      {formatMoney(offer.price, offer.currency)}
                                    </PriceText>
                                    <Pressable
                                      onPress={() =>
                                        void Linking.openURL(offer.url)
                                      }
                                      hitSlop={6}
                                      accessibilityLabel="Open store page"
                                    >
                                      <ExternalLink
                                        size={15}
                                        color={theme.inkSecondary}
                                        strokeWidth={1.8}
                                      />
                                    </Pressable>
                                  </View>
                                </View>

                                {isAuthenticated ? (
                                  <View style={styles.actionRow}>
                                    <Button
                                      label={
                                        isEstimating
                                          ? "Hide estimator"
                                          : "Estimate total in MAD"
                                      }
                                      variant="secondary"
                                      size="sm"
                                      icon={
                                        <Calculator
                                          size={13}
                                          color={theme.primary}
                                          strokeWidth={1.9}
                                        />
                                      }
                                      onPress={() =>
                                        setEstimateListing((current) =>
                                          current?.id === offer.id
                                            ? null
                                            : offer,
                                        )
                                      }
                                    />
                                  </View>
                                ) : null}

                                {isEstimating ? (
                                  <LandedCostForm
                                    key={offer.id}
                                    listing={offer}
                                    onCreated={() =>
                                      setEstimateRefreshKey((v) => v + 1)
                                    }
                                    onCancel={() => setEstimateListing(null)}
                                  />
                                ) : null}
                              </View>
                            );
                          })}
                        </View>
                      )}
                    </View>
                  ) : null}
                </Card>
              );
            })
          )}
          {filteredProducts.length > visibleLimit ? (
            <Button
              label={`Show more (${filteredProducts.length - visibleLimit} remaining)`}
              variant="secondary"
              size="sm"
              onPress={() => setVisibleLimit((prev) => prev + 24)}
            />
          ) : null}
        </View>
      ) : null}

      {/* OFFERS / LISTINGS TAB */}
      {tab === "listings" ? (
        <View style={styles.listGap}>
          {canManageCatalogue && showListingForm ? (
            <Card variant="elevated" padding="md">
              <SectionTitle title="New Retail Offer" ornament />
              <Text style={[styles.pickerLabel, { color: theme.inkSecondary }]}>
                PRODUCT
              </Text>
              {products.length === 0 ? (
                <Text style={[styles.descText, { color: theme.crimson }]}>
                  Add a product first before creating an offer.
                </Text>
              ) : (
                <View style={styles.chipWrap}>
                  {products.map((p) => (
                    <Button
                      key={p.id}
                      label={p.name}
                      size="sm"
                      variant={listProductId === p.id ? "primary" : "secondary"}
                      onPress={() => setListProductId(p.id)}
                    />
                  ))}
                </View>
              )}

              <Text style={[styles.pickerLabel, { color: theme.inkSecondary }]}>
                RETAILER
              </Text>
              {retailers.length === 0 ? (
                <Text style={[styles.descText, { color: theme.crimson }]}>
                  Add a retailer first before creating an offer.
                </Text>
              ) : (
                <View style={styles.chipWrap}>
                  {retailers.map((r) => (
                    <Button
                      key={r.id}
                      label={r.name}
                      size="sm"
                      variant={
                        listRetailerId === r.id ? "primary" : "secondary"
                      }
                      onPress={() => setListRetailerId(r.id)}
                    />
                  ))}
                </View>
              )}

              <Field
                label="Offer title"
                value={listTitle}
                onChangeText={setListTitle}
                placeholder="Sony WH-1000XM5 Black — Official Warranty"
              />
              <Field
                label="Product page URL"
                value={listUrl}
                onChangeText={setListUrl}
                placeholder="https://store.example.ma/item-1"
                autoCapitalize="none"
              />
              <View style={styles.twoCol}>
                <View style={styles.flexOne}>
                  <Field
                    label="Price"
                    value={listPrice}
                    onChangeText={setListPrice}
                    placeholder="3390.00"
                    keyboardType="decimal-pad"
                  />
                </View>
                <View style={styles.currencyCol}>
                  <Field
                    label="Currency"
                    value={listCurrency}
                    onChangeText={setListCurrency}
                    placeholder="MAD"
                    autoCapitalize="characters"
                    maxLength={3}
                  />
                </View>
              </View>
              <View style={styles.twoCol}>
                <View style={styles.flexOne}>
                  <Field
                    label="Retailer SKU"
                    value={listExternalId}
                    onChangeText={setListExternalId}
                    placeholder="SKU-101"
                  />
                </View>
                <View style={styles.flexOne}>
                  <Field
                    label="Seller name"
                    value={listSeller}
                    onChangeText={setListSeller}
                    placeholder="Official Store"
                  />
                </View>
              </View>
              <View style={styles.formFooter}>
                <Button
                  label="Cancel"
                  variant="ghost"
                  onPress={() => setShowListingForm(false)}
                />
                <Button
                  label="Publish Offer"
                  loading={submitting}
                  onPress={() => void handleCreateListing()}
                />
              </View>
            </Card>
          ) : null}

          {filteredListings.length === 0 ? (
            <EmptyState
              icon={
                <History size={22} color={theme.primary} strokeWidth={1.6} />
              }
              title={needle ? "No matching offers" : "No offers tracked yet"}
              description="Publish an offer linking a product and retailer to compare prices and log price history."
            />
          ) : (
            filteredListings.map((listing) => {
              const expanded = expandedListingId === listing.id;
              const product = listing.product_id
                ? productMap.get(listing.product_id)
                : undefined;
              const retailer = retailerMap.get(listing.retailer_id);
              return (
                <Card key={listing.id} padding="md">
                  <View style={styles.rowBetween}>
                    <View style={styles.titleBlock}>
                      <View style={styles.tagRow}>
                        <Badge
                          label={
                            retailer?.name ?? listing.seller_name ?? "Retailer"
                          }
                          tone="accent"
                        />
                        {product ? (
                          <Text
                            style={[
                              styles.descText,
                              { color: theme.inkSecondary },
                            ]}
                          >
                            {product.name}
                          </Text>
                        ) : null}
                      </View>
                      <Text style={[styles.itemTitle, { color: theme.ink }]}>
                        {listing.title}
                      </Text>
                    </View>
                    <View style={styles.priceBlock}>
                      <PriceText size="lg">
                        {formatMoney(listing.price, listing.currency)}
                      </PriceText>
                      <Badge
                        label={formatAvailability(listing.availability)}
                        tone={
                          formatAvailability(listing.availability) ===
                          "In stock"
                            ? "success"
                            : "neutral"
                        }
                      />
                    </View>
                  </View>

                  <View style={styles.actionRow}>
                    <Button
                      label={expanded ? "Hide Price History" : "Price History"}
                      variant="secondary"
                      size="sm"
                      icon={
                        <History
                          size={13}
                          color={theme.ink}
                          strokeWidth={1.7}
                        />
                      }
                      onPress={() => void handleTogglePriceHistory(listing)}
                    />
                    <Button
                      label="Store Page"
                      variant="ghost"
                      size="sm"
                      icon={
                        <ExternalLink
                          size={12}
                          color={theme.ink}
                          strokeWidth={1.7}
                        />
                      }
                      onPress={() => void Linking.openURL(listing.url)}
                    />
                    {isAuthenticated ? (
                      <Button
                        label={
                          estimateListing?.id === listing.id
                            ? "Hide Estimate Form"
                            : "Estimate Landed Cost"
                        }
                        variant="secondary"
                        size="sm"
                        onPress={() => {
                          setInsightListing(null);
                          setEstimateListing((current) =>
                            current?.id === listing.id ? null : listing,
                          );
                        }}
                      />
                    ) : null}
                    {isAuthenticated ? (
                      <Button
                        label={
                          insightListing?.id === listing.id
                            ? "Hide Insight"
                            : "Landed-Cost Insight"
                        }
                        variant="secondary"
                        size="sm"
                        onPress={() => {
                          setEstimateListing(null);
                          setInsightListing((current) =>
                            current?.id === listing.id ? null : listing,
                          );
                        }}
                      />
                    ) : null}
                    {canManageCatalogue ? (
                      <Button
                        label="Delete"
                        variant="danger"
                        size="sm"
                        icon={
                          <Trash2
                            size={12}
                            color={theme.crimson}
                            strokeWidth={1.8}
                          />
                        }
                        onPress={() => void handleDeleteListing(listing.id)}
                      />
                    ) : null}
                  </View>

                  {estimateListing?.id === listing.id ? (
                    <View style={styles.nestedWrap}>
                      <Divider />
                      <LandedCostForm
                        key={listing.id}
                        listing={listing}
                        onCreated={() =>
                          setEstimateRefreshKey((value) => value + 1)
                        }
                        onCancel={() => setEstimateListing(null)}
                      />
                    </View>
                  ) : null}

                  {insightListing?.id === listing.id ? (
                    <View style={styles.nestedWrap}>
                      <Divider />
                      <LandedCostInsightPanel
                        key={`insight-${listing.id}`}
                        listing={listing}
                        isAuthenticated={isAuthenticated}
                        refreshKey={estimateRefreshKey}
                      />
                    </View>
                  ) : null}

                  {expanded ? (
                    <View style={styles.nestedWrap}>
                      <Divider />
                      {loadingPriceHistory ? (
                        <LoadingState label="Loading price timeline..." />
                      ) : (
                        <PriceHistoryPanel
                          points={pricePoints}
                          currentPrice={listing.price}
                          currency={listing.currency}
                        />
                      )}

                      {canManageCatalogue ? (
                        <View style={styles.recordPriceBar}>
                          <View style={styles.flexOne}>
                            <Field
                              label="Record new price snapshot"
                              value={newPricePoint}
                              onChangeText={setNewPricePoint}
                              placeholder="3290.00"
                              keyboardType="decimal-pad"
                            />
                          </View>
                          <View style={styles.currencyCol}>
                            <Field
                              label="Currency"
                              value={newPriceCurrency}
                              onChangeText={setNewPriceCurrency}
                              placeholder="MAD"
                              maxLength={3}
                              autoCapitalize="characters"
                            />
                          </View>
                          <Button
                            label="Log Price"
                            loading={submitting}
                            onPress={() => void handleRecordPrice(listing.id)}
                          />
                        </View>
                      ) : null}
                    </View>
                  ) : null}
                </Card>
              );
            })
          )}
        </View>
      ) : null}

      {/* RETAILERS TAB */}
      {tab === "retailers" ? (
        <View style={styles.listGap}>
          {canManageCatalogue && showRetailerForm ? (
            <Card variant="elevated" padding="md">
              <SectionTitle title="New Retailer" ornament />
              <Field
                label="Store name"
                value={retName}
                onChangeText={setRetName}
                placeholder="Jumia Maroc"
              />
              <View style={styles.twoCol}>
                <View style={styles.flexOne}>
                  <Field
                    label="Website URL"
                    value={retUrl}
                    onChangeText={setRetUrl}
                    placeholder="https://www.jumia.ma"
                    autoCapitalize="none"
                  />
                </View>
                <View style={styles.currencyCol}>
                  <Field
                    label="Country"
                    value={retCountry}
                    onChangeText={setRetCountry}
                    placeholder="MA"
                    maxLength={2}
                    autoCapitalize="characters"
                  />
                </View>
              </View>
              <View style={styles.formFooter}>
                <Button
                  label="Cancel"
                  variant="ghost"
                  onPress={() => setShowRetailerForm(false)}
                />
                <Button
                  label="Save Retailer"
                  loading={submitting}
                  onPress={() => void handleCreateRetailer()}
                />
              </View>
            </Card>
          ) : null}

          {filteredRetailers.length === 0 ? (
            <EmptyState
              icon={<Store size={22} color={theme.primary} strokeWidth={1.6} />}
              title={
                needle ? "No matching retailers" : "No retailers configured"
              }
              description="Add Moroccan or international retailers to attach competing product offers."
            />
          ) : (
            filteredRetailers.map((retailer) => {
              const count = offerCountByRetailer.get(retailer.id) ?? 0;
              return (
                <Card key={retailer.id} padding="md">
                  <View style={styles.rowBetween}>
                    <View style={styles.titleBlock}>
                      <Text style={[styles.brandUpper, { color: theme.ink }]}>
                        {retailer.name}
                      </Text>
                      <View style={styles.tagRow}>
                        {retailer.country_code ? (
                          <Badge
                            label={retailer.country_code}
                            variant="border"
                          />
                        ) : null}
                        <Badge
                          label={retailer.is_active ? "Active" : "Inactive"}
                          tone={retailer.is_active ? "success" : "neutral"}
                          dot
                        />
                        <Text
                          style={[
                            styles.descText,
                            { color: theme.inkSecondary },
                          ]}
                        >
                          {count} {count === 1 ? "offer" : "offers"}
                        </Text>
                      </View>
                    </View>

                    <View style={styles.actionRow}>
                      {retailer.website_url ? (
                        <Button
                          label="Website"
                          variant="ghost"
                          size="sm"
                          icon={
                            <ExternalLink
                              size={12}
                              color={theme.ink}
                              strokeWidth={1.7}
                            />
                          }
                          onPress={() =>
                            void Linking.openURL(retailer.website_url!)
                          }
                        />
                      ) : null}
                      <Button
                        label={
                          expandedRetailerId === retailer.id
                            ? "Hide Search"
                            : "Search Offers"
                        }
                        variant="secondary"
                        size="sm"
                        icon={
                          <Search size={13} color={theme.ink} strokeWidth={2} />
                        }
                        onPress={() =>
                          setExpandedRetailerId((current) =>
                            current === retailer.id ? null : retailer.id,
                          )
                        }
                      />
                      {canManageCatalogue ? (
                        <Button
                          label="Delete"
                          variant="danger"
                          size="sm"
                          icon={
                            <Trash2
                              size={12}
                              color={theme.crimson}
                              strokeWidth={1.8}
                            />
                          }
                          onPress={() => void handleDeleteRetailer(retailer.id)}
                        />
                      ) : null}
                    </View>
                  </View>
                  {expandedRetailerId === retailer.id ? (
                    <View style={styles.nestedWrap}>
                      <Divider />
                      <RetailerIngestionPanel
                        key={retailer.id}
                        retailer={retailer}
                        isAuthenticated={isAuthenticated}
                        canManageCatalogue={canManageCatalogue}
                      />
                    </View>
                  ) : null}
                </Card>
              );
            })
          )}
        </View>
      ) : null}

      {tab === "estimates" ? (
        <LandedCostHistory
          isAuthenticated={isAuthenticated}
          refreshKey={estimateRefreshKey}
        />
      ) : null}
    </ScreenShell>
  );
}

const styles = StyleSheet.create({
  toolbarRow: {
    flexDirection: "row",
    alignItems: "flex-end",
    gap: Spacing.four,
    flexWrap: "wrap",
  },
  segmentedFlex: {
    flex: 1.4,
    minWidth: 280,
  },
  filterWrap: {
    flex: 1,
    minWidth: 220,
  },
  subToolbar: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: Spacing.two,
    flexWrap: "wrap",
  },
  categoryPillsRow: {
    flexDirection: "row",
    alignItems: "center",
    flexWrap: "wrap",
    gap: 8,
  },
  countLabel: {
    fontSize: 12,
    letterSpacing: 1.8,
    marginRight: 6,
    fontFamily: Fonts.sans,
  },
  categoryTag: {
    paddingHorizontal: 13,
    paddingVertical: 6,
    borderRadius: Radii.pill,
    borderWidth: 1,
  },
  categoryTagText: {
    fontSize: 12,
    letterSpacing: 0.4,
    fontFamily: Fonts.sans,
  },
  viewToggle: {
    flexDirection: "row",
    borderWidth: 1,
    borderRadius: Radii.pill,
    overflow: "hidden",
  },
  viewToggleBtn: {
    paddingHorizontal: 11,
    paddingVertical: 7,
    alignItems: "center",
    justifyContent: "center",
  },
  listGap: {
    gap: Spacing.three,
  },
  gridWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: Spacing.three,
  },
  gridProductCard: {
    width: "31.5%",
    minWidth: 220,
    flexGrow: 1,
    justifyContent: "space-between",
  },
  gridPhotoWrap: {
    height: 162,
    borderRadius: Radii.md,
    overflow: "hidden",
    position: "relative",
  },
  gridPhoto: {
    width: "100%",
    height: "100%",
  },
  gridCatBadge: {
    position: "absolute",
    top: 10,
    left: 10,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: Radii.pill,
  },
  gridCatLabel: {
    fontSize: 11,
    fontWeight: "600",
    fontFamily: Fonts.sans,
  },
  gridHeartBtn: {
    position: "absolute",
    top: 10,
    right: 10,
    width: 34,
    height: 34,
    borderRadius: 999,
    alignItems: "center",
    justifyContent: "center",
  },
  gridInfo: {
    gap: 4,
  },
  gridTitle: {
    fontSize: 15,
    fontWeight: "600",
    lineHeight: 20,
    fontFamily: Fonts.sans,
  },
  gridPriceRow: {
    flexDirection: "row",
    alignItems: "baseline",
    justifyContent: "space-between",
    gap: 8,
    marginTop: 2,
  },
  offerCountMeta: {
    fontSize: 12,
    fontFamily: Fonts.sans,
  },
  listThumbRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    flex: 1,
    minWidth: 220,
  },
  listThumb: {
    width: 60,
    height: 60,
    borderRadius: Radii.md,
    overflow: "hidden",
  },
  brandMeta: {
    fontSize: 12,
    fontWeight: "600",
    fontFamily: Fonts.sans,
  },
  shopperOffersBox: {
    borderWidth: 1,
    borderRadius: Radii.md,
    overflow: "hidden",
  },
  shopperOfferWrap: {
    padding: 13,
    gap: 10,
  },
  shopperOfferRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 10,
    flexWrap: "wrap",
  },
  shopperOfferRight: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
  },
  offerStoreName: {
    fontSize: 14,
    fontWeight: "700",
    fontFamily: Fonts.sans,
  },
  rowBetween: {
    flexDirection: "row",
    alignItems: "flex-start",
    justifyContent: "space-between",
    gap: Spacing.three,
    flexWrap: "wrap",
  },
  titleBlock: {
    flex: 1,
    minWidth: 200,
    gap: 6,
  },
  priceBlock: {
    alignItems: "flex-end",
    gap: 4,
  },
  priceCaption: {
    fontSize: 10,
    letterSpacing: 1.6,
    fontFamily: Fonts.sans,
  },
  brandUpper: {
    fontSize: 13,
    letterSpacing: 2.4,
    textTransform: "uppercase",
    fontFamily: Fonts.sans,
  },
  itemTitle: {
    fontSize: 16,
    lineHeight: 22,
    fontFamily: Fonts.sans,
  },
  descText: {
    fontSize: 13,
    lineHeight: 20,
    fontFamily: Fonts.sans,
  },
  tagRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
    alignItems: "center",
  },
  actionRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
    alignItems: "center",
  },
  twoCol: {
    flexDirection: "row",
    gap: Spacing.two + 4,
    alignItems: "flex-end",
  },
  flexOne: {
    flex: 1,
  },
  currencyCol: {
    width: 96,
  },
  formFooter: {
    flexDirection: "row",
    justifyContent: "flex-end",
    gap: 8,
    marginTop: 4,
  },
  nestedWrap: {
    gap: Spacing.three,
  },
  pickerLabel: {
    fontSize: 11,
    letterSpacing: 1.8,
    fontFamily: Fonts.sans,
  },
  chipWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
  },
  recordPriceBar: {
    flexDirection: "row",
    alignItems: "flex-end",
    gap: Spacing.two + 4,
    flexWrap: "wrap",
  },
});
