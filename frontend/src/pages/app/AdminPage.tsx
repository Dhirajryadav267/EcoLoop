import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AdminHistoryTab, RecentHistoryCard, UserHistoryDialog } from "@/features/history/AdminHistory";
import { AdminReviewsTab, ReviewsOverviewCard } from "@/features/reviews/AdminReviews";
import { Loader2, Search, Sparkles } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { FormAlert } from "@/components/forms";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { EWASTE_STATUS, type EwasteRequest } from "@/features/ewaste/types";
import { DonationStatusBadge } from "@/features/food/components";
import { formatDateTime, STATUS } from "@/features/food/labels";
import type { Donation } from "@/features/food/types";
import { Stat } from "@/pages/food/MyDonationsPage";
import { api, errorMessage } from "@/services/api";
import { ROLE_LABELS, type Role } from "@/types/auth";
import { cn } from "@/utils/cn";

// Validated with the dataviz palette checker (light surface): brand green + reference orange.
const SERIES = { food: "#1f6b3a", ewaste: "#f47230", users: "#1f6b3a" };

type Tab = "overview" | "users" | "activity" | "history" | "audit" | "categories" | "settings" | "reviews";
const TABS: { key: Tab; label: string }[] = [
  { key: "overview", label: "Overview" },
  { key: "users", label: "Users" },
  { key: "activity", label: "Activity" },
  { key: "history", label: "History" },
  { key: "reviews", label: "Reviews" },
  { key: "audit", label: "Audit log" },
  { key: "categories", label: "Categories" },
  { key: "settings", label: "Settings" },
];

const Spinner = () => <p className="flex items-center gap-2 py-6 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>;

// --- Overview --------------------------------------------------------------------------------
interface Overview {
  users_total: number;
  users_by_role: Record<string, number>;
  users_disabled: number;
  organizations: Record<string, number>;
  donations_by_status: Record<string, number>;
  ewaste_by_status: Record<string, number>;
  food: { completed_donations: number; estimated_meals: number; estimated_meals_note: string; open_donations: number };
  ewaste: { completed_collections: number; recycled_weight_kg: number; recycled_weight_note: string; open_requests: number };
  series: { date: string; food_completed: number; ewaste_completed: number; new_users: number }[];
}

const shortDate = (d: string) => new Date(d + "T00:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short" });

/** Name label at the last point of a line (direct labelling). */
function EndLabel({ name, count }: { name: string; count: number }) {
  return function Label(props: { x?: number | string; y?: number | string; index?: number }) {
    if (props.index !== count - 1 || props.x == null || props.y == null) return null;
    return <text x={Number(props.x) + 6} y={Number(props.y)} dy={4} fontSize={11} fill="#5d625e">{name}</text>;
  };
}

