export interface HealthResponse {
  status: string;
  service: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface GoogleAuthRequest {
  id_token: string;
  nonce?: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
}

export interface AuthSessionResponse {
  authenticated: boolean;
  user: UserRead | null;
}

export interface ForgotPasswordRequest {
  email: string;
}

export interface ForgotPasswordResponse {
  message: string;
  expires_in_minutes: number;
  delivery: "smtp" | "log";
  dev_reset_url: string | null;
}

export interface ResetPasswordRequest {
  token: string;
  new_password: string;
}

export interface ResetPasswordResponse {
  message: string;
}

export interface PasswordResetOtpRequest {
  email: string;
}

export interface PasswordResetOtpRequestResponse {
  message: string;
  expires_in_minutes: number;
  resend_after_seconds: number;
}

export interface PasswordResetOtpVerifyRequest {
  email: string;
  otp: string;
}

export interface PasswordResetOtpVerifyResponse {
  reset_token: string;
  expires_in_minutes: number;
}

export interface PasswordResetOtpCompleteRequest {
  reset_token: string;
  new_password: string;
}

export type UserRole = "user" | "curator" | "admin";

export interface UserCreate {
  email: string;
  password: string;
  full_name?: string | null;
}

export interface UserUpdate {
  email?: string | null;
  full_name?: string | null;
}

export interface UserRead {
  id: string;
  email: string;
  full_name: string | null;
  is_active: boolean;
  role: UserRole;
  created_at: string;
  updated_at: string;
}

export interface ProductCreate {
  name: string;
  brand?: string | null;
  model_number?: string | null;
  category?: string | null;
  description?: string | null;
  attributes?: Record<string, unknown>;
}

export interface ProductUpdate {
  name?: string | null;
  brand?: string | null;
  model_number?: string | null;
  category?: string | null;
  description?: string | null;
  attributes?: Record<string, unknown> | null;
}

export interface ProductRead {
  id: string;
  name: string;
  brand: string | null;
  model_number: string | null;
  category: string | null;
  description: string | null;
  attributes: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface RetailerCreate {
  name: string;
  website_url?: string | null;
  country_code?: string | null;
  is_active?: boolean;
}

export interface RetailerUpdate {
  name?: string | null;
  website_url?: string | null;
  country_code?: string | null;
  is_active?: boolean | null;
}

export interface RetailerRead {
  id: string;
  name: string;
  website_url: string | null;
  country_code: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface ListingCreate {
  product_id: string;
  retailer_id: string;
  external_id?: string | null;
  title: string;
  url: string;
  image_url?: string | null;
  price: string;
  currency?: string;
  seller_name?: string | null;
  availability?: string;
  condition?: string;
}

export interface ListingUpdate {
  title?: string | null;
  url?: string | null;
  price?: string | null;
  currency?: string | null;
  seller_name?: string | null;
  availability?: string | null;
  condition?: string | null;
}

export interface ListingRead {
  id: string;
  product_id: string | null;
  retailer_id: string;
  external_id: string | null;
  title: string;
  brand?: string | null;
  category?: string | null;
  url: string;
  image_url?: string | null;
  price: string;
  currency: string;
  seller_name: string | null;
  availability: string;
  condition: string;
  last_checked_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DiscoveryListingRead {
  id: string;
  product_id: string | null;
  retailer_id: string;
  title: string;
  product_name: string | null;
  brand: string | null;
  category: string | null;
  url: string;
  image_url: string | null;
  price: string;
  currency: string;
  availability: string;
  condition: string;
  retailer_name: string;
  last_checked_at: string | null;
  created_at: string;
}

export interface DiscoveryListingPageRead {
  items: DiscoveryListingRead[];
  total: number;
  skip: number;
  limit: number;
}

export interface DiscoveryListingQuery {
  skip?: number;
  limit?: number;
  q?: string;
  category?: string;
  brand?: string;
  retailer_id?: string;
  min_price?: string;
  max_price?: string;
  in_stock?: boolean;
  sort?: "newest" | "price_asc" | "price_desc";
}

export interface PriceHistoryCreate {
  listing_id: string;
  price: string;
  currency: string;
}

export interface PriceHistoryRead {
  id: string;
  listing_id: string | null;
  listing_reference: string;
  price: string;
  currency: string;
  observed_at: string;
  recorded_at: string;
  source_kind: string;
  source_reference: string | null;
  retailer_observation_id: string | null;
  availability: string | null;
  condition: string | null;
  observation_key: string;
  product_id: string | null;
  retailer_id: string | null;
  product_name: string | null;
  retailer_name: string | null;
  listing_title: string | null;
  listing_url: string | null;
}

export interface ShoppingSessionCreate {
  query: string;
  budget_min?: string | null;
  budget_max?: string | null;
  currency?: string;
  preferences?: Record<string, unknown>;
}

export interface ShoppingSessionRead {
  id: string;
  user_id: string | null;
  query: string;
  budget_min: string | null;
  budget_max: string | null;
  currency: string;
  preferences: Record<string, unknown>;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface SearchResultCreate {
  session_id: string;
  listing_id?: string | null;
  rank: number;
  relevance_score?: number | null;
  notes?: string | null;
  captured_price?: string | null;
  captured_currency?: string | null;
}

export interface SearchResultRead {
  id: string;
  session_id: string;
  listing_id: string | null;
  rank: number;
  relevance_score: number | null;
  notes: string | null;
  captured_price: string | null;
  captured_currency: string | null;
}

export interface WishlistItemCreate {
  product_id: string;
}

export interface WishlistItemRead {
  id: string;
  user_id: string;
  product_id: string;
  created_at: string;
}

export interface DealNotificationRead {
  id: string;
  product_id: string;
  listing_id: string | null;
  product_name: string;
  listing_title: string;
  retailer_name: string | null;
  listing_url: string;
  previous_price: string;
  current_price: string;
  currency: string;
  is_read: boolean;
  created_at: string;
}

export interface DealNotificationListRead {
  items: DealNotificationRead[];
  total: number;
  unread_count: number;
  skip: number;
  limit: number;
}

export interface DealNotificationUnreadCountRead {
  unread_count: number;
}

export interface DealNotificationMarkReadRead {
  updated_count: number;
}

export interface ShippingProfileCreate {
  country_code?: string;
  city: string;
  postal_code?: string | null;
  preferred_currency?: string;
  is_default?: boolean;
}

export interface ShippingProfileUpdate {
  country_code?: string | null;
  city?: string | null;
  postal_code?: string | null;
  preferred_currency?: string | null;
  is_default?: boolean | null;
}

export interface ShippingProfileRead {
  id: string;
  user_id: string;
  country_code: string;
  city: string;
  postal_code: string | null;
  preferred_currency: string;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface AgentRunCreate {
  session_id: string;
  agent_name: string;
  input_data?: Record<string, unknown>;
}

export interface AgentRunExecutionUpdate {
  status: string;
  output_data?: Record<string, unknown> | null;
  error_message?: string | null;
  model_name?: string | null;
  prompt_tokens?: number | null;
  completion_tokens?: number | null;
  started_at?: string | null;
  finished_at?: string | null;
}

export interface AgentRunRead {
  id: string;
  session_id: string | null;
  agent_name: string;
  status: string;
  input_data: Record<string, unknown>;
  output_data: Record<string, unknown> | null;
  error_message: string | null;
  model_name: string | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface AgentEvidenceRead {
  tool_name: string;
  tool_call_id: string | null;
  ok: boolean;
  arguments: Record<string, unknown> | null;
  result: unknown;
  error_code: string | null;
}

export interface AgentExecutionRead {
  run_id: string;
  status: string;
  answer: string;
  evidence: AgentEvidenceRead[];
  product_ids: string[];
  limitations: string[];
}

export interface AgentRunStepRead {
  id: string;
  run_id: string;
  step_index: number;
  kind: "llm" | "tool" | string;
  status: "pending" | "running" | "completed" | "failed" | string;
  tool_name: string | null;
  tool_call_id: string | null;
  arguments: Record<string, unknown> | null;
  result_summary: Record<string, unknown> | null;
  error: Record<string, unknown> | null;
  latency_ms: number | null;
  input_tokens: number | null;
  output_tokens: number | null;
  created_at: string;
}

export type ValueState =
  | "explicit"
  | "extracted"
  | "manual"
  | "missing"
  | "unknown"
  | "ambiguous"
  | "conflicting";

export interface TextScalarRead {
  kind: "text";
  original: string;
  display: string;
  match_key: string;
}

export interface QuantityScalarRead {
  kind: "quantity";
  unit: string;
  amount: string;
  original_unit?: string | null;
}

export interface MeasureScalarRead {
  kind: "attribute_measure";
  unit: string;
  amount: string;
  original_unit?: string | null;
}

export interface BooleanScalarRead {
  kind: "boolean";
  value: boolean;
}

export interface CategoricalScalarRead {
  kind: "categorical";
  vocabulary: string;
  canonical: string;
  original: string;
}

export interface ResolutionScalarRead {
  kind: "display_resolution";
  short_side_px: number;
  long_side_px: number;
  original: string;
}

export interface GtinScalarRead {
  kind: "gtin";
  value: string;
  original: string;
}

export interface MpnScalarRead {
  kind: "mpn";
  value: string;
  manufacturer_scope: string | null;
  original: string;
}

export interface VersionScalarRead {
  kind: "version";
  major: number;
  minor: number | null;
  patch: number | null;
}

export interface OperatingSystemScalarRead {
  kind: "operating_system";
  family: string;
  version: VersionScalarRead | null;
  original: string;
}

export type AttributeScalarRead =
  | TextScalarRead
  | QuantityScalarRead
  | MeasureScalarRead
  | BooleanScalarRead
  | CategoricalScalarRead
  | ResolutionScalarRead
  | GtinScalarRead
  | MpnScalarRead
  | VersionScalarRead
  | OperatingSystemScalarRead;

export interface NormalizedAttributeRead {
  key: string;
  state: ValueState;
  is_complete: boolean | null;
  values: AttributeScalarRead[];
  candidates: AttributeScalarRead[];
  candidates_truncated: boolean;
}

export interface ProductIdentifierRead {
  scheme: "gtin" | "mpn";
  value: string;
  role: string | null;
  manufacturer_scope: string | null;
}

export interface NormalizationMetadataRead {
  version: string | null;
  generation: number;
  normalized_at: string | null;
}

export interface NormalizedProductRead {
  id: string;
  name: string;
  brand: string | null;
  category: string | null;
  status: string;
  model_number: string | null;
  description: string | null;
  normalization: NormalizationMetadataRead;
  attributes: NormalizedAttributeRead[];
  identifiers: ProductIdentifierRead[];
}

export interface OfferRetailerRead {
  id: string;
  name: string;
  country_code: string | null;
}

export interface ProductOfferRead {
  id: string;
  retailer: OfferRetailerRead;
  title: string;
  url: string;
  image_url?: string | null;
  price: string;
  currency: string;
  availability: string;
  condition: string;
  last_checked_at: string | null;
}

export interface ProductOffersRead {
  items: ProductOfferRead[];
  total: number;
  skip: number;
  limit: number;
}

export interface ProductMatchRequest {
  left_product_id: string;
  right_product_id: string;
}

export type MatchOutcome =
  | "match"
  | "possible_match"
  | "no_match"
  | "insufficient_information"
  | "conflict";

export type OverallRelation =
  | "same_product"
  | "same_family_different_variant"
  | "different_family"
  | "uncertain"
  | "conflict";

export type SignalKind =
  | "category"
  | "gtin"
  | "mpn"
  | "brand"
  | "model_name"
  | "model_number"
  | "variant_attribute"
  | "descriptive_attribute"
  | "completeness"
  | "configuration";

export type SignalDirection = "supports" | "opposes" | "neutral";

export type SignalStrength = "decisive" | "strong" | "weak";

export interface MatchSignalRead {
  kind: SignalKind;
  direction: SignalDirection;
  strength: SignalStrength;
  attribute_key: string | null;
  explanation: string;
}

export interface KeyComponentRead {
  key: string;
  tokens: string[];
}

export interface FamilyKeyRead {
  category: string;
  components: KeyComponentRead[];
  unresolved: string[];
}

export interface VariantKeyRead {
  family: FamilyKeyRead;
  components: KeyComponentRead[];
  unresolved: string[];
}

export interface FamilyMatchResultRead {
  outcome: MatchOutcome;
  left_family_key: FamilyKeyRead;
  right_family_key: FamilyKeyRead;
  signals: MatchSignalRead[];
  configuration_issues: string[];
}

export interface VariantMatchResultRead {
  outcome: MatchOutcome;
  left_variant_key: VariantKeyRead;
  right_variant_key: VariantKeyRead;
  signals: MatchSignalRead[];
  unresolved_attributes: string[];
  configuration_issues: string[];
}

export interface ProductMatchResultRead {
  relation: OverallRelation;
  family: FamilyMatchResultRead;
  variant: VariantMatchResultRead | null;
  signals: MatchSignalRead[];
  explanation: string[];
  configuration_issues: string[];
}

export interface SearchHitRead {
  url: string;
  retailer_sku?: string | null;
}

export interface RetailerSearchRequest {
  query: string;
  category?: string | null;
  brand?: string | null;
  limit?: number;
}

export interface RetailerSearchResponse {
  hits: SearchHitRead[];
}

export interface RetailerIngestRequest {
  hits: SearchHitRead[];
  category: string;
}

export type IngestionItemStatus = "succeeded" | "in_progress" | "failed";

export interface IngestionItemRead {
  url: string;
  status: IngestionItemStatus;
  listing_id: string | null;
  product_id: string | null;
  decision: string | null;
  normalized: boolean | null;
  matched: boolean | null;
  error: string | null;
}

export interface IngestionSummaryRead {
  total: number;
  succeeded: number;
  failed: number;
  in_progress: number;
}

export interface RetailerIngestResponse {
  retailer_id: string;
  adapter_slug: string;
  items: IngestionItemRead[];
  summary: IngestionSummaryRead;
}

export type ImportRegime = "personal" | "commercial";
export type LogisticsCostStatus =
  | "known"
  | "estimated"
  | "unknown"
  | "exempt"
  | "not_applicable";

export interface ShipmentContextCreate {
  origin_country: string;
  destination_country: string;
  origin_postal_code?: string | null;
  destination_postal_code?: string | null;
  shipment_date?: string | null;
}

export interface LogisticsCostInputCreate {
  status: LogisticsCostStatus;
  amount?: string | null;
  currency?: string | null;
  source?: string | null;
  quote_reference?: string | null;
  observed_at?: string | null;
  shipment?: ShipmentContextCreate | null;
  explanation?: string;
}

export interface LandedCostEstimateCreate {
  listing_id: string;
  import_regime: ImportRegime;
  hs_code?: string | null;
  country_of_origin?: string | null;
  as_of?: string | null;
  shipping?: LogisticsCostInputCreate | null;
  insurance?: LogisticsCostInputCreate | null;
  domestic_delivery?: LogisticsCostInputCreate | null;
}

export interface MoneyRead {
  amount: string;
  currency: string;
}

export interface ExchangeRateRead {
  base: string;
  quote: string;
  rate: string;
  as_of?: string | null;
  source?: string | null;
}

export interface RuleReferenceRead {
  rule_id: string;
  version: string;
  source?: string | null;
}

export interface CostLineRead {
  component: string;
  status: string;
  amount?: MoneyRead | null;
  source_amount?: MoneyRead | null;
  exchange_rate?: ExchangeRateRead | null;
  basis?: MoneyRead | null;
  rate?: string | null;
  rule?: RuleReferenceRead | null;
  explanation: string;
  provenance?: string | null;
}

export interface MissingRequirementRead {
  component: string;
  reason: string;
}

export interface FxSnapshotRead {
  base: string;
  quote: string;
  rate: string;
  source?: string | null;
  observed_at?: string | null;
  captured_at: string;
  provider_id?: string | null;
  metadata: Record<string, string>;
}

export interface CustomsResolutionRead {
  status: string;
  reasons: string[];
}

export interface FxErrorRead {
  base: string;
  quote: string;
  reason: string;
}

export type LandedCostStatus = "complete" | "partial" | "unavailable";

export interface LandedCostEstimateRead {
  id: string;
  listing_id: string | null;
  listing_title?: string | null;
  product_id?: string | null;
  status: LandedCostStatus;
  display_currency: string;
  as_of: string;
  item_price: MoneyRead;
  known_subtotal?: MoneyRead | null;
  estimated_subtotal?: MoneyRead | null;
  exact_total?: MoneyRead | null;
  total?: MoneyRead | null;
  calculator_version: string;
  rounding_scale: number;
  rounding_mode: string;
  lines: CostLineRead[];
  missing: MissingRequirementRead[];
  fx_snapshots: FxSnapshotRead[];
  fx_errors: FxErrorRead[];
  rule_references: RuleReferenceRead[];
  customs_resolution: CustomsResolutionRead;
  created_at: string;
}

export interface LandedCostEstimateSummaryRead {
  id: string;
  listing_id: string | null;
  listing_title?: string | null;
  product_id?: string | null;
  status: LandedCostStatus;
  total?: MoneyRead | null;
  created_at: string;
}

export interface LandedCostEstimateListRead {
  items: LandedCostEstimateSummaryRead[];
  total_returned: number;
  skip: number;
  limit: number;
}

export interface LandedCostInsightCreate {
  estimate_id: string;
  target_listing_id: string;
}

export interface ComparabilityRead {
  status: string;
  reasons: string[];
  estimate_id: string;
  target_offer_key: string;
  owner_matches: boolean;
  listing_matches: boolean | null;
  product_matches: boolean | null;
  quantity_comparable: boolean | null;
  destination_comparable: boolean | null;
  import_regime_comparable: boolean | null;
  hs_code_comparable: boolean | null;
  origin_comparable: boolean | null;
  currency_supported: boolean;
  estimate_complete: boolean;
  estimate_fresh: boolean;
  fx_fresh: boolean;
  estimate_age: string | null;
  evaluated_at: string;
}

export interface InsightWarningRead {
  code: string;
  detail: string;
}

export interface LandedCostInsightRead {
  status: "available" | "unavailable";
  absence_reason: string | null;
  target_offer_key: string;
  listing_id: string;
  product_id: string;
  estimate_id: string | null;
  estimate_listing_id: string | null;
  estimate_product_id: string | null;
  comparability: ComparabilityRead | null;
  listing_price: MoneyRead;
  exact_total: MoneyRead | null;
  display_total: MoneyRead | null;
  display_currency: string;
  estimate_created_at: string | null;
  estimate_as_of: string | null;
  fx_snapshots: FxSnapshotRead[];
  rule_references: RuleReferenceRead[];
  difference_from_listing_price: MoneyRead | null;
  warnings: InsightWarningRead[];
}
