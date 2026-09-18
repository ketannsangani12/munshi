import type { TokenPair } from "@/types/auth";

const ACCESS_TOKEN_KEY = "munshi.access_token";
const REFRESH_TOKEN_KEY = "munshi.refresh_token";

/**
 * Thin wrapper around localStorage for JWT storage.
 *
 * Every call is wrapped in try/catch so private-browsing tabs or blocked
 * storage never crash the app — the user just behaves as if signed out.
 * (Trade-off: localStorage is readable by any script on the page. This is
 * an acceptable default for an internal business tool; revisit with
 * httpOnly cookies if that ever becomes a concern.)
 */
function safeGet(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function safeSet(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    /* storage unavailable — ignore */
  }
}

function safeRemove(key: string): void {
  try {
    window.localStorage.removeItem(key);
  } catch {
    /* storage unavailable — ignore */
  }
}

export const getAccessToken = (): string | null => safeGet(ACCESS_TOKEN_KEY);
export const getRefreshToken = (): string | null => safeGet(REFRESH_TOKEN_KEY);

export function setTokens(tokens: TokenPair): void {
  safeSet(ACCESS_TOKEN_KEY, tokens.access);
  safeSet(REFRESH_TOKEN_KEY, tokens.refresh);
}

export function clearTokens(): void {
  safeRemove(ACCESS_TOKEN_KEY);
  safeRemove(REFRESH_TOKEN_KEY);
}

export function hasStoredSession(): boolean {
  return Boolean(getAccessToken());
}
