import { QueryClient } from "@tanstack/react-query";

/**
 * Single TanStack Query client for the app. Sensible defaults for an
 * internal business tool: don't hammer the API on every window focus, but
 * do retry once on transient network blips.
 */
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60 * 1000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
    mutations: {
      retry: 0,
    },
  },
});
