import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { Category, Donation, DonationList, FoodSummary, Match, VolunteerCandidate } from "@/features/food/types";
import { api } from "@/services/api";

export const foodKeys = {
  all: ["food"] as const,
  donation: (id: string) => ["food", "donation", id] as const,
};

export function useCategories() {
  return useQuery({
    queryKey: ["food", "categories"],
    queryFn: async () => (await api.get<Category[]>("/food/categories")).data,
    staleTime: 60 * 60_000,
  });
}

export function useDonation(id: string) {
  return useQuery({
    queryKey: foodKeys.donation(id),
    queryFn: async () => (await api.get<Donation>(`/food/donations/${id}`)).data,
    enabled: Boolean(id),
    refetchInterval: 15_000, // the other side's actions show up without a reload
  });
}

export function useMyDonations() {
  return useQuery({
    queryKey: ["food", "mine"],
    queryFn: async () => (await api.get<DonationList>("/food/donations/mine")).data,
  });
}

export function useMatches(id: string, enabled: boolean) {
  return useQuery({
    queryKey: ["food", "matches", id],
    queryFn: async () => (await api.get<Match[]>(`/food/donations/${id}/matches`)).data,
    enabled,
  });
}

export function useVolunteers(id: string, enabled: boolean) {
  return useQuery({
    queryKey: ["food", "volunteers", id],
    queryFn: async () => (await api.get<VolunteerCandidate[]>(`/food/donations/${id}/volunteers`)).data,
    enabled,
  });
}

export function useFoodSummary(scope: "platform" | "mine") {
  return useQuery({
    queryKey: ["food", "summary", scope],
    queryFn: async () =>
      (await api.get<FoodSummary>(scope === "mine" ? "/food/impact/mine" : "/analytics/food/summary")).data,
  });
}

/** POST an action that returns the updated donation, then refresh caches. */
export function useDonationAction(donationId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ path, body }: { path: string; body?: unknown }) => (await api.post<Donation>(path, body ?? {})).data,
    onSuccess: (data) => {
      qc.setQueryData(foodKeys.donation(donationId), data);
      void qc.invalidateQueries({ queryKey: foodKeys.all, predicate: (q) => q.queryKey[1] !== "donation" });
      void qc.invalidateQueries({ queryKey: ["feed"] });
    },
  });
}
