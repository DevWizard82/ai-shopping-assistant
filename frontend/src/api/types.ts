export interface HealthResponse {
  status: string;
  service: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: 'bearer';
}

export interface ForgotPasswordRequest {
  email: string;
}

export interface ForgotPasswordResponse {
  message: string;
  expires_in_minutes: number;
  delivery: 'smtp' | 'log';
  dev_reset_url: string | null;
}

export interface ResetPasswordRequest {
  token: string;
  new_password: string;
}

export interface ResetPasswordResponse {
  message: string;
}

export type UserRole = 'user' | 'admin';

export interface UserCreate {
  email: string;
  password: string;
  full_name?: string | null;
  role?: UserRole;
}

export interface UserUpdate {
  email?: string | null;
  full_name?: string | null;
}

export interface UserRead {
  id: string;
  email: string;
  full_name: string | null;
  role: UserRole;
  is_active: boolean;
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
  product_id: string;
  retailer_id: string;
  external_id: string | null;
  title: string;
  url: string;
  price: string;
  currency: string;
  seller_name: string | null;
  availability: string;
  condition: string;
  last_checked_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface PriceHistoryCreate {
  listing_id: string;
  price: string;
  currency: string;
}

export interface PriceHistoryRead {
  id: string;
  listing_id: string;
  price: string;
  currency: string;
  recorded_at: string;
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
