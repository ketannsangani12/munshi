import { apiClient, LOGIN_PATH } from "./apiClient";
import type { LoginPayload, LoginResponse, User } from "@/types/auth";
import { clearTokens, getRefreshToken, setTokens } from "@/utils/tokenStorage";

/** POST /api/auth/login/ — stores the returned token pair and returns the user. */
export async function login(payload: LoginPayload): Promise<User> {
  const { data } = await apiClient.post<LoginResponse>(LOGIN_PATH, payload);
  setTokens({ access: data.access, refresh: data.refresh });
  return data.user;
}

/** POST /api/auth/logout/ — blacklists the refresh token, then clears local storage. */
export async function logout(): Promise<void> {
  const refreshToken = getRefreshToken();
  try {
    if (refreshToken) {
      await apiClient.post("/auth/logout/", { refresh: refreshToken });
    }
  } finally {
    clearTokens();
  }
}

/** GET /api/auth/me/ */
export async function getCurrentUser(): Promise<User> {
  const { data } = await apiClient.get<User>("/auth/me/");
  return data;
}
