import { useQuery } from "@tanstack/react-query";
import { Info } from "lucide-react";

import { api } from "@/services/api";

interface Guide {
  category: string;
  why_recycle: string;
  before_pickup: string[];
  general: string[];
  note: string;
}

/** Curated (not AI-generated) preparation guidance for a category. */
export function EwasteGuide({ slug }: { slug: string }) {
  const { data } = useQuery({
    queryKey: ["ewaste", "guide", slug],
    queryFn: async () => (await api.get<Guide>(`/ewaste/guide/${slug}`)).data,
    enabled: Boolean(slug),
    staleTime: Infinity,
  });
  if (!data) return null;
  return (
    <details className="rounded-md border bg-muted/40 p-3 text-sm">
      <summary className="flex cursor-pointer items-center gap-1.5 font-medium">
        <Info className="size-4 text-forest-700" aria-hidden="true" /> How to prepare this item
      </summary>
      <p className="mt-2 text-muted-foreground">{data.why_recycle}</p>
      <ul className="mt-2 list-inside list-disc space-y-0.5">
        {[...data.before_pickup, ...data.general].map((s) => <li key={s}>{s}</li>)}
      </ul>
      <p className="mt-2 text-xs text-muted-foreground">{data.note}</p>
    </details>
  );
}
