import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import {
  retailerIntegrationApi,
  type IngestionItemRead,
  type IngestionSummaryRead,
  type RetailerIngestResponse,
  type RetailerRead,
  type RetailerSearchResponse,
  type SearchHitRead,
} from '@/api';
import {
  Badge,
  Banner,
  Button,
  Divider,
  EmptyState,
  Field,
  LoadingState,
  SectionTitle,
} from '@/components/ui/basic';
import { Fonts, Radii, Spacing } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';
import {
  describeIntegrationError,
  ingestionStatusTone,
  type IntegrationErrorDescription,
} from '@/lib/retailer-integration';

const MAX_INGESTION_BATCH = 10;

function IngestionSummary({ summary }: { summary: IngestionSummaryRead }) {
  return (
    <View style={styles.chipWrap}>
      <Badge label={`${summary.total} total`} />
      <Badge label={`${summary.succeeded} succeeded`} tone="success" />
      <Badge label={`${summary.failed} failed`} tone="danger" />
      <Badge label={`${summary.in_progress} in progress`} tone="warning" />
    </View>
  );
}

function IngestionItem({ item }: { item: IngestionItemRead }) {
  const theme = useTheme();
  return (
    <View style={[styles.itemRow, { borderTopColor: theme.border }]}>
      <View style={styles.itemHeader}>
        <Badge
          label={item.status}
          tone={ingestionStatusTone(item.status)}
          dot
        />
        {item.decision ? <Badge label={item.decision} tone="accent" /> : null}
        {item.normalized !== null ? (
          <Badge
            label={item.normalized ? 'normalized' : 'not normalized'}
            tone={item.normalized ? 'success' : 'neutral'}
          />
        ) : null}
        {item.matched !== null ? (
          <Badge
            label={item.matched ? 'matched' : 'not matched'}
            tone={item.matched ? 'success' : 'neutral'}
          />
        ) : null}
      </View>
      <Text
        numberOfLines={2}
        style={[styles.meta, { color: theme.inkSecondary }]}>
        {item.url}
      </Text>
      {item.product_id || item.listing_id ? (
        <Text style={[styles.meta, { color: theme.inkTertiary }]}>
          {item.product_id ? `product ${item.product_id}` : ''}
          {item.product_id && item.listing_id ? ' · ' : ''}
          {item.listing_id ? `listing ${item.listing_id}` : ''}
        </Text>
      ) : null}
      {item.error ? (
        <Text style={[styles.meta, { color: theme.crimson }]}>
          {item.error}
        </Text>
      ) : null}
    </View>
  );
}

