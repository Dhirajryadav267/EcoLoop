import { Leaf, Recycle, ShieldCheck, UtensilsCrossed } from "lucide-react";
import { Link } from "react-router-dom";

import { Logo } from "@/components/Logo";
import { useAuth } from "@/features/auth/AuthProvider";

const COLUMNS: { title: string; links: { to: string; label: string }[] }[] = [
  {
    title: "Platform",
    links: [
      { to: "/food-rescue", label: "Food rescue" },
      { to: "/e-waste", label: "E-waste recycling" },
      { to: "/#how-it-works", label: "How it works" },
      { to: "/#impact", label: "Impact" },
    ],
  },
  {
    title: "Get involved",
    links: [
      { to: "/register", label: "Donate surplus food" },
      { to: "/register", label: "Recycle electronics" },
      { to: "/register", label: "Register your NGO" },
      { to: "/register", label: "Become a volunteer" },
    ],
  },
  {
    title: "Account",
    links: [
      { to: "/login", label: "Sign in" },
      { to: "/register", label: "Create an account" },
      { to: "/forgot-password", label: "Reset password" },
      { to: "/#faq", label: "Questions" },
    ],
  },
];

export function Footer() {
  const { user } = useAuth();
  const year = new Date().getFullYear();
  return (
    <footer className="relative overflow-hidden bg-forest-950 text-forest-100">
      <div aria-hidden="true" className="pointer-events-none absolute -left-40 -top-40 size-[30rem] rounded-full bg-lime-300/10 blur-3xl" />
      <div className="relative mx-auto max-w-7xl px-4 pb-8 pt-14 sm:px-6 lg:px-8">
        <div className="grid gap-10 lg:grid-cols-[1.3fr_2fr]">
          <div className="max-w-sm">
            <Link to="/" aria-label="EcoLoop home" className="text-white"><Logo inverted /></Link>
            <p className="mt-4 font-display text-xl text-white">Give Waste a New Way Forward.</p>
            <p className="mt-3 text-sm leading-relaxed text-forest-100/70">
              EcoLoop connects surplus food with the people who need it and gives unwanted electronics a responsible path to recycling.
            </p>
            <ul className="mt-6 flex flex-wrap gap-2 text-xs">
              {[[UtensilsCrossed, "Food rescue"], [Recycle, "E-waste"], [ShieldCheck, "Verified partners"], [Leaf, "Circular economy"]].map(([Icon, label]) => {
                const I = Icon as typeof Leaf;
                return (
                  <li key={label as string} className="inline-flex items-center gap-1.5 rounded-full border border-white/15 px-3 py-1 text-forest-100/80">
                    <I className="size-3.5 text-lime-300" aria-hidden="true" /> {label as string}
                  </li>
                );
              })}
            </ul>
          </div>
          <div className="grid grid-cols-2 gap-8 sm:grid-cols-3">
            {COLUMNS.map((col) => (
              <nav key={col.title} aria-label={col.title}>
                <p className="text-sm font-semibold text-white">{col.title}</p>
                <ul className="mt-4 space-y-3 text-sm">
                  {col.links.map((l) => (
                    <li key={l.label}>
                      <Link to={user && l.to === "/register" ? "/dashboard" : l.to} className="text-forest-100/70 transition-colors hover:text-lime-200">
                        {l.label}
                      </Link>
                    </li>
                  ))}
                </ul>
              </nav>
            ))}
          </div>
        </div>
        <div className="mt-12 flex flex-col gap-3 border-t border-white/10 pt-6 text-xs text-forest-100/55 sm:flex-row sm:items-center sm:justify-between">
          <p>© {year} EcoLoop. Built for communities, NGOs and recyclers.</p>
          <p>
            Maps © <a href="https://www.openstreetmap.org/copyright" className="underline hover:text-lime-200" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors.
            EcoLoop never certifies food safety; partners check food on collection.
          </p>
        </div>
      </div>
    </footer>
  );
}