function OverviewTab({ go }: { go: (t: Tab) => void }) {
  const { data, isPending, error } = useQuery({ queryKey: ["admin", "overview"], queryFn: async () => (await api.get<Overview>("/admin/overview")).data });
  const summary = useMutation({ mutationFn: async () => (await api.post<{ summary: string; source: string }>("/admin/ai/summary")).data });
  const ai = useQuery({
    queryKey: ["admin", "ai"],
    queryFn: async () => (await api.get<{ text_model: string | null; vision_model: string | null; stats: { task: string; status: string; count: number; avg_latency_ms: number | null }[] }>("/admin/ai/status")).data,
  });
  const [table, setTable] = useState(false);
  if (isPending) return <Spinner />;
  if (error || !data) return <FormAlert>{errorMessage(error)}</FormAlert>;
  const pending = Object.entries(data.organizations).filter(([k]) => k.endsWith("_pending")).reduce((n, [, v]) => n + v, 0);
  const series = data.series.map((p) => ({ ...p, label: shortDate(p.date) }));

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Users" value={String(data.users_total)} note={data.users_disabled ? `${data.users_disabled} disabled` : undefined} />
        <Stat label="Waiting for verification" value={String(pending)} />
        <Stat label="Open food donations" value={String(data.food.open_donations)} />
        <Stat label="Open e-waste requests" value={String(data.ewaste.open_requests)} />
        <Stat label="Donations completed" value={String(data.food.completed_donations)} />
        <Stat label="Estimated meals" value={data.food.estimated_meals.toLocaleString()} note={data.food.estimated_meals_note} />
        <Stat label="Collections completed" value={String(data.ewaste.completed_collections)} />
        <Stat label="E-waste recycled" value={`${data.ewaste.recycled_weight_kg} kg`} note={data.ewaste.recycled_weight_note} />
      </div>
      {pending > 0 && (
        <FormAlert>
          {pending} organization{pending > 1 ? "s are" : " is"} waiting for verification. <Link to="/admin/verifications" className="underline">Review now</Link>
        </FormAlert>
      )}

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <CardTitle className="text-base">Completed per day</CardTitle>
              <CardDescription>Last 30 days, from completion records (UTC days)</CardDescription>
            </div>
            <Button size="sm" variant="ghost" onClick={() => setTable((t) => !t)}>{table ? "Show chart" : "Show as table"}</Button>
          </div>
        </CardHeader>
        <CardContent>
          {table ? (
            <div className="max-h-72 overflow-auto">
              <table className="w-full text-sm">
                <thead><tr className="text-left text-muted-foreground"><th className="py-1">Day</th><th>Food donations</th><th>E-waste collections</th><th>New users</th></tr></thead>
                <tbody>{series.map((p) => <tr key={p.date} className="border-t"><td className="whitespace-nowrap py-1 pr-2">{p.label}</td><td>{p.food_completed}</td><td>{p.ewaste_completed}</td><td>{p.new_users}</td></tr>)}</tbody>
              </table>
            </div>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={series} margin={{ top: 8, right: 64, bottom: 0, left: -16 }}>
                  <CartesianGrid stroke="#e4e0d5" vertical={false} />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#5d625e" }} tickLine={false} axisLine={{ stroke: "#e4e0d5" }} interval={6} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#5d625e" }} tickLine={false} axisLine={false} />
                  <Tooltip cursor={{ stroke: "#9ca3af", strokeDasharray: "3 3" }} contentStyle={{ fontSize: 12, borderRadius: 8 }} />
                  <Legend iconType="plainline" wrapperStyle={{ fontSize: 12 }} />
                  <Line type="monotone" dataKey="food_completed" name="Food donations" stroke={SERIES.food} strokeWidth={2} dot={false} activeDot={{ r: 4 }} label={EndLabel({ name: "Food", count: series.length })} />
                  <Line type="monotone" dataKey="ewaste_completed" name="E-waste collections" stroke={SERIES.ewaste} strokeWidth={2} dot={false} activeDot={{ r: 4 }} label={EndLabel({ name: "E-waste", count: series.length })} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle className="text-base">New users per day</CardTitle><CardDescription>Last 30 days</CardDescription></CardHeader>
          <CardContent className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={series} margin={{ top: 4, right: 4, bottom: 0, left: -16 }}>
                <CartesianGrid stroke="#e4e0d5" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#5d625e" }} tickLine={false} axisLine={{ stroke: "#e4e0d5" }} interval={6} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#5d625e" }} tickLine={false} axisLine={false} />
                <Tooltip cursor={{ fill: "#f1eee6" }} contentStyle={{ fontSize: 12, borderRadius: 8 }} />
                <Bar dataKey="new_users" name="New users" fill={SERIES.users} radius={[4, 4, 0, 0]} maxBarSize={14} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle className="text-base">Users by role</CardTitle></CardHeader>
          <CardContent>
            <ul className="divide-y text-sm">
              {Object.entries(data.users_by_role).sort((a, b) => b[1] - a[1]).map(([role, n]) => (
                <li key={role} className="flex justify-between py-2"><span>{ROLE_LABELS[role as Role] ?? role}</span><span className="tabular-nums">{n}</span></li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <RecentHistoryCard onSeeAll={() => go("history")} />
        <ReviewsOverviewCard onSeeAll={() => go("reviews")} />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base"><Sparkles className="size-4 text-forest-700" aria-hidden="true" /> Summary</CardTitle>
            <CardDescription>Written from aggregate numbers only; no personal data is sent.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {summary.data && <p className="whitespace-pre-wrap">{summary.data.summary}</p>}
            {summary.isError && <FormAlert>{errorMessage(summary.error)}</FormAlert>}
            <Button size="sm" variant="outline" onClick={() => summary.mutate()} disabled={summary.isPending}>
              {summary.isPending && <Loader2 className="animate-spin" aria-hidden="true" />} {summary.data ? "Refresh summary" : "Write a summary"}
            </Button>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle className="text-base">AI services (last 7 days)</CardTitle>
            <CardDescription>Text: {ai.data?.text_model ?? "off"} · Vision: {ai.data?.vision_model ?? "off"}</CardDescription></CardHeader>
          <CardContent>
            {ai.data && ai.data.stats.length === 0 && <p className="text-sm text-muted-foreground">No AI calls yet.</p>}
            <ul className="divide-y text-sm">
              {ai.data?.stats.map((s) => (
                <li key={s.task + s.status} className="flex justify-between gap-2 py-1.5">
                  <span>{s.task.replace(/_/g, " ")} · <span className={s.status === "ok" ? "text-forest-800" : "text-amber-800"}>{s.status}</span></span>
                  <span className="tabular-nums text-muted-foreground">{s.count}{s.avg_latency_ms != null && ` · ${(s.avg_latency_ms / 1000).toFixed(1)} s avg`}</span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

// --- Users -----------------------------------------------------------------------------------
interface AdminUser {
  id: string;
  email: string;
  name: string;
  roles: Role[];
  is_active: boolean;
  email_verified: boolean;
  onboarding_completed: boolean;
  google_linked: boolean;
  created_at: string;
  last_login_at: string | null;
  deleted_at: string | null;
  deleted_by_self: boolean;
  purge_on: string | null;
  organizations?: { id: string; name: string; kind: string }[];
}

const ALL_ROLES: Role[] = ["citizen", "food_donor", "ngo", "recycler", "volunteer", "admin"];

function UserRow({ u }: { u: AdminUser }) {
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [history, setHistory] = useState(false);
  const act = useMutation({
    mutationFn: async ({ path, body }: { path: string; body: unknown }) => (await api.post<AdminUser>(path, body)).data,
    onSuccess: () => { setConfirm(false); setConfirmDelete(false); void qc.invalidateQueries({ queryKey: ["admin", "users"] }); },
  });
  if (u.deleted_at) {
    return (
      <li className="space-y-2 py-3 opacity-80">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <p className="font-medium">{u.name || "—"} <span className="font-normal text-muted-foreground">· {u.email}</span></p>
            <p className="mt-1 flex flex-wrap gap-1">
              <Badge variant="danger">Deleted{u.deleted_by_self ? " by the user" : ""}</Badge>
              {u.roles.map((r) => <Badge key={r} variant="outline">{ROLE_LABELS[r]}</Badge>)}
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              Deleted {formatDateTime(u.deleted_at)} · erased permanently on {formatDateTime(u.purge_on)} unless restored
            </p>
          </div>
          <Button size="sm" variant="outline" disabled={act.isPending}
            onClick={() => act.mutate({ path: `/admin/users/${u.id}/restore`, body: {} })}>Restore account</Button>
        </div>
        {act.isError && <FormAlert>{errorMessage(act.error)}</FormAlert>}
      </li>
    );
  }
  return (
    <li className="space-y-2 py-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-medium">{u.name || "—"} <span className="font-normal text-muted-foreground">· {u.email}</span></p>
          <p className="mt-1 flex flex-wrap gap-1">
            {u.roles.map((r) => <Badge key={r} variant={r === "admin" ? "warning" : "default"}>{ROLE_LABELS[r]}</Badge>)}
            {!u.is_active && <Badge variant="danger">Disabled</Badge>}
            {!u.email_verified && <Badge variant="outline">Email unconfirmed</Badge>}
            {u.google_linked && <Badge variant="outline">Google</Badge>}
          </p>
          <p className="mt-1 text-xs text-muted-foreground">Joined {formatDateTime(u.created_at)} · last sign-in {formatDateTime(u.last_login_at)}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" onClick={() => setHistory(true)}>History &amp; ratings</Button>
          <Button size="sm" variant="outline" onClick={() => setEditing((v) => !v)}>Roles</Button>
          {confirm ? (
            <>
              <Button size="sm" className={u.is_active ? "bg-red-700 hover:bg-red-800" : ""} disabled={act.isPending}
                onClick={() => act.mutate({ path: `/admin/users/${u.id}/status`, body: { active: !u.is_active } })}>
                {u.is_active ? "Disable account" : "Enable account"}
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setConfirm(false)}>Cancel</Button>
            </>
          ) : (
            <Button size="sm" variant="ghost" onClick={() => setConfirm(true)}>{u.is_active ? "Disable…" : "Enable…"}</Button>
          )}
          {confirmDelete ? (
            <>
              <Button size="sm" className="bg-red-700 hover:bg-red-800" disabled={act.isPending}
                onClick={() => act.mutate({ path: `/admin/users/${u.id}/delete`, body: {} })}>Delete (30-day restore)</Button>
              <Button size="sm" variant="ghost" onClick={() => setConfirmDelete(false)}>Cancel</Button>
            </>
          ) : (
            <Button size="sm" variant="ghost" className="text-red-700" onClick={() => setConfirmDelete(true)}>Delete…</Button>
          )}
        </div>
      </div>
      {editing && (
        <div className="flex flex-wrap gap-2 rounded-md border p-2">
          {ALL_ROLES.map((r) => {
            const has = u.roles.includes(r);
            return (
              <button key={r} type="button" disabled={act.isPending}
                onClick={() => act.mutate({ path: `/admin/users/${u.id}/roles`, body: has ? { remove: [r] } : { add: [r] } })}
                className={cn("rounded-full border px-3 py-1 text-xs", has ? "border-forest-700 bg-forest-700 text-white" : "bg-card hover:bg-muted")}
                aria-pressed={has}>
                {ROLE_LABELS[r]}
              </button>
            );
          })}
        </div>
      )}
      {act.isError && <FormAlert>{errorMessage(act.error)}</FormAlert>}
      {history && <UserHistoryDialog user={u} onClose={() => setHistory(false)} />}
    </li>
  );
}

function UsersTab() {
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [role, setRole] = useState("");
  const [state, setState] = useState("");
  const { data, isPending, error } = useQuery({
    queryKey: ["admin", "users", query, role, state],
    queryFn: async () => (await api.get<{ items: AdminUser[]; total: number }>("/admin/users", { params: {
      q: query || undefined, role: role || undefined, limit: 100,
      deleted: state === "deleted" ? true : undefined, active: state === "disabled" ? false : undefined,
    } })).data,
  });
  return (
    <div className="space-y-4">
      <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); setQuery(q.trim()); }}>
        <Input aria-label="Search by name or email" placeholder="Search by name or email" value={q} onChange={(e) => setQ(e.target.value)} className="max-w-xs" />
        <select aria-label="Role" value={role} onChange={(e) => setRole(e.target.value)} className="h-10 rounded-md border border-input bg-card px-3 text-sm">
          <option value="">All roles</option>
          {ALL_ROLES.map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
        </select>
        <select aria-label="Account state" value={state} onChange={(e) => setState(e.target.value)} className="h-10 rounded-md border border-input bg-card px-3 text-sm">
          <option value="">All accounts</option>
          <option value="deleted">Deleted (restorable)</option>
          <option value="disabled">Disabled</option>
        </select>
        <Button type="submit" variant="outline"><Search aria-hidden="true" /> Search</Button>
      </form>
      {isPending && <Spinner />}
      {error && <FormAlert>{errorMessage(error)}</FormAlert>}
      {data && <p className="text-sm text-muted-foreground">{data.total} user{data.total === 1 ? "" : "s"}</p>}
      <ul className="divide-y rounded-lg border bg-card px-4">{data?.items.map((u) => <UserRow key={u.id} u={u} />)}</ul>
    </div>
  );
}

// --- Activity --------------------------------------------------------------------------------------
function ActivityTab() {
  const [module, setModule] = useState<"food" | "ewaste">("food");
  const [status, setStatus] = useState("");
  const { data, isPending, error } = useQuery({
    queryKey: ["admin", "activity", module, status],
    queryFn: async () => (await api.get<{ items: (Donation | EwasteRequest)[] }>(module === "food" ? "/admin/food/donations" : "/admin/ewaste/requests", { params: { status: status || undefined, limit: 100 } })).data,
  });
  const statuses = module === "food" ? Object.entries(STATUS).map(([k, v]) => [k, v.label]) : Object.entries(EWASTE_STATUS).map(([k, v]) => [k, v.label]);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <div className="inline-flex rounded-lg border bg-card p-1" role="tablist" aria-label="Module">
          {(["food", "ewaste"] as const).map((m) => (
            <button key={m} role="tab" aria-selected={module === m} onClick={() => { setModule(m); setStatus(""); }}
              className={cn("rounded-md px-3 py-1.5 text-sm", module === m ? "bg-forest-800 text-white" : "text-muted-foreground hover:bg-muted")}>
              {m === "food" ? "Food donations" : "E-waste requests"}
            </button>
          ))}
        </div>
        <select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value)} className="h-10 rounded-md border border-input bg-card px-3 text-sm">
          <option value="">All statuses</option>
          {statuses.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
        </select>
      </div>
      {isPending && <Spinner />}
      {error && <FormAlert>{errorMessage(error)}</FormAlert>}
      {data?.items.length === 0 && <p className="text-sm text-muted-foreground">Nothing matches.</p>}
      <ul className="divide-y rounded-lg border bg-card">
        {module === "food"
          ? (data?.items as Donation[] | undefined)?.map((d) => (
              <li key={d.id}><Link to={`/food/donations/${d.id}`} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 hover:bg-muted">
                <span><span className="font-medium">{d.title}</span><span className="text-sm text-muted-foreground"> · {d.donor_organization ?? d.donor_name} · {d.city} · {formatDateTime(d.created_at)}</span></span>
                <DonationStatusBadge status={d.status} />
              </Link></li>
            ))
          : (data?.items as EwasteRequest[] | undefined)?.map((r) => (
              <li key={r.id}><Link to={`/ewaste/requests/${r.id}`} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 hover:bg-muted">
                <span><span className="font-medium">{r.items.map((i) => `${i.quantity} × ${i.confirmed_label}`).join(", ")}</span><span className="text-sm text-muted-foreground"> · {r.city} · {formatDateTime(r.created_at)}</span></span>
                <Badge variant={EWASTE_STATUS[r.status].tone}>{EWASTE_STATUS[r.status].label}</Badge>
              </Link></li>
            ))}
      </ul>
    </div>
  );
}

// --- Audit ------------------------------------------------------------------------------------------
interface AuditEntry { id: string; at: string; action: string; actor_email: string | null; entity_type: string | null; entity_id: string | null; details: Record<string, unknown> | null; ip_address: string | null }

function AuditTab() {
  const [action, setAction] = useState("");
  const [actor, setActor] = useState("");
  const [filters, setFilters] = useState({ action: "", actor: "" });
  const [pages, setPages] = useState<AuditEntry[][]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const { isPending, error, refetch } = useQuery({
    queryKey: ["admin", "audit", filters],
    queryFn: async () => {
      const { data } = await api.get<{ items: AuditEntry[]; next_before: string | null }>("/admin/audit", { params: { action: filters.action || undefined, actor: filters.actor || undefined, limit: 50 } });
      setPages([data.items]);
      setCursor(data.next_before);
      return data;
    },
  });
  const more = async () => {
    if (!cursor) return;
    const { data } = await api.get<{ items: AuditEntry[]; next_before: string | null }>("/admin/audit", { params: { action: filters.action || undefined, actor: filters.actor || undefined, limit: 50, before: cursor } });
    setPages((p) => [...p, data.items]);
    setCursor(data.next_before);
  };
  const rows = pages.flat();
  return (
    <div className="space-y-4">
      <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); setFilters({ action: action.trim(), actor: actor.trim() }); void refetch(); }}>
        <Input aria-label="Action starts with" placeholder="Action starts with, e.g. food. or auth.login" value={action} onChange={(e) => setAction(e.target.value)} className="max-w-xs" />
        <Input aria-label="Actor email contains" placeholder="Actor email contains" value={actor} onChange={(e) => setActor(e.target.value)} className="max-w-xs" />
        <Button type="submit" variant="outline"><Search aria-hidden="true" /> Filter</Button>
      </form>
      {isPending && <Spinner />}
      {error && <FormAlert>{errorMessage(error)}</FormAlert>}
      <div className="overflow-x-auto rounded-lg border bg-card">
        <table className="w-full min-w-[40rem] text-sm">
          <thead><tr className="text-left text-muted-foreground"><th className="px-3 py-2">When</th><th>Action</th><th>Actor</th><th>Entity</th><th>Details</th></tr></thead>
          <tbody>
            {rows.map((e) => (
              <tr key={e.id} className="border-t align-top">
                <td className="whitespace-nowrap px-3 py-2">{formatDateTime(e.at)}</td>
                <td className="py-2 font-mono text-xs">{e.action}</td>
                <td className="py-2">{e.actor_email ?? "system"}</td>
                <td className="py-2 font-mono text-xs">{e.entity_type ? `${e.entity_type}:${(e.entity_id ?? "").slice(0, 8)}` : "—"}</td>
                <td className="py-2 pr-3 font-mono text-xs text-muted-foreground">{e.details ? JSON.stringify(e.details) : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {cursor && <Button variant="outline" onClick={more}>Load older entries</Button>}
    </div>
  );
}

// --- Categories -----------------------------------------------------------------------------------------
interface CategoryRow { slug: string; label: string; is_active: boolean; sort_order: number; description: string | null }

function CategoryList({ module }: { module: "food" | "ewaste" }) {
  const qc = useQueryClient();
  const key = ["admin", "categories", module];
  const { data } = useQuery({ queryKey: key, queryFn: async () => (await api.get<CategoryRow[]>(`/admin/categories/${module}`)).data });
  const [slug, setSlug] = useState("");
  const [label, setLabel] = useState("");
  const done = () => { void qc.invalidateQueries({ queryKey: key }); void qc.invalidateQueries({ queryKey: [module, "categories"] }); };
  const update = useMutation({ mutationFn: async ({ s, body }: { s: string; body: Partial<CategoryRow> }) => api.patch(`/admin/categories/${module}/${s}`, body), onSuccess: done });
  const create = useMutation({ mutationFn: async () => api.post(`/admin/categories/${module}`, { slug, label }), onSuccess: () => { setSlug(""); setLabel(""); done(); } });
  return (
    <Card>
      <CardHeader><CardTitle className="text-base">{module === "food" ? "Food categories" : "E-waste categories"}</CardTitle>
        <CardDescription>Inactive categories can't be chosen for new listings; existing records keep them.</CardDescription></CardHeader>
      <CardContent className="space-y-3">
        {(update.isError || create.isError) && <FormAlert>{errorMessage(update.error ?? create.error)}</FormAlert>}
        <ul className="divide-y text-sm">
          {data?.map((c) => (
            <li key={c.slug} className="flex flex-wrap items-center justify-between gap-2 py-2">
              <span className={cn(!c.is_active && "text-muted-foreground line-through")}>{c.label} <span className="font-mono text-xs text-muted-foreground">{c.slug}</span></span>
              <Button size="sm" variant="ghost" disabled={update.isPending} onClick={() => update.mutate({ s: c.slug, body: { is_active: !c.is_active } })}>
                {c.is_active ? "Deactivate" : "Activate"}
              </Button>
            </li>
          ))}
        </ul>
        <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
          <Input aria-label="New category label" placeholder="Label, e.g. Game consoles" value={label}
            onChange={(e) => { setLabel(e.target.value); setSlug(e.target.value.toLowerCase().trim().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "")); }} className="max-w-xs" />
          <Input aria-label="Slug" placeholder="slug" value={slug} onChange={(e) => setSlug(e.target.value)} className="max-w-[12rem] font-mono" />
          <Button type="submit" variant="outline" disabled={!slug || label.length < 2 || create.isPending}>Add</Button>
        </form>
      </CardContent>
    </Card>
  );
}

// --- Settings -------------------------------------------------------------------------------------------
interface Setting { key: string; value: Record<string, number>; default: Record<string, number>; updated_at: string | null }

function SettingCard({ s }: { s: Setting }) {
  const qc = useQueryClient();
  const [value, setValue] = useState<Record<string, string>>(() => Object.fromEntries(Object.entries(s.value).map(([k, v]) => [k, String(v)])));
  const save = useMutation({
    mutationFn: async (v: Record<string, number>) => api.put(`/admin/settings/${s.key}`, { value: v }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "settings"] }),
  });
  const title = s.key === "food_matching_weights" ? "Food → NGO matching weights" : "E-waste → recycler matching weights";
  return (
    <Card>
      <CardHeader><CardTitle className="text-base">{title}</CardTitle>
        <CardDescription>Relative importance of each factor (normalised automatically). Default: {Object.entries(s.default).map(([k, v]) => `${k} ${v}`).join(", ")}.</CardDescription></CardHeader>
      <CardContent>
        <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); save.mutate(Object.fromEntries(Object.entries(value).map(([k, v]) => [k, Number(v)]))); }}>
          {Object.keys(s.default).map((k) => (
            <label key={k} className="space-y-1 text-sm"><span className="block capitalize">{k}</span>
              <Input type="number" min={0} max={10} step="0.05" value={value[k] ?? ""} onChange={(e) => setValue((cur) => ({ ...cur, [k]: e.target.value }))} className="w-24" />
            </label>
          ))}
          <Button type="submit" disabled={save.isPending}>Save</Button>
          <Button type="button" variant="ghost" onClick={() => setValue(Object.fromEntries(Object.entries(s.default).map(([k, v]) => [k, String(v)])))}>Reset to default</Button>
        </form>
        {save.isError && <div className="mt-3"><FormAlert>{errorMessage(save.error)}</FormAlert></div>}
        {save.isSuccess && <p className="mt-2 text-sm text-forest-800">Saved. New matches use these weights.</p>}
      </CardContent>
    </Card>
  );
}

