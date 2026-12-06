import axios, { type AxiosError, type InternalAxiosRequestConfig } from "axios";

import type { ApiErrorBody } from "@/types/api";
import { API_BASE_URL } from "@/utils/env";
import { clearTokens, getAccessToken, getRefreshToken, setTokens } from "@/utils/tokenStorage";

export const LOGIN_PATH = "/auth/login/";
const REFRESH_PATH = "/auth/refresh/";

/**
 * Central Axios instance. Every feature service (authService, and later
 * partyService, itemService, ...) goes through this client instead of
 * calling axios directly, so auth headers, refresh and error handling stay
 * in one place.
 */
export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: { "Content-Type": "application/json" },
});

// A refresh call must never go through the interceptors below (it would
// recurse), so it gets its own bare instance.
const refreshClient = axios.create({ baseURL: API_BASE_URL });

let onSessionExpired: (() => void) | null = null;

/** Registered once by AuthProvider so the client can react to a failed refresh. */
export function setUnauthorizedHandler(handler: () => void): void {
  onSessionExpired = handler;
}

apiClient.interceptors.request.use((config) => {
  const token = getAccessToken();
  if (token && config.url !== LOGIN_PATH) {
    config.headers.set("Authorization", `Bearer ${token}`);
  }
  return config;
});

interface RetryableConfig extends InternalAxiosRequestConfig {
  _retried?: boolean;
}

let refreshPromise: Promise<string> | null = null;

async function refreshAccessToken(): Promise<string> {
  const refreshToken = getRefreshToken();
  if (!refreshToken) {
    throw new Error("No refresh token available.");
  }
  const { data } = await refreshClient.post<{ access: string; refresh?: string }>(REFRESH_PATH, {
    refresh: refreshToken,
  });
  setTokens({ access: data.access, refresh: data.refresh ?? refreshToken });
  return data.access;
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as RetryableConfig | undefined;
    const requestUrl = originalRequest?.url;
    const isCredentialRequest = requestUrl === LOGIN_PATH || requestUrl === REFRESH_PATH;
    const isAuthError = error.response?.status === 401;

    if (!isAuthError || !originalRequest || originalRequest._retried || isCredentialRequest) {
      return Promise.reject(error);
    }

    originalRequest._retried = true;

    try {
      refreshPromise ??= refreshAccessToken().finally(() => {
        refreshPromise = null;
      });
      const accessToken = await refreshPromise;
      originalRequest.headers.set("Authorization", `Bearer ${accessToken}`);
      return apiClient(originalRequest);
    } catch (refreshError) {
      clearTokens();
      onSessionExpired?.();
      return Promise.reject(refreshError);
    }
  },
);

/** Normalizes any error thrown by apiClient into the API's error envelope. */
export function toApiError(error: unknown): ApiErrorBody["error"] {
  if (axios.isAxiosError<ApiErrorBody>(error)) {
    if (error.response?.data?.error) {
      return error.response.data.error;
    }
    if (!error.response) {
      return {
        code: "network_error",
        message: "Unable to reach the server. Check your connection and try again.",
        details: null,
      };
    }
  }
  return {
    code: "unknown_error",
    message: "Something went wrong. Please try again.",
    details: null,
  };
}
