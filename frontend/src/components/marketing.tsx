import { ArrowRight, ChevronDown, LayoutDashboard, LogIn, UserPlus } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { useAuth } from "@/features/auth/AuthProvider";
import { cn } from "@/utils/cn";

export function Eyebrow({ children, className }: { children: ReactNode; className?: string }) {
  return <p className={cn("text-sm font-semibold uppercase tracking-[0.14em] text-forest-600", className)}>{children}</p>;
}

export function SectionTitle({ eyebrow, title, intro, center, dark }: { eyebrow: string; title: ReactNode; intro?: ReactNode; center?: boolean; dark?: boolean }) {
  return (
    <div className={cn("max-w-2xl", center && "mx-auto text-center")}>
      <Eyebrow className={dark ? "text-lime-300" : undefined}>{eyebrow}</Eyebrow>
      <h2 className={cn("mt-3 font-display text-3xl font-semibold tracking-tight sm:text-4xl lg:text-5xl", dark ? "text-white" : "text-forest-950")}>{title}</h2>
      {intro && <p className={cn("mt-4 text-lg leading-relaxed", dark ? "text-forest-100/75" : "text-muted-foreground")}>{intro}</p>}
    </div>
  );
}

/**
 * Sign-in prompt for guests; a jump into the app for signed-in users.
 * `app` is where signed-in users should land (e.g. /food/donations/new).
 */
export function AuthCta({ app, appLabel, guestLabel = "Create a free account", tone = "light", className }: {
  app: string;
  appLabel: string;
  guestLabel?: string;
  tone?: "light" | "dark";
  className?: string;
}) {
  const { user, status } = useAuth();
  if (status === "loading") return <div className={cn("h-12", className)} />;
  if (user) {
    return (
      <div className={cn("flex flex-wrap gap-3", className)}>
        <Button asChild size="lg" className={cn("rounded-full", tone === "dark" && "bg-lime-300 text-forest-950 hover:bg-lime-200")}>
          <Link to={app}><LayoutDashboard aria-hidden="true" /> {appLabel}</Link>
        </Button>
      </div>
    );
  }
  const next = encodeURIComponent(app);
  return (
    <div className={cn("flex flex-wrap gap-3", className)}>
      <Button asChild size="lg" className={cn("rounded-full", tone === "dark" && "bg-lime-300 text-forest-950 hover:bg-lime-200")}>
        <Link to={`/register?next=${next}`}><UserPlus aria-hidden="true" /> {guestLabel}</Link>
      </Button>
      <Button asChild size="lg" variant="outline" className={cn("rounded-full", tone === "dark" && "border-white/30 bg-transparent text-white hover:bg-white/10")}>
        <Link to={`/login?next=${next}`}><LogIn aria-hidden="true" /> Sign in</Link>
      </Button>
    </div>
  );
}

export function CtaBand({ title, text, app, appLabel }: { title: string; text: string; app: string; appLabel: string }) {
  return (
    <section className="px-4 py-16 sm:px-6 lg:px-8">
      <div className="relative mx-auto max-w-6xl overflow-hidden rounded-3xl bg-gradient-to-br from-forest-800 via-forest-900 to-forest-950 px-6 py-12 text-center sm:px-12 sm:py-16">
        <div aria-hidden="true" className="absolute -right-24 -top-24 size-80 rounded-full bg-lime-300/20 blur-3xl" />
        <div aria-hidden="true" className="absolute -bottom-32 -left-16 size-80 rounded-full bg-emerald-400/15 blur-3xl" />
        <h2 className="relative font-display text-3xl font-semibold text-white sm:text-4xl">{title}</h2>
        <p className="relative mx-auto mt-4 max-w-xl text-forest-100/80">{text}</p>
        <AuthCta app={app} appLabel={appLabel} tone="dark" className="relative mt-8 justify-center" />
      </div>
    </section>
  );
}

export function Faq({ items }: { items: [string, string][] }) {
  return (
    <div className="divide-y rounded-2xl border bg-card">
      {items.map(([q, a]) => (
        <details key={q} className="group px-5 py-4 sm:px-6">
          <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-medium">
            {q}
            <ChevronDown className="size-5 shrink-0 text-muted-foreground transition-transform group-open:rotate-180" aria-hidden="true" />
          </summary>
          <p className="mt-3 text-sm leading-relaxed text-muted-foreground">{a}</p>
        </details>
      ))}
    </div>
  );
}

export function StepList({ steps, accent = "forest" }: { steps: { title: string; text: string; icon: typeof ArrowRight }[]; accent?: "forest" | "orange" }) {
  return (
    <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {steps.map((s, i) => (
        <li key={s.title} className="relative rounded-2xl border bg-card p-5">
          <span className={cn("flex size-11 items-center justify-center rounded-xl", accent === "forest" ? "bg-forest-100 text-forest-800" : "bg-orange-100 text-orange-800")}>
            <s.icon className="size-5" aria-hidden="true" />
          </span>
          <span className="absolute right-5 top-5 font-display text-3xl font-semibold text-border">{String(i + 1).padStart(2, "0")}</span>
          <p className="mt-4 font-semibold text-forest-950">{s.title}</p>
          <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{s.text}</p>
        </li>
      ))}
    </ol>
  );
}
