import {
  Activity,
  Bell,
  BookOpen,
  ClipboardList,
  Cpu,
  Globe,
  Home,
  LogOut,
  Menu,
  PlusCircle,
  Recycle,
  Search,
  ShieldCheck,
  Truck,
  UserRound,
  UtensilsCrossed,
  X,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";

import { Logo } from "@/components/Logo";
import { AssistantWidget } from "@/features/assistant/AssistantWidget";
import { useAuth } from "@/features/auth/AuthProvider";
import { NotificationBell } from "@/features/notifications/Notifications";
import type { Me } from "@/types/auth";
import { ROLE_LABELS } from "@/types/auth";
import { cn } from "@/utils/cn";

interface NavItem {
  to: string;
  label: string;
  icon: typeof Home;
  external?: boolean;
}

interface NavGroup {
  title?: string;
  items: NavItem[];
}

/** Menu built from the user's roles: everyone sees only what they can use. */
export function navFor(user: Me): NavGroup[] {
  const has = (r: string) => user.roles.includes(r as never);
  const groups: NavGroup[] = [{ items: [{ to: "/dashboard", label: "Home", icon: Home }] }];
  const food: NavItem[] = [];
  if (has("food_donor")) {
    food.push({ to: "/food/donations/new", label: "Donate food", icon: PlusCircle });
    food.push({ to: "/food/donations", label: "My donations", icon: UtensilsCrossed });
  }
  if (has("ngo")) {
    food.push({ to: "/food/discover", label: "Find food", icon: Search });
    food.push({ to: "/food/requests", label: "Our requests", icon: ClipboardList });
  }
  if (food.length) groups.push({ title: "Food rescue", items: food });
  const ewaste: NavItem[] = [];
  if (has("citizen")) {
    ewaste.push({ to: "/ewaste/requests/new", label: "Recycle e-waste", icon: PlusCircle });
    ewaste.push({ to: "/ewaste/requests", label: "My collections", icon: Cpu });
  }
  if (has("recycler")) ewaste.push({ to: "/ewaste/recycler", label: "Collection requests", icon: Recycle });
  if (ewaste.length) groups.push({ title: "E-waste", items: ewaste });
  if (has("volunteer") || has("ngo")) groups.push({ title: "Pickups", items: [{ to: "/pickups", label: "My pickups", icon: Truck }] });
  groups.push({ title: "You", items: [
    { to: "/notifications", label: "Notifications", icon: Bell },
    { to: "/account", label: "Account", icon: UserRound },
  ] });
  if (has("admin")) {
    groups.push({ title: "Administration", items: [
      { to: "/admin", label: "Admin overview", icon: ShieldCheck },
      { to: "/admin/verifications", label: "Partner verification", icon: ClipboardList },
      { to: "/status", label: "Platform status", icon: Activity },
      { to: "/api/docs", label: "API documentation", icon: BookOpen, external: true },
    ] });
  }
  return groups;
}

function initials(user: Me): string {
  const name = user.profile?.full_name || user.email;
  return name.split(/[\s@.]+/).filter(Boolean).slice(0, 2).map((p) => p[0]!.toUpperCase()).join("");
}

function NavList({ groups, onNavigate }: { groups: NavGroup[]; onNavigate?: () => void }) {
  return (
    <nav aria-label="App" className="space-y-6">
      {groups.map((g, i) => (
        <div key={g.title ?? i}>
          {g.title && <p className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-wider text-forest-100/50">{g.title}</p>}
          <ul className="space-y-0.5">
            {g.items.map((item) => {
              const cls = "flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors";
              return (
                <li key={item.to}>
                  {item.external ? (
                    <a href={item.to} target="_blank" rel="noopener noreferrer" onClick={onNavigate} className={cn(cls, "text-forest-100/80 hover:bg-white/10 hover:text-white")}>
                      <item.icon className="size-4" aria-hidden="true" /> {item.label}
                    </a>
                  ) : (
                    <NavLink to={item.to} end={item.to === "/dashboard" || item.to === "/admin" || item.to.endsWith("/new") || item.to === "/food/donations" || item.to === "/ewaste/requests"}
                      onClick={onNavigate}
                      className={({ isActive }) => cn(cls, isActive ? "bg-lime-300 font-medium text-forest-950" : "text-forest-100/80 hover:bg-white/10 hover:text-white")}>
                      <item.icon className="size-4" aria-hidden="true" /> {item.label}
                    </NavLink>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

/** Signed-in app shell: sidebar on desktop, top bar + bottom tabs on phones. */
export function AppLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [drawer, setDrawer] = useState(false);
  useEffect(() => setDrawer(false), [location.pathname]);
  if (!user) return <Outlet />;
  const groups = navFor(user);
  const signOut = async () => {
    await logout();
    navigate("/", { replace: true });
  };
  const primary = user.roles.includes("food_donor") ? "/food/donations/new"
    : user.roles.includes("citizen") ? "/ewaste/requests/new"
    : user.roles.includes("ngo") ? "/food/discover"
    : user.roles.includes("recycler") ? "/ewaste/recycler" : "/dashboard";

  const sidebarBody = (
    <>
      <Link to="/dashboard" className="flex items-center px-3 text-white" aria-label="EcoLoop home"><Logo inverted /></Link>
      <div className="mt-8 flex-1 overflow-y-auto pr-1"><NavList groups={groups} onNavigate={() => setDrawer(false)} /></div>
      <div className="mt-6 space-y-1 border-t border-white/10 pt-4">
        <div className="flex items-center gap-3 px-3 py-2">
          <span className="flex size-9 items-center justify-center rounded-full bg-lime-300 text-sm font-semibold text-forest-950">{initials(user)}</span>
          <span className="min-w-0">
            <span className="block truncate text-sm font-medium text-white">{user.profile?.full_name || "Your account"}</span>
            <span className="block truncate text-xs text-forest-100/60">{user.roles.map((r) => ROLE_LABELS[r]).join(" · ")}</span>
          </span>
        </div>
        <Link to="/" className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-forest-100/80 hover:bg-white/10 hover:text-white"><Globe className="size-4" aria-hidden="true" /> Public website</Link>
        <button type="button" onClick={signOut} className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm text-forest-100/80 hover:bg-white/10 hover:text-white">
          <LogOut className="size-4" aria-hidden="true" /> Sign out
        </button>
      </div>
    </>
  );

  return (
    <div className="min-h-dvh bg-background lg:pl-64">
      <a href="#app-main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-card focus:px-3 focus:py-2">Skip to content</a>
      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-64 flex-col bg-forest-950 px-3 py-5 lg:flex">{sidebarBody}</aside>

      {/* Top bar */}
      <header className="sticky z-30 flex h-14 items-center justify-between gap-3 border-b bg-background/85 px-4 backdrop-blur-md sm:px-6" style={{ top: "env(safe-area-inset-top, 0px)" }}>
        <div className="flex items-center gap-2">
          <button type="button" className="rounded-md p-2 hover:bg-muted lg:hidden" onClick={() => setDrawer(true)} aria-label="Open menu"><Menu className="size-5" /></button>
          <Link to="/dashboard" className="text-forest-900 lg:hidden" aria-label="EcoLoop home"><Logo /></Link>
        </div>
        <div className="flex items-center gap-1">
          <NotificationBell />
          <Link to="/account" className="ml-1 hidden size-9 items-center justify-center rounded-full bg-forest-800 text-sm font-semibold text-white sm:flex" aria-label="Account">
            {initials(user)}
          </Link>
        </div>
      </header>

      {/* Mobile drawer */}
      {drawer && (
        <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
          <button type="button" className="absolute inset-0 bg-black/40" aria-label="Close menu" onClick={() => setDrawer(false)} />
          <aside className="absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col bg-forest-950 px-3 py-5 shadow-xl">
            <button type="button" className="absolute right-3 top-4 rounded-md p-1.5 text-white hover:bg-white/10" aria-label="Close menu" onClick={() => setDrawer(false)}><X className="size-5" /></button>
            {sidebarBody}
          </aside>
        </div>
      )}

      <main id="app-main" className="pb-24 lg:pb-10"><Outlet /></main>

      {/* Mobile bottom tabs */}
      <nav aria-label="Quick" className="fixed inset-x-0 bottom-0 z-30 border-t bg-card/95 backdrop-blur-md lg:hidden" style={{ paddingBottom: "env(safe-area-inset-bottom, 0px)" }}>
        <ul className="grid grid-cols-4">
          {[
            { to: "/dashboard", label: "Home", icon: Home },
            { to: primary, label: primary === "/dashboard" ? "Activity" : primary.endsWith("/new") ? "New" : "Requests", icon: primary.endsWith("/new") ? PlusCircle : ClipboardList },
            { to: "/notifications", label: "Alerts", icon: Bell },
            { to: "/account", label: "Account", icon: UserRound },
          ].map((t) => (
            <li key={t.label}>
              <NavLink to={t.to} end className={({ isActive }) => cn("flex flex-col items-center gap-0.5 py-2.5 text-[11px]", isActive ? "font-medium text-forest-800" : "text-muted-foreground")}>
                <t.icon className="size-5" aria-hidden="true" /> {t.label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <AssistantWidget raised />
    </div>
  );
}
