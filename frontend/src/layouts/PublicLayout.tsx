import { ArrowRight, LayoutDashboard, LogOut, Menu, X } from "lucide-react";
import { Suspense, useState } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";

import { Logo } from "@/components/Logo";
import { Button } from "@/components/ui/button";
import { AssistantWidget } from "@/features/assistant/AssistantWidget";
import { useAuth } from "@/features/auth/AuthProvider";
import { PageLoading } from "@/features/auth/RequireAuth";
import { useSwitchAccount } from "@/features/auth/SwitchAccount";
import { Footer } from "@/layouts/Footer";
import { cn } from "@/utils/cn";

const NAV = [
  { to: "/food-rescue", label: "Food rescue" },
  { to: "/e-waste", label: "E-waste" },
  { to: "/#how-it-works", label: "How it works" },
  { to: "/#impact", label: "Impact" },
];

/** Marketing pages: transparent-feel header, rich footer. */
export function PublicLayout() {
  const [open, setOpen] = useState(false);
  const { user, status } = useAuth();
  const signOut = useSwitchAccount();
  const close = () => setOpen(false);

  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-card focus:px-3 focus:py-2">
        Skip to content
      </a>
      <header className="sticky z-40 border-b border-border/60 bg-background/80 backdrop-blur-md" style={{ top: "env(safe-area-inset-top, 0px)" }}>
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
          <Link to="/" aria-label="EcoLoop home" className="text-forest-900"><Logo /></Link>
          <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
            {NAV.map((item) => (
              <NavLink key={item.to} to={item.to}
                className={({ isActive }) => cn("rounded-full px-4 py-2 text-sm font-medium transition-colors hover:bg-forest-50 hover:text-forest-900",
                  isActive && !item.to.includes("#") ? "bg-forest-50 text-forest-900" : "text-muted-foreground")}>
                {item.label}
              </NavLink>
            ))}
          </nav>
          <div className="hidden items-center gap-2 md:flex">
            {status === "loading" ? null : user ? (
              <>
                <Button size="sm" variant="ghost" className="rounded-full" onClick={signOut.run} disabled={signOut.busy}>
                  <LogOut aria-hidden="true" /> Sign out
                </Button>
                <Button asChild size="sm" className="rounded-full px-4">
                  <Link to="/dashboard"><LayoutDashboard aria-hidden="true" /> Open EcoLoop</Link>
                </Button>
              </>
            ) : (
              <>
                <Button asChild variant="ghost" size="sm" className="rounded-full"><Link to="/login">Sign in</Link></Button>
                <Button asChild size="sm" className="rounded-full px-4"><Link to="/register">Get started <ArrowRight aria-hidden="true" /></Link></Button>
              </>
            )}
          </div>
          <button type="button" className="rounded-md p-2 hover:bg-muted md:hidden" aria-expanded={open} aria-controls="mobile-nav"
            aria-label={open ? "Close menu" : "Open menu"} onClick={() => setOpen((v) => !v)}>
            {open ? <X className="size-5" /> : <Menu className="size-5" />}
          </button>
        </div>
        {open && (
          <nav id="mobile-nav" aria-label="Main" className="border-t bg-background px-4 pb-5 pt-2 md:hidden">
            {NAV.map((item) => (
              <Link key={item.to} to={item.to} onClick={close} className="block rounded-lg px-3 py-3 text-base font-medium hover:bg-muted">{item.label}</Link>
            ))}
            <div className="mt-3 grid gap-2 border-t pt-4">
              {user ? (
                <>
                  <Button asChild onClick={close}><Link to="/dashboard">Open EcoLoop</Link></Button>
                  <Button variant="outline" disabled={signOut.busy} onClick={() => { close(); void signOut.run(); }}>Sign out</Button>
                </>
              ) : (
                <>
                  <Button asChild onClick={close}><Link to="/register">Get started</Link></Button>
                  <Button asChild variant="outline" onClick={close}><Link to="/login">Sign in</Link></Button>
                </>
              )}
            </div>
          </nav>
        )}
      </header>
      <main id="main" className="flex-1"><Suspense fallback={<PageLoading />}><Outlet /></Suspense></main>
      <Footer />
      <AssistantWidget />
    </div>
  );
}
