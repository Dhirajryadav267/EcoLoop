import { useQuery } from "@tanstack/react-query";
import { History, Loader2, X } from "lucide-react";
import { useEffect, useId, useState } from "react";
import { Link } from "react-router-dom";

import { FormAlert } from "@/components/forms";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/features/food/components";
import { ReputationTile, type ReviewSubject } from "@/features/reviews/Reviews";
import { HistoryCard, type HistoryEntry } from "@/pages/app/HistoryPage";
import { api, errorMessage } from "@/services/api";
import type { Role } from "@/types/auth";
import { cn } from "@/utils/cn";

type Kind = "all" | "food" | "ewaste";
const KINDS: [Kind, string][] = [["all", "All"], ["food", "Food"], ["ewaste", "E-waste"]];

function KindTabs({ value, onChange, label }: { value: Kind; onChange: (k: Kind) => void; label: string }) {
  return (
    <div role="tablist" aria-label={label} className="inline-flex rounded-lg border bg-card p-1">
      {KINDS.map(([k, text]) => (
        <button key={k} type="button" role="tab" aria-selected={value === k} onClick={() => onChange(k)}
          className={cn("rounded-md px-3 py-1 text-sm", value === k ? "bg-forest-800 text-white" : "text-muted-foreground hover:bg-muted")}>{text}</button>
      ))}
    </div>
  );
}

function useHistory(url: string, kind: Kind, extra: Record<string, unknown> = {}) {
  return useQuery({
    queryKey: ["admin", "history", url, kind, extra],
    queryFn: async () => (await api.get<{ items: HistoryEntry[] }>(url, { params: { ...(kind === "all" ? {} : { kind }), ...extra } })).data,
  });
}

