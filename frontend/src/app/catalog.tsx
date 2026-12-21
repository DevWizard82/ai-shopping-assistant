import {
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Heart,
  History,
  Plus,
  Search,
  Store,
  Tag,
  Trash2,
} from 'lucide-react-native';
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Linking, Pressable, StyleSheet, Text, View } from 'react-native';

import {
  listingsApi,
  priceHistoryApi,
  productsApi,
  retailersApi,
  wishlistApi,
  type ListingRead,
  type NormalizedProductRead,
  type PriceHistoryRead,
  type ProductOffersRead,
  type ProductRead,
  type RetailerRead,
  type WishlistItemRead,
} from '@/api';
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
} from '@/components/ui/basic';
import { LandedCostForm } from '@/components/ui/landed-cost-form';
import { LandedCostHistory } from '@/components/ui/landed-cost-history';
import { NormalizedProductPanel } from '@/components/ui/normalized-product';
import { PriceHistoryPanel } from '@/components/ui/price-history';
import { ProductMatchingPanel } from '@/components/ui/product-matching';
import { RetailerIngestionPanel } from '@/components/ui/retailer-ingestion';
import { Fonts, Spacing } from '@/constants/theme';
import { useApp } from '@/context/AppContext';
import { useTheme } from '@/hooks/use-theme';
import { formatMoney, toNumber } from '@/lib/format';
import { createRequestGate } from '@/lib/request-gate';

type CatalogTab = 'products' | 'listings' | 'retailers' | 'estimates';

