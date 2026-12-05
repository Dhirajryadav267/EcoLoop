import { Menu, X } from "lucide-react";
import { useState } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";

import { Logo } from "@/components/Logo";
import { cn } from "@/utils/cn";

const NAV = [
  { to: "/#food-rescue", label: "Food rescue" },
  { to: "/#e-waste", label: "E-waste" },
  { to: "/#how-it-works", label: "How it works" },
];

export function PublicLayout() {
  const [open, setOpen] = useState(false);

  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-card focus:px-3 focus:py-2"
      >
        Skip to content
      </a>
      <header className="sticky top-0 z-40 border-b bg-background/85 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Link to="/" aria-label="EcoLoop home" className="text-forest-900">
            <Logo />
          </Link>
          <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
            {NAV.map((item) => (
              <Link
                key={item.to}
                to={item.to}
                className="rounded-md px-3 py-2 text-sm text-muted-foreground hover:bg-muted hover:text-foreground"
              >
                {item.label}
              </Link>
            ))}
            <NavLink
              to="/status"
              className={({ isActive }) =>
                cn(
                  "rounded-md px-3 py-2 text-sm hover:bg-muted",
                  isActive ? "text-foreground" : "text-muted-foreground hover:text-foreground",
                )
              }
            >
              Platform status
            </NavLink>
          </nav>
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
        {open && (
          <nav id="mobile-nav" aria-label="Main" className="border-t px-4 pb-4 pt-2 md:hidden">
            {[...NAV, { to: "/status", label: "Platform status" }].map((item) => (
              <Link
                key={item.to}
                to={item.to}
                onClick={() => setOpen(false)}
                className="block rounded-md px-3 py-2.5 text-sm hover:bg-muted"
              >
                {item.label}
              </Link>
            ))}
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
    </div>
  );
}
