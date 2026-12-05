import { useQuery } from "@tanstack/react-query";

import { api } from "@/services/api";
import type { Liveness, ServicesHealth } from "@/types/health";

export function useLiveness() {
  return useQuery({
    queryKey: ["health", "liveness"],
    queryFn: async () => (await api.get<Liveness>("/health")).data,
  });
}

export function useServicesHealth() {
  return useQuery({
    queryKey: ["health", "services"],
    queryFn: async () => (await api.get<ServicesHealth>("/health/services")).data,
  });
}
