import { useQuery } from "@tanstack/react-query";

import { api } from "@/services/api";
import type { Option, Options } from "@/types/auth";

/** Category and option lists, served by the API (single source of truth). */
export function useOptions() {
  return useQuery({
    queryKey: ["meta", "options"],
    queryFn: async () => (await api.get<Options>("/meta/options")).data,
    staleTime: 60 * 60_000,
  });
}

export function labelFor(options: Option[] | undefined, value: string | null | undefined): string {
  if (!value) return "";
  return options?.find((o) => o.value === value)?.label ?? value;
}
