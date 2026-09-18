import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";

import { setUnauthorizedHandler } from "@/services/apiClient";
import * as authService from "@/services/authService";
import type { LoginPayload } from "@/types/auth";
import { hasStoredSession } from "@/utils/tokenStorage";

import { AuthContext, CURRENT_USER_QUERY_KEY, type AuthContextValue } from "./auth-context";

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  // Captured once: whether a session existed when the app booted. Used only
  // to decide if we owe the user a "restoring session" loading state.
  const [hadSessionOnLoad] = useState(hasStoredSession);

  const meQuery = useQuery({
    queryKey: CURRENT_USER_QUERY_KEY,
    queryFn: authService.getCurrentUser,
    enabled: hadSessionOnLoad,
    retry: false,
    staleTime: 5 * 60 * 1000,
  });

  const forceSignOut = useCallback(() => {
    queryClient.setQueryData(CURRENT_USER_QUERY_KEY, null);
    queryClient.clear();
    navigate("/login", { replace: true });
  }, [navigate, queryClient]);

  // Wire the API client's 401-after-refresh-failure path to app-level sign-out.
  useEffect(() => {
    setUnauthorizedHandler(forceSignOut);
  }, [forceSignOut]);

  const loginMutation = useMutation({
    mutationFn: authService.login,
    onSuccess: (user) => {
      queryClient.setQueryData(CURRENT_USER_QUERY_KEY, user);
    },
  });

  const logoutMutation = useMutation({
    mutationFn: authService.logout,
    onSettled: () => {
      queryClient.setQueryData(CURRENT_USER_QUERY_KEY, null);
      queryClient.clear();
      navigate("/login", { replace: true });
    },
  });

  const login = useCallback(
    async (payload: LoginPayload) => {
      await loginMutation.mutateAsync(payload);
    },
    [loginMutation],
  );

  const logout = useCallback(async () => {
    await logoutMutation.mutateAsync();
  }, [logoutMutation]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user: meQuery.data ?? null,
      isAuthenticated: Boolean(meQuery.data),
      isLoading: hadSessionOnLoad && meQuery.isPending,
      login,
      logout,
    }),
    [meQuery.data, meQuery.isPending, hadSessionOnLoad, login, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