export default function CatalogScreen() {
  const theme = useTheme();
  const { apiBaseUrl, isAuthenticated, canManageCatalogue } = useApp();

  const [tab, setTab] = useState<CatalogTab>('products');
  const [filterText, setFilterText] = useState('');
  const [products, setProducts] = useState<ProductRead[]>([]);
  const [retailers, setRetailers] = useState<RetailerRead[]>([]);
  const [listings, setListings] = useState<ListingRead[]>([]);
  const [wishlist, setWishlist] = useState<WishlistItemRead[]>([]);
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState<{
    tone: 'success' | 'danger';
    message: string;
  } | null>(null);

  // Create Product form
  const [showProductForm, setShowProductForm] = useState(false);
  const [prodName, setProdName] = useState('');
  const [prodBrand, setProdBrand] = useState('');
  const [prodCategory, setProdCategory] = useState('');
  const [prodModel, setProdModel] = useState('');
  const [prodDesc, setProdDesc] = useState('');

  // Create Retailer form
  const [showRetailerForm, setShowRetailerForm] = useState(false);
  const [retName, setRetName] = useState('');
  const [retUrl, setRetUrl] = useState('');
  const [retCountry, setRetCountry] = useState('MA');

  // Create Listing form
  const [showListingForm, setShowListingForm] = useState(false);
  const [listProductId, setListProductId] = useState('');
  const [listRetailerId, setListRetailerId] = useState('');
  const [listTitle, setListTitle] = useState('');
  const [listUrl, setListUrl] = useState('');
  const [listPrice, setListPrice] = useState('');
  const [listCurrency, setListCurrency] = useState('MAD');
  const [listExternalId, setListExternalId] = useState('');
  const [listSeller, setListSeller] = useState('');

  // Expanded Product -> normalized details and paginated offers
  const [expandedProductId, setExpandedProductId] = useState<string | null>(null);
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

  // Expanded Listing -> price history
  const [expandedListingId, setExpandedListingId] = useState<string | null>(null);
  const [pricePoints, setPricePoints] = useState<PriceHistoryRead[]>([]);
  const [loadingPriceHistory, setLoadingPriceHistory] = useState(false);
  const [newPricePoint, setNewPricePoint] = useState('');
  const [newPriceCurrency, setNewPriceCurrency] = useState('MAD');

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

  const needle = filterText.trim().toLowerCase();

  const filteredProducts = useMemo(() => {
    if (!needle) return products;
    return products.filter((p) =>
      [p.name, p.brand, p.category, p.model_number]
        .filter(Boolean)
        .some((v) => v!.toLowerCase().includes(needle)),
    );
  }, [products, needle]);

  const filteredListings = useMemo(() => {
    const list = !needle
      ? listings
      : listings.filter((l) =>
          [
            l.title,
            l.seller_name,
            productMap.get(l.product_id)?.name,
            retailerMap.get(l.retailer_id)?.name,
          ]
            .filter(Boolean)
            .some((v) => v!.toLowerCase().includes(needle)),
        );
    return list.slice().sort((a, b) => (toNumber(a.price) ?? 0) - (toNumber(b.price) ?? 0));
  }, [listings, needle, productMap, retailerMap]);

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
      const [prods, rets, lists] = await Promise.all([
        productsApi.list(0, 100),
        retailersApi.list(0, 100, false),
        listingsApi.list(0, 100),
      ]);
      setProducts(prods);
      setRetailers(rets);
      setListings(lists);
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
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Could not load catalogue',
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
        tone: 'danger',
        message: 'Curator or admin access is required to modify the catalogue.',
      });
      return false;
    }
    return true;
  }, [canManageCatalogue]);

  const handleCreateProduct = async () => {

    if (!requireCatalogueAccess()) return;
    if (prodName.trim().length < 2) {
      setFeedback({ tone: 'danger', message: 'Product name must be at least 2 characters.' });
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
      setProdName('');
      setProdBrand('');
      setProdCategory('');
      setProdModel('');
      setProdDesc('');
      setShowProductForm(false);
      setFeedback({ tone: 'success', message: 'Product added to catalogue.' });
      await loadAll();
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Could not create product',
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
      setFeedback({ tone: 'success', message: 'Product removed.' });
      if (expandedProductId === productId) {
        setExpandedProductId(null);
        requestGate.current.deactivate();
      }
      await loadAll();
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message:
          err instanceof Error
            ? err.message
            : 'Remove linked offers before deleting this product.',
      });
    }
  };

  const handleToggleWishlist = async (productId: string) => {
    if (!isAuthenticated) {
      setFeedback({ tone: 'danger', message: 'Sign in on the Account tab to save wishlist items.' });
      return;
    }
    setFeedback(null);
    const existing = wishlistByProduct.get(productId);
    try {
      if (existing) {
        await wishlistApi.remove(existing.id);
        setFeedback({ tone: 'success', message: 'Removed from wishlist.' });
      } else {
        await wishlistApi.add({ product_id: productId });
        setFeedback({ tone: 'success', message: 'Saved to wishlist.' });
      }
      const wl = await wishlistApi.list();
      setWishlist(wl);
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Wishlist update failed',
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
          err instanceof Error ? err.message : 'Could not load normalized product',
        );
      }
    } finally {
      if (requestGate.current.isActive(productId)) {
        setLoadingNormalizedProduct(false);
      }
    }
  }, []);

  const loadProductOffers = useCallback(
    async (productId: string, skip = 0) => {
      setLoadingProductOffers(true);
      setProductOffersError(null);
      try {
        const data = await productsApi.offers(productId, skip);
        if (requestGate.current.isActive(productId)) setProductOffers(data);
      } catch (err) {
        if (requestGate.current.isActive(productId)) {
          setProductOffersError(
            err instanceof Error ? err.message : 'Could not load retailer offers',
          );
        }
      } finally {
        if (requestGate.current.isActive(productId)) {
          setLoadingProductOffers(false);
        }
      }
    },
    [],
  );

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
      setFeedback({ tone: 'danger', message: 'Retailer name must be at least 2 characters.' });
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
      setRetName('');
      setRetUrl('');
      setRetCountry('MA');
      setShowRetailerForm(false);
      setFeedback({ tone: 'success', message: 'Retailer added.' });
      await loadAll();
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Could not create retailer',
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
      setFeedback({ tone: 'success', message: 'Retailer removed.' });
      await loadAll();
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Could not delete retailer',
      });
    }
  };

  const handleCreateListing = async () => {

    if (!requireCatalogueAccess()) return;
    if (!listProductId || !listRetailerId) {
      setFeedback({
        tone: 'danger',
        message: 'Select both a product and a retailer first.',
      });
      return;
    }
    if (listTitle.trim().length < 2 || !listUrl.trim() || !listPrice.trim()) {
      setFeedback({
        tone: 'danger',
        message: 'Offer title, URL, and positive price are required.',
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
        currency: (listCurrency.trim() || 'MAD').toUpperCase(),
        external_id: listExternalId.trim() || null,
        seller_name: listSeller.trim() || null,
        availability: 'in_stock',
        condition: 'new',
      });
      setListTitle('');
      setListUrl('');
      setListPrice('');
      setListExternalId('');
      setListSeller('');
      setShowListingForm(false);
      setFeedback({ tone: 'success', message: 'Offer published.' });
      await loadAll();
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Could not create offer',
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
      setFeedback({ tone: 'success', message: 'Offer removed.' });
      if (expandedListingId === listingId) setExpandedListingId(null);
      await loadAll();
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Could not delete offer',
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
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Could not load price history',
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
        currency: (newPriceCurrency.trim() || 'MAD').toUpperCase(),
      });
      const history = await priceHistoryApi.byListing(listingId);
      setPricePoints(history);
      setFeedback({ tone: 'success', message: 'Price snapshot recorded.' });
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Could not record price point',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const activeAddLabel =
    tab === 'products'
      ? showProductForm
        ? 'Close'
        : 'Add product'
      : tab === 'listings'
        ? showListingForm
          ? 'Close'
          : 'Add offer'
        : tab === 'retailers'
          ? showRetailerForm
            ? 'Close'
            : 'Add retailer'
          : null;

  const handleToggleAdd = () => {
    if (!requireCatalogueAccess()) return;
    if (tab === 'products') setShowProductForm((v) => !v);
    else if (tab === 'listings') setShowListingForm((v) => !v);
    else if (tab === 'retailers') setShowRetailerForm((v) => !v);
  };

  return (
    <ScreenShell
      title="Catalogue"
      subtitle="Manage tracked products, compare retail offers, and inspect price history"
      refreshing={loading}
      onRefresh={() => void loadAll()}
      rightAction={
        canManageCatalogue && activeAddLabel ? (
          <Button
            label={activeAddLabel}
            icon={<Plus size={15} color="#FFFFFF" strokeWidth={2.2} />}
            onPress={handleToggleAdd}
          />
        ) : undefined
      }>
      {!canManageCatalogue ? (
        <Banner
          tone="warning"
          message="Read-only mode: curator or admin access is required to modify the catalogue."
        />
      ) : null}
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
            options={[
              { value: 'products', label: `Products (${products.length})` },
              { value: 'listings', label: `Offers (${listings.length})` },
              { value: 'retailers', label: `Retailers (${retailers.length})` },
              { value: 'estimates', label: 'Estimates' },
            ]}
          />
        </View>
        <View style={styles.filterWrap}>
          <Field
            value={filterText}
            onChangeText={setFilterText}
            placeholder="Filter by name, brand, or store..."
            leadingIcon={
              <Search size={15} color={theme.inkTertiary} strokeWidth={2} />
            }
          />
        </View>
      </View>

      {loading && products.length === 0 && listings.length === 0 && retailers.length === 0 ? (
        <LoadingState label="Loading catalogue..." />
      ) : null}

      {/* PRODUCTS TAB */}
      {tab === 'products' ? (
        <View style={styles.listGap}>
          {showProductForm ? (
            <Card variant="elevated" padding="md">
              <SectionTitle title="New product" />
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
                  label="Save product"
                  loading={submitting}
                  onPress={() => void handleCreateProduct()}
                />
              </View>
            </Card>
          ) : null}

          {filteredProducts.length === 0 ? (
            <EmptyState
              icon={<Tag size={22} color={theme.cobalt} strokeWidth={2} />}
              title={needle ? 'No matching products' : 'No products in catalogue'}
              description={
                needle
                  ? `Nothing matched "${filterText}".`
                  : 'Add a product to start attaching retail offers and tracking prices.'
              }
            />
          ) : (
            filteredProducts.map((product) => {
              const saved = wishlistByProduct.has(product.id);
              const expanded = expandedProductId === product.id;
              const knownOffers = offersByProduct.get(product.id) ?? [];
              const cheapest = knownOffers[0] ?? null;

              return (
                <Card key={product.id} padding="md">
                  <View style={styles.rowBetween}>
                    <View style={styles.titleBlock}>
                      <Text style={[styles.itemTitle, { color: theme.ink }]}>
                        {product.name}
                      </Text>
                      <View style={styles.tagRow}>
                        {product.brand ? (
                          <Text
                            style={[
                              styles.metaBold,
                              { color: theme.inkSecondary },
                            ]}>
                            {product.brand}
                          </Text>
                        ) : null}
                        {product.category ? (
                          <Badge label={product.category} />
                        ) : null}
                        {product.model_number ? (
                          <MonoText>{product.model_number}</MonoText>
                        ) : null}
                      </View>
                    </View>

                    <View style={styles.priceBlock}>
                      {cheapest ? (
                        <>
                          <Text
                            style={[
                              styles.priceCaption,
                              { color: theme.inkTertiary },
                            ]}>
                            {knownOffers.length}{' '}
                            {knownOffers.length === 1 ? 'offer' : 'offers'} from
                          </Text>
                          <PriceText size="lg" tone="emerald">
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
                      style={[styles.descText, { color: theme.inkSecondary }]}>
                      {product.description}
                    </Text>
                  ) : null}

                  <View style={styles.actionRow}>
                    <Button
                      label={expanded ? 'Hide offers' : 'Compare offers'}
                      variant="secondary"
                      size="sm"
                      icon={
                        expanded ? (
                          <ChevronUp size={14} color={theme.ink} strokeWidth={2} />
                        ) : (
                          <ChevronDown size={14} color={theme.ink} strokeWidth={2} />
                        )
                      }
                      onPress={() => void handleToggleProductOffers(product.id)}
                    />
                    <Button
                      label={saved ? 'Wishlisted' : 'Save'}
                      variant={saved ? 'primary' : 'ghost'}
                      size="sm"
                      icon={
                        <Heart
                          size={13}
                          color={saved ? '#FFFFFF' : theme.ink}
                          strokeWidth={2}
                        />
                      }
                      onPress={() => void handleToggleWishlist(product.id)}
                    />
                    <Button
                      label="Delete"
                      variant="danger"
                      size="sm"
                      icon={
                        <Trash2 size={13} color={theme.crimson} strokeWidth={2} />
                      }
                      onPress={() => void handleDeleteProduct(product.id)}
                    />
                  </View>

                  {expanded ? (
                    <View style={styles.nestedWrap}>
                      <Divider />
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
                    </View>
                  ) : null}
                </Card>
              );
            })
          )}
        </View>
      ) : null}

      {/* OFFERS / LISTINGS TAB */}
      {tab === 'listings' ? (
        <View style={styles.listGap}>
          {showListingForm ? (
            <Card variant="elevated" padding="md">
              <SectionTitle title="New retail offer" />
              <Text style={[styles.pickerLabel, { color: theme.inkSecondary }]}>
                Product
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
                      variant={listProductId === p.id ? 'primary' : 'secondary'}
                      onPress={() => setListProductId(p.id)}
                    />
                  ))}
                </View>
              )}

              <Text style={[styles.pickerLabel, { color: theme.inkSecondary }]}>
                Retailer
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
                      variant={listRetailerId === r.id ? 'primary' : 'secondary'}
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
                  label="Publish offer"
                  loading={submitting}
                  onPress={() => void handleCreateListing()}
                />
              </View>
            </Card>
          ) : null}

          {filteredListings.length === 0 ? (
            <EmptyState
              icon={<History size={22} color={theme.cobalt} strokeWidth={2} />}
              title={needle ? 'No matching offers' : 'No offers tracked yet'}
              description="Publish an offer linking a product and retailer to compare prices and log price history."
            />
          ) : (
            filteredListings.map((listing) => {
              const expanded = expandedListingId === listing.id;
              const product = productMap.get(listing.product_id);
              const retailer = retailerMap.get(listing.retailer_id);
              return (
                <Card key={listing.id} padding="md">
                  <View style={styles.rowBetween}>
                    <View style={styles.titleBlock}>
                      <Text style={[styles.itemTitle, { color: theme.ink }]}>
                        {listing.title}
                      </Text>
                      <View style={styles.tagRow}>
                        <Badge
                          label={retailer?.name ?? listing.seller_name ?? 'Retailer'}
                          tone="accent"
                        />
                        {product ? (
                          <Text
                            style={[
                              styles.descText,
                              { color: theme.inkSecondary },
                            ]}>
                            {product.name}
                          </Text>
                        ) : null}
                      </View>
                    </View>
                    <View style={styles.priceBlock}>
                      <PriceText size="lg">
                        {formatMoney(listing.price, listing.currency)}
                      </PriceText>
                      <Badge
                        label={
                          listing.availability === 'in_stock'
                            ? 'In stock'
                            : listing.availability
                        }
                        tone={
                          listing.availability === 'in_stock'
                            ? 'success'
                            : 'neutral'
                        }
                      />
                    </View>
                  </View>

                  <View style={styles.actionRow}>
                    <Button
                      label={expanded ? 'Hide price history' : 'Price history'}
                      variant="secondary"
                      size="sm"
                      icon={
                        <History size={14} color={theme.ink} strokeWidth={2} />
                      }
                      onPress={() => void handleTogglePriceHistory(listing)}
                    />
                    <Button
                      label="Open store page"
                      variant="ghost"
                      size="sm"
                      icon={
                        <ExternalLink
                          size={13}
                          color={theme.ink}
                          strokeWidth={2}
                        />
                      }
                      onPress={() => void Linking.openURL(listing.url)}
                    />
                    {isAuthenticated ? (
                      <Button
                        label={
                          estimateListing?.id === listing.id
                            ? 'Hide estimate form'
                            : 'Estimate landed cost'
                        }
                        variant="secondary"
                        size="sm"
                        onPress={() =>
                          setEstimateListing((current) =>
                            current?.id === listing.id ? null : listing,
                          )
                        }
                      />
                    ) : null}
                    <Button
                      label="Delete"
                      variant="danger"
                      size="sm"
                      icon={
                        <Trash2 size={13} color={theme.crimson} strokeWidth={2} />
                      }
                      onPress={() => void handleDeleteListing(listing.id)}
                    />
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
                          label="Log price"
                          loading={submitting}
                          onPress={() => void handleRecordPrice(listing.id)}
                        />
                      </View>
                    </View>
                  ) : null}
                </Card>
              );
            })
          )}
        </View>
      ) : null}

      {/* RETAILERS TAB */}
      {tab === 'retailers' ? (
        <View style={styles.listGap}>
          {showRetailerForm ? (
            <Card variant="elevated" padding="md">
              <SectionTitle title="New retailer" />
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
                  label="Save retailer"
                  loading={submitting}
                  onPress={() => void handleCreateRetailer()}
                />
              </View>
            </Card>
          ) : null}

          {filteredRetailers.length === 0 ? (
            <EmptyState
              icon={<Store size={22} color={theme.cobalt} strokeWidth={2} />}
              title={needle ? 'No matching retailers' : 'No retailers configured'}
              description="Add Moroccan or international retailers to attach competing product offers."
            />
          ) : (
            filteredRetailers.map((retailer) => {
              const count = offerCountByRetailer.get(retailer.id) ?? 0;
              return (
                <Card key={retailer.id} padding="md">
                  <View style={styles.rowBetween}>
                    <View style={styles.titleBlock}>
                      <Text style={[styles.itemTitle, { color: theme.ink }]}>
                        {retailer.name}
                      </Text>
                      <View style={styles.tagRow}>
                        {retailer.country_code ? (
                          <Badge label={retailer.country_code} />
                        ) : null}
                        <Badge
                          label={retailer.is_active ? 'Active' : 'Inactive'}
                          tone={retailer.is_active ? 'success' : 'neutral'}
                          dot
                        />
                        <Text
                          style={[
                            styles.descText,
                            { color: theme.inkSecondary },
                          ]}>
                          {count} {count === 1 ? 'offer' : 'offers'}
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
                              size={13}
                              color={theme.ink}
                              strokeWidth={2}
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
                            ? 'Hide search'
                            : 'Search offers'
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
                      <Button
                        label="Delete"
                        variant="danger"
                        size="sm"
                        icon={
                          <Trash2
                            size={13}
                            color={theme.crimson}
                            strokeWidth={2}
                          />
                        }
                        onPress={() => void handleDeleteRetailer(retailer.id)}
                      />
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

      {tab === 'estimates' ? (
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
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.three,
    flexWrap: 'wrap',
  },
  segmentedFlex: {
    flex: 1.4,
    minWidth: 280,
  },
  filterWrap: {
    flex: 1,
    minWidth: 220,
  },
  listGap: {
    gap: Spacing.three,
  },
  rowBetween: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: Spacing.three,
    flexWrap: 'wrap',
  },
  titleBlock: {
    flex: 1,
    minWidth: 200,
    gap: 6,
  },
  priceBlock: {
    alignItems: 'flex-end',
    gap: 4,
  },
  priceCaption: {
    fontSize: 11,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  itemTitle: {
    fontSize: 17,
    fontWeight: '700',
    letterSpacing: -0.3,
    fontFamily: Fonts.sans,
  },
  metaBold: {
    fontSize: 13,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  descText: {
    fontSize: 13,
    lineHeight: 19,
    fontFamily: Fonts.sans,
  },
  tagRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    alignItems: 'center',
  },
  actionRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    alignItems: 'center',
  },
  twoCol: {
    flexDirection: 'row',
    gap: Spacing.two + 4,
    alignItems: 'flex-end',
  },
  flexOne: {
    flex: 1,
  },
  currencyCol: {
    width: 96,
  },
  formFooter: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    gap: 8,
    marginTop: 4,
  },
  nestedWrap: {
    gap: Spacing.three,
  },
  pickerLabel: {
    fontSize: 13,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  chipWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
  },
  recordPriceBar: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    gap: Spacing.two + 4,
    flexWrap: 'wrap',
  },
});
