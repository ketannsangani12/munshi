import { useQuery } from "@tanstack/react-query";

import { listUnits } from "@/services/unitService";

export function useUnitsForSelect(includeInactive = false) {
  return useQuery({
    queryKey: ["units", "select", includeInactive],
    queryFn: () => listUnits({ is_active: includeInactive ? undefined : true, page_size: 200 }),
    staleTime: 60_000,
  });
}
