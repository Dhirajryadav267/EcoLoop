import { LayoutDashboard, LogOut, Menu, ShieldCheck, UserRound, X } from "lucide-react";
import { useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";

import { Logo } from "@/components/Logo";
import { AssistantWidget } from "@/features/assistant/AssistantWidget";
import { NotificationBell } from "@/features/notifications/Notifications";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/features/auth/AuthProvider";
import { cn } from "@/utils/cn";

const NAV = [
  { to: "/#food-rescue", label: "Food rescue" },
  { to: "/#e-waste", label: "E-waste" },
  { to: "/#how-it-works", label: "How it works" },
];

const navLink = ({ isActive }: { isActive: boolean }) =>
  cn(
    "rounded-md px-3 py-2 text-sm hover:bg-muted",
    isActive ? "text-foreground" : "text-muted-foreground hover:text-foreground",
  );

export function PublicLayout() {
  const [open, setOpen] = useState(false);
  const { user, status, logout } = useAuth();
  const navigate = useNavigate();
  const close = () => setOpen(false);

  const signOut = async () => {
    close();
    await logout();
    navigate("/", { replace: true });
  };

  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-card focus:px-3 focus:py-2"
      >
        Skip to content
      </a>
      <header className="sticky top-0 z-40 border-b bg-background/85 backdrop-blur" style={{ top: "env(safe-area-inset-top, 0px)" }}>
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
          <Link to={user ? "/dashboard" : "/"} aria-label="EcoLoop home" className="text-forest-900">
            <Logo />
          </Link>
          <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
            {NAV.map((item) => (
              <Link key={item.to} to={item.to} className="rounded-md px-3 py-2 text-sm text-muted-foreground hover:bg-muted hover:text-foreground">
                {item.label}
              </Link>
            ))}
            <NavLink to="/status" className={navLink}>
              Status
            </NavLink>
          </nav>
          <div className="hidden items-center gap-2 md:flex">
            {status === "loading" ? null : user ? (
              <>
                <NotificationBell />
                <NavLink to="/dashboard" className={navLink}>
                  Dashboard
                </NavLink>
                <NavLink to="/account" className={navLink}>
                  Account
                </NavLink>
                {user.roles.includes("admin") && (
                  <NavLink to="/admin/verifications" className={navLink}>
                    Admin
                  </NavLink>
                )}
                <Button variant="ghost" size="sm" onClick={signOut}>
                  <LogOut aria-hidden="true" /> Sign out
                </Button>
              </>
            ) : (
              <>
                <Button asChild variant="ghost" size="sm">
                  <Link to="/login">Sign in</Link>
                </Button>
                <Button asChild size="sm">
                  <Link to="/register">Get started</Link>
                </Button>
              </>
            )}
          </div>
          <div className="flex items-center gap-1 md:hidden">
          {user && <NotificationBell />}
          <button
            type="button"
            className="rounded-md p-2 hover:bg-muted md:hidden"
            aria-expanded={open}
            aria-controls="mobile-nav"
            aria-label={open ? "Close menu" : "Open menu"}
            onClick={() => setOpen((v) => !v)}
          >
            {open ? <X className="size-5" /> : <Menu className="size-5" />}
          </button>
          </div>
        </div>
        {open && (
          <nav id="mobile-nav" aria-label="Main" className="border-t px-4 pb-4 pt-2 md:hidden">
            {[...NAV, { to: "/status", label: "Status" }].map((item) => (
              <Link key={item.to} to={item.to} onClick={close} className="block rounded-md px-3 py-2.5 text-sm hover:bg-muted">
                {item.label}
              </Link>
            ))}
            <div className="mt-2 border-t pt-2">
              {user ? (
                <>
                  <Link to="/dashboard" onClick={close} className="flex items-center gap-2 rounded-md px-3 py-2.5 text-sm hover:bg-muted">
                    <LayoutDashboard className="size-4" aria-hidden="true" /> Dashboard
                  </Link>
                  <Link to="/account" onClick={close} className="flex items-center gap-2 rounded-md px-3 py-2.5 text-sm hover:bg-muted">
                    <UserRound className="size-4" aria-hidden="true" /> Account
                  </Link>
                  {user.roles.includes("admin") && (
                    <Link to="/admin/verifications" onClick={close} className="flex items-center gap-2 rounded-md px-3 py-2.5 text-sm hover:bg-muted">
                      <ShieldCheck className="size-4" aria-hidden="true" /> Admin
                    </Link>
                  )}
                  <button type="button" onClick={signOut} className="flex w-full items-center gap-2 rounded-md px-3 py-2.5 text-left text-sm hover:bg-muted">
                    <LogOut className="size-4" aria-hidden="true" /> Sign out
                  </button>
                </>
              ) : (
                <>
                  <Link to="/login" onClick={close} className="block rounded-md px-3 py-2.5 text-sm hover:bg-muted">
                    Sign in
                  </Link>
                  <Link to="/register" onClick={close} className="block rounded-md px-3 py-2.5 text-sm font-medium text-primary hover:bg-muted">
                    Get started
                  </Link>
                </>
              )}
            </div>
          </nav>
        )}
      </header>

      <main id="main" className="flex-1">
        <Outlet />
      </main>

      <footer className="border-t bg-forest-950 text-forest-100">
        <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-10 sm:px-6 md:flex-row md:items-center md:justify-between">
          <div>
            <Logo inverted />
            <p className="mt-2 text-sm text-forest-100/70">Give Waste a New Way Forward.</p>
          </div>
          <nav aria-label="Footer" className="flex flex-wrap gap-x-6 gap-y-2 text-sm">
            <Link to="/status" className="hover:text-white">
              Platform status
            </Link>
            <a href="/api/docs" className="hover:text-white">
              API documentation
            </a>
          </nav>
        </div>
        <p className="border-t border-white/10 py-4 text-center text-xs text-forest-100/50">
          Map data © OpenStreetMap contributors
        </p>
      </footer>
      <AssistantWidget />
    </div>
  );
}
