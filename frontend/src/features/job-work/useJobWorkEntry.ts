import { useQuery } from "@tanstack/react-query";

import { entryKeys, getJobWorkEntry } from "@/services/jobWorkEntryService";

export const entriesRoute = "/job-work/entries";

export function isEntryId(id: number) {
  return Number.isSafeInteger(id) && id > 0;
}

export function useJobWorkEntry(id: number) {
  return useQuery({
    queryKey: entryKeys.detail(id),
    queryFn: () => getJobWorkEntry(id),
    enabled: isEntryId(id),
  });
}
