import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Bell, CheckCheck, Cpu, History, Loader2, MessageSquareQuote, ShieldCheck, Star, Truck, UtensilsCrossed } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { FormAlert } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/features/auth/AuthProvider";
import { EmptyState } from "@/features/food/components";
import { relative } from "@/features/food/labels";
import { api, errorMessage } from "@/services/api";
import { cn } from "@/utils/cn";

export interface AppNotification {
  id: string;
  kind: string;
  title: string;
  body: string | null;
  link: string | null;
  created_at: string;
  read: boolean;
}

const KEY = ["notifications"] as const;

export type Category = "all" | "activity" | "reviews" | "account";
const CATEGORIES: { key: Category; label: string }[] = [
  { key: "all", label: "All" },
  { key: "activity", label: "Activity" },
  { key: "reviews", label: "Reviews" },
  { key: "account", label: "Account" },
];

/** Icon and tint per kind of notification, so reviews and activity stand out at a glance. */
function kindStyle(kind: string): { icon: typeof Bell; cls: string } {
  if (kind === "review.request") return { icon: Star, cls: "bg-amber-100 text-amber-800" };
  if (kind.startsWith("review.")) return { icon: MessageSquareQuote, cls: "bg-amber-100 text-amber-800" };
  if (kind.includes("pickup") || kind.includes("picked_up")) return { icon: Truck, cls: "bg-forest-100 text-forest-800" };
  if (kind.startsWith("food.")) return { icon: UtensilsCrossed, cls: "bg-forest-100 text-forest-800" };
  if (kind.startsWith("ewaste.")) return { icon: Cpu, cls: "bg-orange-100 text-orange-800" };
  return { icon: ShieldCheck, cls: "bg-muted text-muted-foreground" };
}

function useNotifications(enabled: boolean, limit = 30, category: Category = "all") {
  return useQuery({
    queryKey: [...KEY, limit, category],
    queryFn: async () => (await api.get<NotificationList>("/notifications", { params: category === "all" ? { limit } : { limit, category } })).data,
    enabled,
    refetchInterval: 8_000, // a new notification refreshes everything on screen
    refetchIntervalInBackground: false,
  });
}

type NotificationList = { items: AppNotification[]; unread: number };

/** Marks one (id) or all (null) notifications read. The badge and list update
 * immediately; the server's own count is applied when it replies, and the
 * lists are refetched afterwards to stay in step. */
function useMarkRead() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: string | null) =>
      (await api.post<{ unread: number }>(id ? `/notifications/${id}/read` : "/notifications/read-all")).data,
    onMutate: async (id) => {
      await qc.cancelQueries({ queryKey: KEY });
      const previous = qc.getQueriesData<NotificationList>({ queryKey: KEY });
      qc.setQueriesData<NotificationList>({ queryKey: KEY }, (old) => {
        if (!old) return old;
        if (id === null) return { unread: 0, items: old.items.map((n) => ({ ...n, read: true })) };
        const target = old.items.find((n) => n.id === id);
        return {
          unread: target && !target.read ? Math.max(0, old.unread - 1) : old.unread,
          items: old.items.map((n) => (n.id === id ? { ...n, read: true } : n)),
        };
      });
      return { previous };
    },
    onError: (_err, _id, ctx) => ctx?.previous.forEach(([key, data]) => qc.setQueryData(key, data)),
    onSuccess: (data) => {
      if (typeof data?.unread === "number") {
        qc.setQueriesData<NotificationList>({ queryKey: KEY }, (old) => (old ? { ...old, unread: data.unread } : old));
      }
    },
    onSettled: () => qc.invalidateQueries({ queryKey: KEY }),
  });
}

function KindIcon({ kind }: { kind: string }) {
  const { icon: Icon, cls } = kindStyle(kind);
  return <span className={cn("mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-full", cls)}><Icon className="size-4" aria-hidden="true" /></span>;
}

function Item({ n, onOpen }: { n: AppNotification; onOpen: (n: AppNotification) => void }) {
  return (
    <button type="button" onClick={() => onOpen(n)}
      className={cn("block w-full px-4 py-3 text-left hover:bg-muted", !n.read && "bg-forest-50/70")}>
      <span className="flex items-start gap-3">
        <KindIcon kind={n.kind} />
        <span className="min-w-0 flex-1">
          <span className="flex items-start gap-2">
            <span className="block min-w-0 flex-1 text-sm font-medium">{n.title}</span>
            {!n.read && <span className="mt-1.5 size-2 shrink-0 rounded-full bg-forest-700" aria-label="Unread" />}
          </span>
          {n.body && <span className="mt-0.5 block text-sm text-muted-foreground">{n.body}</span>}
          <span className="mt-0.5 flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
            {relative(n.created_at)}
            {n.kind === "review.request" && <span className="font-medium text-primary">Rate now →</span>}
          </span>
        </span>
      </span>
    </button>
  );
}

