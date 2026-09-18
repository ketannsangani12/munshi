import { Navigate, Outlet, useLocation } from "react-router";

import { FullPageLoadingState } from "@/components/common/LoadingState";
import { useAuth } from "@/features/auth/useAuth";

/** Wraps authenticated-only routes. Redirects to /login, preserving where the user came from. */
export function ProtectedRoute() {
  const { isAuthenticated, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return <FullPageLoadingState label="Restoring your session..." />;
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return <Outlet />;
}
