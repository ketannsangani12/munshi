import { Navigate, Outlet } from "react-router";

import { FullPageLoadingState } from "@/components/common/LoadingState";
import { useAuth } from "@/features/auth/useAuth";

/** Wraps routes only a signed-out visitor should see (e.g. /login). */
export function PublicRoute() {
  const { isAuthenticated, isLoading } = useAuth();

  if (isLoading) {
    return <FullPageLoadingState />;
  }

  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />;
  }

  return <Outlet />;
}