export function RetailerIngestionPanel({
  retailer,
  isAuthenticated,
  canManageCatalogue,
}: {
  retailer: RetailerRead;
  isAuthenticated: boolean;
  canManageCatalogue: boolean;
}) {
  const theme = useTheme();
  const [query, setQuery] = useState('');
  const [brand, setBrand] = useState('');
  const [category, setCategory] = useState('electronics.smartphone');
  const [searching, setSearching] = useState(false);
  const [ingesting, setIngesting] = useState(false);
  const [searchResult, setSearchResult] =
    useState<RetailerSearchResponse | null>(null);
  const [ingestResult, setIngestResult] =
    useState<RetailerIngestResponse | null>(null);
  const [searchError, setSearchError] =
    useState<IntegrationErrorDescription | null>(null);
  const [ingestError, setIngestError] =
    useState<IntegrationErrorDescription | null>(null);
  const [selectedUrls, setSelectedUrls] = useState<string[]>([]);

  const hits = searchResult?.hits ?? [];
  const selectedHits: SearchHitRead[] = hits.filter((hit) =>
    selectedUrls.includes(hit.url),
  );

  const toggleHit = (url: string) => {
    setSelectedUrls((current) => {
      if (current.includes(url)) {
        return current.filter((item) => item !== url);
      }
      // The ingest endpoint accepts at most 10 hits per request.
      if (current.length >= MAX_INGESTION_BATCH) return current;
      return [...current, url];
    });
  };

  const runSearch = async () => {
    if (!query.trim()) return;
    setSearching(true);
    setSearchError(null);
    setIngestError(null);
    setIngestResult(null);
    try {
      const result = await retailerIntegrationApi.search(retailer.id, {
        query: query.trim(),
        category: category.trim() || undefined,
        brand: brand.trim() || undefined,
        limit: 20,
      });
      setSearchResult(result);
      setSelectedUrls([]);
    } catch (err) {
      setSearchResult(null);
      setSelectedUrls([]);
      setSearchError(describeIntegrationError(err));
    } finally {
      setSearching(false);
    }
  };

  const runIngestion = async () => {
    if (!canManageCatalogue || selectedHits.length === 0 || !category.trim()) {
      return;
    }
    setIngesting(true);
    setIngestError(null);
    setIngestResult(null);
    try {
      setIngestResult(
        await retailerIntegrationApi.ingest(retailer.id, {
          hits: selectedHits,
          category: category.trim(),
        }),
      );
    } catch (err) {
      setIngestError(describeIntegrationError(err));
    } finally {
      setIngesting(false);
    }
  };

  return (
    <View style={styles.panel}>
      <SectionTitle
        title="Retailer search & ingestion"
        subtitle={`${retailer.name} · the backend adapter decides what can be searched`}
      />

      {!isAuthenticated ? (
        <Banner
          tone="warning"
          message="Sign in to search this retailer. Ingestion additionally requires curator or admin access."
        />
      ) : (
        <>
          <View style={styles.fieldRow}>
            <View style={styles.flexOne}>
              <Field
                label="Search query"
                value={query}
                onChangeText={setQuery}
                placeholder="Samsung Galaxy S25"
              />
            </View>
            <View style={styles.flexOne}>
              <Field
                label="Brand (optional)"
                value={brand}
                onChangeText={setBrand}
                placeholder="Samsung"
              />
            </View>
          </View>
          <Field
            label="Category"
            value={category}
            onChangeText={setCategory}
            placeholder="electronics.smartphone"
            helper="Required for ingestion. The backend resolves its attribute registry server-side."
          />

          <View style={styles.actionRow}>
            <Button
              label="Search retailer"
              size="sm"
              loading={searching}
              disabled={!query.trim()}
              onPress={() => void runSearch()}
            />
            <Text style={[styles.meta, { color: theme.inkTertiary }]}>
              Search is read-only. No listing or product is created.
            </Text>
          </View>

          {searchError ? (
            <View style={styles.errorWrap}>
              <Banner
                tone="danger"
                message={`${searchError.title}: ${searchError.detail}`}
              />
              {searchError.adapterUnavailable ? (
                <Text style={[styles.meta, { color: theme.inkSecondary }]}>
                  No adapter is registered for this retailer in the current
                  deployment. The retailer API does not expose the adapter slug,
                  so availability is only known after a search attempt.
                </Text>
              ) : null}
              <Button
                label="Retry search"
                variant="secondary"
                size="sm"
                loading={searching}
                onPress={() => void runSearch()}
              />
            </View>
          ) : null}

          {searching ? (
            <LoadingState label="Searching retailer..." />
          ) : searchResult ? (
            <View style={styles.results}>
              <View style={styles.chipWrap}>
                <Badge label={`${hits.length} observations`} tone="accent" />
                {canManageCatalogue ? (
                  <Badge label="curator: ingestion available" tone="success" />
                ) : (
                  <Badge label="curator: ingestion required" />
                )}
              </View>

              {hits.length === 0 ? (
                <EmptyState
                  title="No observations returned"
                  description="The adapter returned no hits for this query."
                />
              ) : (
                <View style={[styles.box, { borderColor: theme.border, backgroundColor: theme.surface }]}>
                  {hits.map((hit, index) => {
                    const selected = selectedUrls.includes(hit.url);
                    return (
                      <View
                        key={hit.url}
                        style={[
                          styles.hitRow,
                          index > 0 && {
                            borderTopWidth: 1,
                            borderTopColor: theme.border,
                          },
                        ]}>
                        <View style={styles.flexOne}>
                          <Text
                            numberOfLines={2}
                            style={[styles.hitUrl, { color: theme.ink }]}>
                            {hit.url}
                          </Text>
                          {hit.retailer_sku ? (
                            <Text
                              style={[
                                styles.meta,
                                { color: theme.inkTertiary },
                              ]}>
                              SKU {hit.retailer_sku}
                            </Text>
                          ) : null}
                        </View>
                        {canManageCatalogue ? (
                          <Button
                            label={selected ? 'Selected' : 'Select'}
                            size="sm"
                            variant={selected ? 'primary' : 'secondary'}
                            disabled={
                              !selected &&
                              selectedUrls.length >= MAX_INGESTION_BATCH
                            }
                            onPress={() => toggleHit(hit.url)}
                          />
                        ) : null}
                      </View>
                    );
                  })}
                </View>
              )}

              {canManageCatalogue && hits.length > 0 ? (
                <>
                  <Divider />
                  <View style={styles.actionRow}>
                    <Button
                      label={`Ingest selected (${selectedHits.length}/${MAX_INGESTION_BATCH})`}
                      size="sm"
                      loading={ingesting}
                      disabled={selectedHits.length === 0 || !category.trim()}
                      onPress={() => void runIngestion()}
                    />
                    <Button
                      label="Select all"
                      variant="ghost"
                      size="sm"
                      onPress={() =>
                        setSelectedUrls(hits.map((hit) => hit.url))
                      }
                    />
                    <Button
                      label="Clear"
                      variant="ghost"
                      size="sm"
                      disabled={selectedUrls.length === 0}
                      onPress={() => setSelectedUrls([])}
                    />
                  </View>
                  <Text style={[styles.meta, { color: theme.inkTertiary }]}>
                    Ingestion fetches each selected URL through the backend
                    adapter and runs the existing ingestion saga. Maximum 10
                    unique hits per request.
                  </Text>
                </>
              ) : null}
            </View>
          ) : null}

          {ingestError ? (
            <View style={styles.errorWrap}>
              <Banner
                tone="danger"
                message={`${ingestError.title}: ${ingestError.detail}`}
              />
              <Text style={[styles.meta, { color: theme.inkSecondary }]}>
                Ingestion is not retried automatically. Review the error before
                submitting the selected observations again.
              </Text>
            </View>
          ) : null}

          {ingesting ? <LoadingState label="Ingesting observations..." /> : null}

          {ingestResult ? (
            <View style={styles.results}>
              <SectionTitle
                title="Ingestion result"
                subtitle={`Adapter ${ingestResult.adapter_slug}`}
              />
              <IngestionSummary summary={ingestResult.summary} />
              <View style={[styles.box, { borderColor: theme.border, backgroundColor: theme.surface }]}>
                {ingestResult.items.map((item) => (
                  <IngestionItem key={item.url} item={item} />
                ))}
              </View>
            </View>
          ) : null}
        </>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  panel: {
    gap: Spacing.three,
  },
  fieldRow: {
    flexDirection: 'row',
    gap: Spacing.two + 4,
    flexWrap: 'wrap',
  },
  flexOne: {
    flex: 1,
    minWidth: 200,
  },
  actionRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: 10,
  },
  chipWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    alignItems: 'center',
  },
  meta: {
    fontSize: 12,
    lineHeight: 18,
    fontFamily: Fonts.sans,
  },
  errorWrap: {
    gap: 8,
    alignItems: 'flex-start',
  },
  results: {
    gap: Spacing.three,
  },
  box: {
    borderWidth: 1,
    borderRadius: Radii.md,
    overflow: 'hidden',
  },
  hitRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: Spacing.three,
    paddingHorizontal: 14,
    paddingVertical: 11,
    flexWrap: 'wrap',
  },
  hitUrl: {
    fontSize: 13,
    lineHeight: 19,
    fontFamily: Fonts.sans,
  },
  itemRow: {
    borderTopWidth: 1,
    paddingHorizontal: 14,
    paddingVertical: 11,
    gap: 5,
  },
  itemHeader: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    alignItems: 'center',
  },
});