/** Every donation and collection on the platform: who donated, received, collected or recycled it, and how each side rated it. */
export function AdminHistoryTab() {
  const [kind, setKind] = useState<Kind>("all");
  const [completed, setCompleted] = useState(false);
  const { data, isPending, error } = useHistory("/admin/history", kind, completed ? { completed: true } : {});
  return (
    <Card>
      <CardHeader>
        <CardTitle>History</CardTitle>
        <CardDescription>
          Every donation and e-waste collection, newest first: who donated or requested it, who received it, who collected it, when, and the rating each side gave.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex flex-wrap items-center gap-4">
          <KindTabs value={kind} onChange={setKind} label="Filter history" />
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={completed} onChange={(e) => setCompleted(e.target.checked)} className="size-4 accent-forest-700" />
            Completed only
          </label>
          {data && <span className="text-sm text-muted-foreground">{data.items.length} shown</span>}
        </div>
        {isPending && <p className="flex items-center gap-2 py-6 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>}
        {error && <FormAlert>{errorMessage(error)}</FormAlert>}
        {data && data.items.length === 0 && <EmptyState icon={History} title="Nothing here yet" />}
        <ul className="space-y-3">{data?.items.map((e) => <HistoryCard key={`${e.kind}-${e.id}`} e={e} viewer="admin" />)}</ul>
      </CardContent>
    </Card>
  );
}

export interface HistoryUser {
  id: string;
  name: string;
  email: string;
  roles: Role[];
  organizations?: { id: string; name: string; kind: string }[];
}

/** One person's ratings and everything they took part in (opened from the Users tab). */
export function UserHistoryDialog({ user, onClose }: { user: HistoryUser; onClose: () => void }) {
  const titleId = useId();
  const [kind, setKind] = useState<Kind>("all");
  const { data, isPending, error } = useHistory(`/admin/users/${user.id}/history`, kind);
  useEffect(() => {
    const esc = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", esc);
    return () => document.removeEventListener("keydown", esc);
  }, [onClose]);

  const subjects: (ReviewSubject & { label: string })[] = [
    ...(user.roles.includes("food_donor") ? [{ kind: "user" as const, id: user.id, context: "food" as const, label: "As a food donor" }] : []),
    ...(user.roles.includes("citizen") ? [{ kind: "user" as const, id: user.id, context: "ewaste" as const, label: "As an e-waste requester" }] : []),
    ...(user.organizations ?? []).filter((o) => o.kind === "ngo" || o.kind === "recycler")
      .map((o) => ({ kind: "organization" as const, id: o.id, label: `${o.name} (${o.kind === "ngo" ? "NGO" : "recycler"})` })),
  ];

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 sm:items-center sm:p-4" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-labelledby={titleId} onClick={(e) => e.stopPropagation()}
        className="max-h-[92vh] w-full overflow-y-auto rounded-t-2xl bg-background p-5 shadow-2xl sm:max-w-3xl sm:rounded-2xl">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="text-xs font-medium uppercase tracking-wider text-muted-foreground">History and ratings</p>
            <h2 id={titleId} className="font-display text-xl font-semibold text-forest-950">{user.name || user.email}</h2>
            {user.name && <p className="truncate text-sm text-muted-foreground">{user.email}</p>}
          </div>
          <button type="button" onClick={onClose} aria-label="Close history" className="rounded-md p-1.5 hover:bg-muted"><X className="size-5" /></button>
        </div>

        {subjects.length > 0 && (
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            {subjects.map((s) => <ReputationTile key={s.kind + s.id + (s.context ?? "")} subject={s} />)}
          </div>
        )}

        <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
          <KindTabs value={kind} onChange={setKind} label="Filter this person's history" />
          {data && <span className="text-sm text-muted-foreground">{data.items.length} item{data.items.length === 1 ? "" : "s"}</span>}
        </div>
        <div className="mt-3 space-y-3">
          {isPending && <p className="flex items-center gap-2 py-6 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>}
          {error && <FormAlert>{errorMessage(error)}</FormAlert>}
          {data && data.items.length === 0 && <EmptyState icon={History} title="No donations or collections yet" />}
          <ul className="space-y-3">{data?.items.map((e) => <HistoryCard key={`${e.kind}-${e.id}-${e.your_role}`} e={e} viewer="admin" />)}</ul>
        </div>
      </div>
    </div>
  );
}

const STATUS_TEXT = (s: string) => (s.charAt(0).toUpperCase() + s.slice(1)).replace(/_/g, " ");

/** Overview card: the latest donations and collections, with who was involved. */
export function RecentHistoryCard({ onSeeAll }: { onSeeAll: () => void }) {
  const { data, isPending, error } = useHistory("/admin/history", "all", { limit: 6 });
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <CardTitle className="flex items-center gap-2 text-base"><History className="size-4 text-forest-700" aria-hidden="true" /> Recent activity</CardTitle>
            <CardDescription>Latest donations and collections, and who handled them</CardDescription>
          </div>
          <button type="button" onClick={onSeeAll} className="text-sm font-medium text-primary hover:underline">See full history</button>
        </div>
      </CardHeader>
      <CardContent>
        {isPending && <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>}
        {error && <FormAlert>{errorMessage(error)}</FormAlert>}
        {data && data.items.length === 0 && <p className="text-sm text-muted-foreground">No donations or collections yet.</p>}
        <ul className="divide-y text-sm">
          {data?.items.map((e) => (
            <li key={`${e.kind}-${e.id}`} className="py-2.5">
              <div className="flex items-start justify-between gap-3">
                <Link to={e.link} className="min-w-0 truncate font-medium text-forest-950 hover:underline">{e.title}</Link>
                <span className={cn("shrink-0 rounded-full px-2 py-0.5 text-[11px]", e.completed ? "bg-forest-100 text-forest-800" : "bg-muted text-muted-foreground")}>
                  {STATUS_TEXT(e.status)}
                </span>
              </div>
              <p className="mt-0.5 truncate text-xs text-muted-foreground">
                {e.kind === "food" ? "Food" : "E-waste"} · {e.people.map((p) => `${p.label.replace(/ by$/, "")}: ${p.name}`).join(" · ")}
              </p>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
