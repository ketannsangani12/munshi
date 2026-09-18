import { createContext } from "react";

import type { LoginPayload, User } from "@/types/auth";

export interface AuthContextValue {
  user: User | null;
  isAuthenticated: boolean;
  /** True only while restoring an existing session on first load. */
  isLoading: boolean;
  login: (payload: LoginPayload) => Promise<void>;
  logout: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextValue | undefined>(undefined);

/** TanStack Query key for the current-user query, shared by AuthProvider and useAuth consumers. */
export const CURRENT_USER_QUERY_KEY = ["auth", "me"] as const;
