import { Loader2 } from "lucide-react";
import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";

import { useAuth } from "@/features/auth/AuthProvider";

interface Props {
  children: ReactNode;
  /** Allow users who still need to set a password / finish onboarding. */
  allowPending?: "password" | "onboarding";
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
export function RequireAuth({ children, allowPending }: Props) {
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
  return <>{children}</>;
}

/** For login/register pages: signed-in users go straight to the app. */
export function RedirectIfAuthenticated({ children }: { children: ReactNode }) {
  const { status, user } = useAuth();
  if (status === "loading") return <FullPageSpinner />;
  if (user) return <Navigate to="/dashboard" replace />;
  return <>{children}</>;
}
