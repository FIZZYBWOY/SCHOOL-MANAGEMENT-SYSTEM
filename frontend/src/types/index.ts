/**
 * Shared TypeScript types for the SMS frontend.
 * Mirrors backend schemas from app/schemas/auth.py and related modules.
 */

/** User roles matching backend Role.name values */
export type UserRole =
  | 'super_admin'
  | 'director'
  | 'headteacher'
  | 'bursar'
  | 'teacher'
  | 'parent'
  | 'student';

/** Current authenticated user info (matches UserMeResponse) */
export interface UserMeResponse {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  tenant_id: string;
  tenant_name: string;
  is_active: boolean;
}

/** Login request payload (matches LoginRequest) */
export interface LoginRequest {
  email: string;
  password: string;
}

/** Login response (matches LoginResponse) */
export interface LoginResponse {
  access_token: string;
  refresh_token: string;
  token_type: 'bearer';
  user: UserMeResponse;
}

/** Refresh token request (matches RefreshTokenRequest) */
export interface RefreshTokenRequest {
  refresh_token: string;
}

/** Token response (matches TokenResponse) */
export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: 'bearer';
}

/** Standardized API error response */
export interface ApiError {
  status: number;
  detail: string;
  /** Optional field-level validation errors */
  errors?: Record<string, string[]>;
}

/** Health check response */
export interface HealthResponse {
  status: 'healthy' | 'degraded' | 'unhealthy';
  timestamp: string;
  version: string;
  services: Record<string, 'healthy' | 'unhealthy'>;
}

/** Generic API response wrapper for list endpoints */
export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}