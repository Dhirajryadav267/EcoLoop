import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Building2,
  ClipboardList,
  Clock,
  Cpu,
  Loader2,
  MapPin,
  PlusCircle,
  Recycle,
  RefreshCw,
  Search,
  ShieldCheck,
  Truck,
  UtensilsCrossed,
  X,
} from "lucide-react";
import { lazy, Suspense, useEffect, useMemo, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";

import { FormAlert } from "@/components/forms";
import type { MapPoint, MapTone } from "@/components/MapView";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/features/auth/AuthProvider";
import { useEwasteSummary } from "@/features/ewaste/types";
import { useFoodSummary } from "@/features/food/api";
import { relative } from "@/features/food/labels";
import { VerificationBadge } from "@/features/onboarding/VerificationBadge";
import { RecentHistoryPanel, ReviewsPanel } from "@/features/history/DashboardCards";
import { RatingBadge } from "@/features/reviews/Reviews";
import { ConfirmEmailBanner } from "@/pages/auth/VerifyEmailPage";
import { api, errorCode, errorMessage } from "@/services/api";
import type { Me } from "@/types/auth";
import { cn } from "@/utils/cn";

const MapView = lazy(() => import("@/components/MapView").then((m) => ({ default: m.MapView })));

interface FeedItem {
  kind: "food" | "ewaste" | "ngo" | "recycler";
  id: string;
  title: string;
  subtitle: string;
  image_url: string | null;
  latitude: number;
  longitude: number;
  approximate: boolean;
  distance_km: number | null;
  status: string | null;
  link: string | null;
  mine: boolean;
  created_at: string | null;
  deadline: string | null;
  author?: string | null;
  rating?: number | null;
  rating_count?: number;
}

type Filter = "both" | "food" | "ewaste";
const KIND_META: Record<FeedItem["kind"], { label: string; tone: MapTone; icon: typeof Cpu; chip: string }> = {
  food: { label: "Food", tone: "food", icon: UtensilsCrossed, chip: "bg-forest-100 text-forest-800" },
  ewaste: { label: "E-waste", tone: "ewaste", icon: Cpu, chip: "bg-orange-100 text-orange-900" },
  ngo: { label: "NGO", tone: "ngo", icon: Building2, chip: "bg-blue-100 text-blue-900" },
  recycler: { label: "Recycler", tone: "recycler", icon: Recycle, chip: "bg-violet-100 text-violet-900" },
};

function greeting(): string {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

// --- Quick actions ------------------------------------------------------------------------
function QuickActions({ user }: { user: Me }) {
  const has = (r: string) => user.roles.includes(r as never);
  const actions: { to: string; title: string; text: string; icon: typeof Cpu; tone: string }[] = [];
  if (has("food_donor")) actions.push({ to: "/food/donations/new", title: "Donate surplus food", text: "List it in a minute, with a photo", icon: UtensilsCrossed, tone: "from-forest-700 to-forest-900 text-white" });
  if (has("citizen")) actions.push({ to: "/ewaste/requests/new", title: "Recycle electronics", text: "Photo, confirm, choose a recycler", icon: Recycle, tone: "from-orange-500 to-orange-700 text-white" });
  if (has("ngo")) actions.push({ to: "/food/discover", title: "Find food near you", text: "Browse and request donations", icon: Search, tone: "from-blue-600 to-blue-800 text-white" });
  if (has("recycler")) actions.push({ to: "/ewaste/recycler", title: "Collection requests", text: "Accept and schedule pickups", icon: ClipboardList, tone: "from-violet-600 to-violet-800 text-white" });
  if (has("volunteer")) actions.push({ to: "/pickups", title: "My pickups", text: "Collect and deliver donations", icon: Truck, tone: "from-lime-500 to-lime-700 text-forest-950" });
  if (has("admin")) actions.push({ to: "/admin", title: "Administration", text: "Overview, users and verification", icon: ShieldCheck, tone: "from-stone-700 to-stone-900 text-white" });
  if (!actions.length) return null;
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      {actions.map((a) => (
        <Link key={a.to} to={a.to} className={cn("group relative overflow-hidden rounded-2xl bg-gradient-to-br p-5 shadow-sm transition-transform hover:-translate-y-0.5", a.tone)}>
          <a.icon className="absolute -right-3 -top-3 size-24 opacity-15" aria-hidden="true" />
          <a.icon className="size-6" aria-hidden="true" />
          <p className="mt-6 text-lg font-semibold">{a.title}</p>
          <p className="text-sm opacity-85">{a.text}</p>
          <ArrowRight className="absolute bottom-5 right-5 size-5 transition-transform group-hover:translate-x-1" aria-hidden="true" />
        </Link>
      ))}
    </div>
  );
}

// --- Needs attention ------------------------------------------------------------------------
function useAttention(user: Me) {
  const has = (r: string) => user.roles.includes(r as never);
  const donor = useQuery({ queryKey: ["food", "mine"], enabled: has("food_donor"),
    queryFn: async () => (await api.get<{ items: { id: string; title: string; status: string; requests: { status: string }[] | null }[] }>("/food/donations/mine")).data });
  const citizen = useQuery({ queryKey: ["ewaste", "mine"], enabled: has("citizen"),
    queryFn: async () => (await api.get<{ items: { id: string; status: string }[] }>("/ewaste/requests/mine")).data });
  const recycler = useQuery({ queryKey: ["ewaste", "recycler"], enabled: has("recycler") && user.organizations.some((o) => o.kind === "recycler" && o.verification_status === "verified"),
    queryFn: async () => (await api.get<{ items: { id: string; status: string }[] }>("/ewaste/recycler/requests")).data });
  const pickups = useQuery({ queryKey: ["food", "pickups"], enabled: has("volunteer") || has("ngo"),
    queryFn: async () => (await api.get<{ items: { id: string; title: string; status: string }[] }>("/food/pickups/mine")).data });

  const tasks: { to: string; text: string; icon: typeof Cpu }[] = [];
  donor.data?.items.forEach((d) => {
    const n = d.requests?.filter((r) => r.status === "pending").length ?? 0;
    if (n) tasks.push({ to: `/food/donations/${d.id}`, text: `${n} NGO request${n > 1 ? "s" : ""} waiting on “${d.title}”`, icon: UtensilsCrossed });
  });
  citizen.data?.items.forEach((r) => {
    if (r.status === "user_confirmed" || r.status === "rejected") tasks.push({ to: `/ewaste/requests/${r.id}`, text: "Choose a recycler for your collection request", icon: Recycle });
  });
  recycler.data?.items.forEach((r) => {
    if (r.status === "matched") tasks.push({ to: `/ewaste/requests/${r.id}`, text: "New collection request to accept or decline", icon: ClipboardList });
    if (r.status === "accepted") tasks.push({ to: `/ewaste/requests/${r.id}`, text: "Schedule the pickup for an accepted request", icon: Clock });
  });
  pickups.data?.items.forEach((d) => {
    if (d.status === "pickup_assigned" || d.status === "picked_up") tasks.push({ to: `/food/donations/${d.id}`, text: `Pickup: “${d.title}”`, icon: Truck });
  });
  for (const o of user.organizations) {
    if (o.verification_status !== "verified" && o.kind !== "food_business") {
      tasks.push({ to: "/account", text: `${o.name} is ${o.verification_status === "pending" ? "waiting for verification" : "not approved yet; check the note"}`, icon: ShieldCheck });
    }
  }
  return tasks;
}

// --- Live near you -----------------------------------------------------------------------------
function CardShell({ link, onPreview, label, children }: { link: string | null; onPreview: () => void; label: string; children: ReactNode }) {
  const cls = "group block w-full overflow-hidden rounded-xl border bg-background text-left transition-shadow hover:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
  return link ? <Link to={link} className={cls}>{children}</Link> : (
    <button type="button" className={cls} onClick={onPreview} aria-label={`Preview: ${label}`}>{children}</button>
  );
}

/** Read-only look at a post the viewer isn't part of (approximate area, no contacts). */
function PostPreview({ item, onClose }: { item: FeedItem; onClose: () => void }) {
  const { user } = useAuth();
  useEffect(() => {
    const esc = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", esc);
    return () => document.removeEventListener("keydown", esc);
  }, [onClose]);
  const meta = KIND_META[item.kind];
  const isRecycler = user?.roles.includes("recycler");
  return (
    <div className="fixed inset-0 z-[60] flex items-end justify-center bg-black/50 p-0 sm:items-center sm:p-4" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-labelledby="preview-title" onClick={(e) => e.stopPropagation()}
        className="max-h-[92vh] w-full overflow-y-auto rounded-t-2xl bg-card shadow-2xl sm:max-w-lg sm:rounded-2xl">
        <div className="relative aspect-[16/10] bg-muted">
          {item.image_url ? <img src={item.image_url} alt={item.title} className="size-full object-cover" /> : (
            <div className="flex size-full items-center justify-center bg-gradient-to-br from-orange-50 to-amber-100"><meta.icon className="size-14 text-forest-800/40" aria-hidden="true" /></div>
          )}
          <span className={cn("absolute left-3 top-3 rounded-full px-2.5 py-0.5 text-xs font-semibold", meta.chip)}>{meta.label}</span>
          <button type="button" onClick={onClose} aria-label="Close" className="absolute right-3 top-3 rounded-full bg-black/60 p-1.5 text-white hover:bg-black/80"><X className="size-4" /></button>
        </div>
        <div className="space-y-3 p-5">
          <div>
            <h3 id="preview-title" className="font-display text-xl font-semibold text-forest-950">{item.title}</h3>
            <p className="text-sm text-muted-foreground">{item.subtitle}</p>
          </div>
          <dl className="grid grid-cols-2 gap-3 text-sm">
            {item.author && <div><dt className="text-xs text-muted-foreground">Posted by</dt><dd className="font-medium">{item.author}</dd></div>}
            {item.created_at && <div><dt className="text-xs text-muted-foreground">Posted</dt><dd className="font-medium">{relative(item.created_at)}</dd></div>}
            {item.distance_km != null && <div><dt className="text-xs text-muted-foreground">Distance</dt><dd className="font-medium">about {item.distance_km} km</dd></div>}
            {item.status && <div><dt className="text-xs text-muted-foreground">Status</dt><dd className="font-medium capitalize">{item.status.replace(/_/g, " ")}</dd></div>}
          </dl>
          <p className="flex items-start gap-1.5 rounded-lg bg-muted/60 p-3 text-xs text-muted-foreground">
            <ShieldCheck className="mt-px size-3.5 shrink-0" aria-hidden="true" />
            The map shows an approximate area. The exact address and contact details are shared only with the recycler handling this collection.
          </p>
          <div className="flex flex-wrap gap-2">
            {isRecycler ? (
              <Button asChild><Link to="/ewaste/recycler">Open collection requests</Link></Button>
            ) : item.kind === "ewaste" && user?.roles.includes("citizen") ? (
              <Button asChild><Link to="/ewaste/requests/new">Recycle your own e-waste</Link></Button>
            ) : null}
            <Button variant="outline" onClick={onClose}>Close</Button>
          </div>
        </div>
      </div>
    </div>
  );
}

function LiveNearYou() {
  const [filter, setFilter] = useState<Filter>("both");
  const [showPartners, setShowPartners] = useState(true);
  const [radius, setRadius] = useState<number>(25); // 0 = everywhere
  const [preview, setPreview] = useState<FeedItem | null>(null);
  const { data, isPending, error, refetch, isFetching, dataUpdatedAt } = useQuery({
    queryKey: ["feed", radius],
    queryFn: async () => (await api.get<{ origin: [number, number]; items: FeedItem[] }>("/feed/nearby", {
      params: radius ? { radius_km: radius } : { everywhere: true }, paramsSerializer: { indexes: null },
    })).data,
    staleTime: 0, // always reload on open, so a post made a moment ago shows up
    refetchInterval: 15_000,
    refetchOnWindowFocus: true,
  });

  const items = useMemo(() => (data?.items ?? []).filter((i) => {
    if (i.kind === "ngo" || i.kind === "recycler") return showPartners && (filter === "both" || (filter === "food" ? i.kind === "ngo" : i.kind === "recycler"));
    return filter === "both" || i.kind === filter;
  }), [data, filter, showPartners]);
  const listed = items.filter((i) => i.kind === "food" || i.kind === "ewaste");
  const points: MapPoint[] = items.map((i) => ({
    id: `${i.kind}-${i.id}`, lat: i.latitude, lng: i.longitude, label: i.title,
    subtitle: i.rating_count ? `★ ${i.rating?.toFixed(1)} (${i.rating_count}) · ${i.subtitle}` : i.subtitle, imageUrl: i.image_url,
    approximate: i.approximate, tone: KIND_META[i.kind].tone, href: i.link,
  }));

  return (
    <section aria-labelledby="live-title" className="rounded-2xl border bg-card p-4 shadow-sm sm:p-6">
      {preview && <PostPreview item={preview} onClose={() => setPreview(null)} />}
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="live-title" className="font-display text-2xl font-semibold text-forest-950">Live near you</h2>
          <p className="text-sm text-muted-foreground">
            {radius ? <>Open posts within {radius} km. Distances are straight-line.</> : <>The latest open posts everywhere on EcoLoop.</>}
            {dataUpdatedAt > 0 && <> Updated {new Date(dataUpdatedAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}.</>}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div role="tablist" aria-label="Show" className="inline-flex rounded-full border bg-background p-1">
            {(["both", "food", "ewaste"] as Filter[]).map((f) => (
              <button key={f} role="tab" aria-selected={filter === f} onClick={() => setFilter(f)}
                className={cn("rounded-full px-3.5 py-1.5 text-sm", filter === f ? "bg-forest-800 text-white" : "text-muted-foreground hover:text-foreground")}>
                {f === "both" ? "Both" : f === "food" ? "Food" : "E-waste"}
              </button>
            ))}
          </div>
          <select aria-label="Distance" value={radius} onChange={(e) => setRadius(Number(e.target.value))} className="h-9 rounded-full border bg-background px-3 text-sm">
            {[5, 10, 25, 50, 100].map((r) => <option key={r} value={r}>{r} km</option>)}
            <option value={0}>Everywhere</option>
          </select>
          <Button type="button" variant="outline" size="sm" className="h-9 rounded-full" onClick={() => void refetch()} disabled={isFetching} aria-label="Refresh">
            <RefreshCw className={cn("size-4", isFetching && "animate-spin")} aria-hidden="true" />
            <span className="hidden sm:inline">{isFetching ? "Refreshing…" : "Refresh"}</span>
          </Button>
          <label className="inline-flex items-center gap-1.5 text-sm text-muted-foreground">
            <input type="checkbox" className="size-4 accent-forest-700" checked={showPartners} onChange={(e) => setShowPartners(e.target.checked)} /> Partners
          </label>
        </div>
      </div>

      {error && (
        <div className="mt-4">
          {errorCode(error) === "location_required" ? (
            <FormAlert>Add your location to see what's near you. <Link to="/account" className="underline">Open Account</Link></FormAlert>
          ) : <FormAlert>{errorMessage(error)}</FormAlert>}
        </div>
      )}

      <p className="mt-3 flex items-start gap-1.5 text-xs text-muted-foreground">
        <ShieldCheck className="mt-px size-3.5 shrink-0" aria-hidden="true" />
        Everyone on EcoLoop sees open posts with an approximate area. Exact addresses and contact details are shared only with the people taking part.
      </p>

      <div className="mt-5 grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <div className="order-2 lg:order-1">
          {isPending && <p className="flex items-center gap-2 py-8 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Looking around…</p>}
          {data && listed.length === 0 && (
            <div className="rounded-xl border border-dashed p-8 text-center text-sm text-muted-foreground">
              <MapPin className="mx-auto size-7" aria-hidden="true" />
              <p className="mt-2 font-medium text-foreground">{radius ? "Nothing open nearby right now" : "Nothing open on EcoLoop right now"}</p>
              <p className="mt-1">New posts show up here automatically. {radius ? <>Try a larger distance or <button type="button" className="font-medium text-forest-700 underline" onClick={() => setRadius(0)}>see everywhere</button>.</> : "Tap Refresh to check again."}</p>
            </div>
          )}
          <ul className="grid max-h-[34rem] gap-3 overflow-y-auto pr-1 sm:grid-cols-2 lg:grid-cols-1 xl:grid-cols-2">
            {listed.map((i) => {
              const meta = KIND_META[i.kind];
              return (
                <li key={`${i.kind}-${i.id}`}>
                  <CardShell link={i.link} onPreview={() => setPreview(i)} label={i.title}>
                    <div className="relative aspect-[16/10] bg-muted">
                      {i.image_url ? (
                        <img src={i.image_url} alt="" loading="lazy" className="size-full object-cover transition-transform duration-300 group-hover:scale-[1.03]" />
                      ) : (
                        <div className={cn("flex size-full items-center justify-center", i.kind === "food" ? "bg-gradient-to-br from-forest-50 to-lime-100" : "bg-gradient-to-br from-orange-50 to-amber-100")}>
                          <meta.icon className="size-10 text-forest-800/40" aria-hidden="true" />
                        </div>
                      )}
                      <span className={cn("absolute left-2 top-2 rounded-full px-2 py-0.5 text-[11px] font-semibold", meta.chip)}>{meta.label}</span>
                      {i.mine && <span className="absolute right-2 top-2 rounded-full bg-black/60 px-2 py-0.5 text-[11px] text-white">Yours</span>}
                    </div>
                    <div className="p-3">
                      <p className="line-clamp-1 font-medium">{i.title}</p>
                      <p className="line-clamp-1 text-xs text-muted-foreground">{i.subtitle}</p>
                      {(i.author || i.created_at) && (
                        <p className="mt-1 line-clamp-1 text-xs text-muted-foreground">
                          {i.author && <>by <span className="font-medium text-foreground">{i.author}</span></>}
                          {i.author && i.created_at && " · "}
                          {i.created_at && relative(i.created_at)}
                        </p>
                      )}
                      {i.kind === "food" && (
                        <RatingBadge className="mt-1" rating={{ average: i.rating ?? null, count: i.rating_count ?? 0 }} />
                      )}
                      <p className="mt-1.5 flex flex-wrap items-center gap-x-3 text-xs text-muted-foreground">
                        {i.distance_km != null && <span className="inline-flex items-center gap-1"><MapPin className="size-3" aria-hidden="true" />{i.distance_km} km</span>}
                        {i.deadline && <span className="inline-flex items-center gap-1"><Clock className="size-3" aria-hidden="true" />pickup by {relative(i.deadline)}</span>}
                        {i.status && <span className="capitalize">{i.status.replace(/_/g, " ")}</span>}
                      </p>
                    </div>
                  </CardShell>
                </li>
              );
            })}
          </ul>
        </div>
        <div className="order-1 lg:order-2">
          <Suspense fallback={<div className="h-80 animate-pulse rounded-xl bg-muted lg:h-[34rem]" />}>
            {data && <MapView className="h-80 lg:h-[34rem]" origin={data.origin} originLabel="You" points={points} />}
          </Suspense>
          <ul className="mt-2 flex flex-wrap gap-3 text-xs text-muted-foreground" aria-label="Map legend">
            {(["food", "ewaste", "ngo", "recycler"] as const).map((k) => (
              <li key={k} className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-full" style={{ background: { food: "#1f6b3a", ewaste: "#f47230", ngo: "#257de0", recycler: "#8b5cf6" }[k] }} />{KIND_META[k].label}{k === "food" ? " donation" : k === "ewaste" ? " collection" : ""}</li>
            ))}
            <li>Circles = approximate area</li>
          </ul>
        </div>
      </div>
    </section>
  );
}

// --- Impact ------------------------------------------------------------------------------------
function MyImpact({ user }: { user: Me }) {
  const food = useFoodSummary("mine");
  const ew = useEwasteSummary("mine");
  const showFood = user.roles.includes("food_donor");
  const showEw = user.roles.includes("citizen");
  if (!showFood && !showEw) return null;
  const tiles: [string, string][] = [];
  if (showFood && food.data) tiles.push(["Donations completed", String(food.data.completed_donations)], ["Estimated meals", food.data.estimated_meals.toLocaleString()]);
  if (showEw && ew.data) tiles.push(["Items recycled", String(ew.data.items_collected)], ["E-waste recycled", `${ew.data.recycled_weight_kg} kg`]);
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {tiles.map(([label, value]) => (
        <div key={label} className="rounded-2xl border bg-card p-4">
          <p className="text-xs text-muted-foreground">{label}</p>
          <p className="mt-1 font-display text-3xl font-semibold tabular-nums text-forest-950">{value}</p>
        </div>
      ))}
    </div>
  );
}

export function DashboardPage() {
  const { user } = useAuth();
  const tasks = useAttention(user!);
  if (!user) return null;
  const firstName = user.profile?.full_name.split(" ")[0] || "there";
  const partnerOrgs = user.organizations.filter((o) => o.kind !== "food_business");

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:py-8">
      <ConfirmEmailBanner />
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-sm text-muted-foreground">{greeting()},</p>
          <h1 className="font-display text-3xl font-semibold tracking-tight text-forest-950 sm:text-4xl">{firstName}</h1>
        </div>
        {partnerOrgs.length > 0 && (
          <div className="flex flex-wrap gap-2">{partnerOrgs.map((o) => <span key={o.id} className="inline-flex items-center gap-2 rounded-full border bg-card px-3 py-1 text-sm">{o.name} <VerificationBadge status={o.verification_status} /></span>)}</div>
        )}
      </div>

      <QuickActions user={user} />

      {tasks.length > 0 && (
        <section aria-labelledby="todo-title" className="rounded-2xl border border-amber-200 bg-amber-50/60 p-4 sm:p-5">
          <h2 id="todo-title" className="flex items-center gap-2 font-semibold text-amber-950">
            Needs your attention <Badge variant="warning">{tasks.length}</Badge>
          </h2>
          <ul className="mt-3 divide-y divide-amber-200/70">
            {tasks.slice(0, 6).map((t, i) => (
              <li key={i}>
                <Link to={t.to} className="flex items-center gap-3 py-2.5 text-sm hover:underline">
                  <t.icon className="size-4 shrink-0 text-amber-800" aria-hidden="true" /> <span className="flex-1">{t.text}</span>
                  <ArrowRight className="size-4 text-amber-800" aria-hidden="true" />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      <MyImpact user={user} />
      <div className="grid gap-5 lg:grid-cols-2">
        <RecentHistoryPanel />
        <ReviewsPanel user={user} />
      </div>
      <LiveNearYou />

      {!user.roles.some((r) => ["food_donor", "citizen", "ngo", "recycler", "volunteer"].includes(r)) && (
        <div className="rounded-2xl border bg-card p-5 text-sm">
          <p className="font-medium">Want to do more?</p>
          <p className="mt-1 text-muted-foreground">Add a role to donate food, recycle electronics, volunteer or register an organization.</p>
          <Button asChild className="mt-3" size="sm"><Link to="/account"><PlusCircle aria-hidden="true" /> Add a role</Link></Button>
        </div>
      )}
    </div>
  );
}
