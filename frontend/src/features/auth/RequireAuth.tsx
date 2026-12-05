import { Loader2 } from "lucide-react";
import type { ReactNode } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";

import { homeFor, useAuth } from "@/features/auth/AuthProvider";
import { PendingSessionCard } from "@/features/auth/SwitchAccount";
import type { Role } from "@/types/auth";

interface Props {
  children: ReactNode;
  /** Allow users who still need to set a password / finish onboarding. */
  allowPending?: "password" | "onboarding";
  /** Show a "no access" message unless the user has this role. */
  role?: Role;
}

/** Placeholder while a page's code loads, shown inside the layout. */
export function PageLoading() {
  return (
    <div className="mx-auto max-w-6xl animate-pulse space-y-4 px-4 py-8 sm:px-6" role="status" aria-live="polite">
      <div className="h-8 w-56 rounded-lg bg-muted" />
      <div className="h-4 w-80 max-w-full rounded bg-muted" />
      <div className="grid gap-4 pt-2 sm:grid-cols-3">
        <div className="h-28 rounded-xl bg-muted" />
        <div className="h-28 rounded-xl bg-muted" />
        <div className="h-28 rounded-xl bg-muted" />
      </div>
      <div className="h-64 rounded-xl bg-muted" />
      <span className="sr-only">Loading…</span>
    </div>
  );
}

export function FullPageSpinner() {
  return (
    <div className="flex min-h-[50vh] items-center justify-center" role="status">
      <Loader2 className="size-6 animate-spin text-forest-700" aria-hidden="true" />
      <span className="sr-only">Loading…</span>
    </div>
  );
}

/** Route guard for convenience only; the API enforces every permission. */
export function RequireAuth({ children, allowPending, role }: Props) {
  const { status, user } = useAuth();
  const location = useLocation();

  if (status === "loading") return <FullPageSpinner />;
  if (!user) {
    const next = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?next=${next}`} replace />;
  }
  if (user.must_change_password && allowPending !== "password") return <Navigate to="/set-password" replace />;
  if (!user.must_change_password && !user.onboarding_completed && !allowPending) {
    return <Navigate to="/onboarding" replace />;
  }
  if (role && !user.roles.includes(role)) {
    return (
      <div className="mx-auto max-w-md px-4 py-20 text-center">
        <h1 className="font-display text-2xl font-semibold text-forest-950">No access</h1>
        <p className="mt-2 text-muted-foreground">Your account doesn't have permission to view this page.</p>
      </div>
    );
  }
  return <>{children}</>;
}

/** For login/register pages: signed-in users go straight to the app. */
export function RedirectIfAuthenticated({ children }: { children: ReactNode }) {
  const { status, user } = useAuth();
  const navigate = useNavigate();
  if (status === "loading") return <FullPageSpinner />;
  if (user) {
    // An unfinished account must not trap the browser: offer to sign out instead.
    if (user.must_change_password || !user.onboarding_completed) {
      return <PendingSessionCard onContinue={() => navigate(homeFor(user), { replace: true })} />;
    }
    return <Navigate to="/dashboard" replace />;
  }
  return <>{children}</>;
}
