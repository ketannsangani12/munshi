import { useQuery } from "@tanstack/react-query";

import { getKarigar, karigarKeys, listKarigarOptions } from "@/services/karigarService";
import type { KarigarOption } from "@/types/karigar";

export function useKarigar(id: number) {
  return useQuery({
    queryKey: karigarKeys.detail(id),
    queryFn: () => getKarigar(id),
    enabled: Number.isSafeInteger(id) && id > 0,
  });
}

function withOptionLabels(options: KarigarOption[]) {
  const nameCounts = new Map<string, number>();
  for (const { name } of options) {
    const key = name.toLowerCase();
    nameCounts.set(key, (nameCounts.get(key) ?? 0) + 1);
  }

  return options.map((option) => ({
    ...option,
    label:
      (nameCounts.get(option.name.toLowerCase()) ?? 0) > 1
        ? `${option.name} (ID ${option.id})`
        : option.name,
  }));
}

export function useKarigarOptions(enabled = true) {
  return useQuery({
    queryKey: karigarKeys.options(),
    queryFn: listKarigarOptions,
    select: withOptionLabels,
    enabled,
  });
}