/** Header bell with unread count and a dropdown of recent notifications. */
export function NotificationBell() {
  const { user } = useAuth();
  const enabled = Boolean(user?.onboarding_completed && !user.must_change_password);
  const { data } = useNotifications(enabled, 8);
  const mark = useMarkRead();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  // Live sync: every action on EcoLoop notifies the other side, so a new
  // notification means something changed; refresh what's on screen.
  const qc = useQueryClient();
  const newest = data?.items[0]?.id;
  const seen = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (newest === undefined) return;
    if (seen.current !== undefined && seen.current !== newest) {
      void qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "notifications" });
    }
    seen.current = newest;
  }, [newest, qc]);

  if (!enabled) return null;
  const unread = data?.unread ?? 0;
  const openItem = (n: AppNotification) => {
    if (!n.read) mark.mutate(n.id);
    setOpen(false);
    if (n.link) navigate(n.link);
  };

  return (
    <div className="relative" ref={ref}>
      <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open} aria-haspopup="true"
        aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"} className="relative rounded-md p-2 hover:bg-muted">
        <Bell className="size-5" aria-hidden="true" />
        {unread > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex min-w-5 items-center justify-center rounded-full bg-red-600 px-1 text-[11px] font-semibold text-white">
            {unread > 99 ? "99+" : unread}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 z-50 mt-2 w-[min(22rem,calc(100vw-2rem))] overflow-hidden rounded-xl border bg-card shadow-xl">
          <div className="flex items-center justify-between border-b px-4 py-2.5">
            <p className="font-medium">Notifications</p>
            {unread > 0 && (
              <button type="button" className="text-xs text-primary hover:underline" onClick={() => mark.mutate(null)}>Mark all read</button>
            )}
          </div>
          <div className="max-h-96 divide-y overflow-y-auto">
            {data?.items.length === 0 && <p className="px-4 py-6 text-center text-sm text-muted-foreground">You're all caught up.</p>}
            {data?.items.map((n) => <Item key={n.id} n={n} onOpen={openItem} />)}
          </div>
          <div className="grid grid-cols-3 divide-x border-t text-center text-sm">
            <Link to="/notifications" onClick={() => setOpen(false)} className="px-2 py-2.5 text-primary hover:bg-muted">See all</Link>
            <Link to="/history" onClick={() => setOpen(false)} className="px-2 py-2.5 text-primary hover:bg-muted">History</Link>
            <Link to="/reviews" onClick={() => setOpen(false)} className="px-2 py-2.5 text-primary hover:bg-muted">Reviews</Link>
          </div>
        </div>
      )}
    </div>
  );
}

export function NotificationsPage() {
  const [category, setCategory] = useState<Category>("all");
  const { data, isPending, error } = useNotifications(true, 100, category);
  const all = useNotifications(true, 30);
  const toRate = useQuery({
    queryKey: ["history", "to-rate"],
    queryFn: async () => (await api.get<{ items: { can_rate: boolean }[] }>("/history", { params: { limit: 200 } })).data.items.filter((e) => e.can_rate),
  });
  const mark = useMarkRead();
  const navigate = useNavigate();
  const unread = all.data?.unread ?? data?.unread ?? 0;
  const pending = toRate.data?.length ?? 0;
  return (
    <div className="mx-auto max-w-3xl space-y-6 px-4 py-8 sm:px-6 sm:py-10">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl font-semibold tracking-tight text-forest-950">Notifications</h1>
          <p className="mt-1 text-muted-foreground">Updates about your donations, collections, pickups, reviews and account.</p>
        </div>
        {unread > 0 && (
          <Button variant="outline" onClick={() => mark.mutate(null)} disabled={mark.isPending}><CheckCheck aria-hidden="true" /> Mark all read</Button>
        )}
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <Link to="/history" className="group flex items-center gap-3 rounded-xl border bg-card p-4 hover:border-forest-300">
          <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-forest-100 text-forest-800"><History className="size-5" aria-hidden="true" /></span>
          <span className="min-w-0 flex-1">
            <span className="block font-medium">Your history</span>
            <span className="block text-sm text-muted-foreground">Who donated, received and collected</span>
          </span>
          <ArrowRight className="size-4 text-muted-foreground group-hover:text-forest-800" aria-hidden="true" />
        </Link>
        <Link to="/reviews" className={cn("group flex items-center gap-3 rounded-xl border p-4", pending > 0 ? "border-amber-200 bg-amber-50/70 hover:border-amber-300" : "bg-card hover:border-forest-300")}>
          <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-amber-100 text-amber-800"><Star className="size-5" aria-hidden="true" /></span>
          <span className="min-w-0 flex-1">
            <span className="block font-medium">Your reviews</span>
            <span className="block text-sm text-muted-foreground">{pending > 0 ? `${pending} waiting for your rating` : "Ratings and reviews about you"}</span>
          </span>
          <ArrowRight className="size-4 text-muted-foreground group-hover:text-forest-800" aria-hidden="true" />
        </Link>
      </div>

      <div role="tablist" aria-label="Filter notifications" className="flex max-w-full gap-1 overflow-x-auto rounded-lg border bg-card p-1 [scrollbar-width:none] sm:inline-flex">
        {CATEGORIES.map((c) => (
          <button key={c.key} type="button" role="tab" aria-selected={category === c.key} onClick={() => setCategory(c.key)}
            className={cn("shrink-0 rounded-md px-3 py-1.5 text-sm", category === c.key ? "bg-forest-800 text-white" : "text-muted-foreground hover:bg-muted")}>
            {c.label}
          </button>
        ))}
      </div>

      {isPending && <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>}
      {error && <FormAlert>{errorMessage(error)}</FormAlert>}
      {data?.items.length === 0 && (
        <EmptyState icon={Bell} title={category === "all" ? "No notifications yet" : "Nothing here yet"}>
          {category === "reviews" ? "You'll be asked to rate the other side when a donation or collection completes, and told when someone rates you." : "You'll see updates here as things happen."}
        </EmptyState>
      )}
      {data && data.items.length > 0 && (
        <div className="divide-y overflow-hidden rounded-lg border bg-card">
          {data.items.map((n) => (
            <Item key={n.id} n={n} onOpen={(item) => { if (!item.read) mark.mutate(item.id); if (item.link) navigate(item.link); }} />
          ))}
        </div>
      )}
    </div>
  );
}