function SettingsTab() {
  const { data, isPending, error } = useQuery({ queryKey: ["admin", "settings"], queryFn: async () => (await api.get<Setting[]>("/admin/settings")).data });
  if (isPending) return <Spinner />;
  if (error || !data) return <FormAlert>{errorMessage(error)}</FormAlert>;
  return <div className="space-y-4">{data.map((s) => <SettingCard key={s.key + (s.updated_at ?? "")} s={s} />)}</div>;
}

export function AdminPage() {
  const [tab, setTab] = useState<Tab>("overview");
  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-10 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl font-semibold tracking-tight text-forest-950">Administration</h1>
          <p className="mt-1 text-muted-foreground">Every figure here is calculated from database records.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button asChild variant="outline"><Link to="/admin/verifications">Partner verification</Link></Button>
          <Button asChild variant="outline"><Link to="/status">Platform status</Link></Button>
          <Button asChild variant="outline"><Link to="/admin/api-docs">API documentation</Link></Button>
        </div>
      </div>
      <div role="tablist" aria-label="Admin sections" className="-mx-4 flex gap-1 overflow-x-auto border-y bg-card p-1 [scrollbar-width:none] sm:mx-0 sm:flex-wrap sm:rounded-lg sm:border">
        {TABS.map((t) => (
          <button key={t.key} role="tab" aria-selected={tab === t.key} onClick={() => setTab(t.key)}
            className={cn("shrink-0 rounded-md px-3 py-1.5 text-sm", tab === t.key ? "bg-forest-800 text-white" : "text-muted-foreground hover:bg-muted")}>
            {t.label}
          </button>
        ))}
      </div>
      {tab === "overview" && <OverviewTab go={setTab} />}
      {tab === "users" && <UsersTab />}
      {tab === "activity" && <ActivityTab />}
      {tab === "history" && <AdminHistoryTab />}
      {tab === "reviews" && <AdminReviewsTab />}
      {tab === "audit" && <AuditTab />}
      {tab === "categories" && <div className="grid gap-6 lg:grid-cols-2"><CategoryList module="food" /><CategoryList module="ewaste" /></div>}
      {tab === "settings" && <SettingsTab />}
    </div>
  );
}
