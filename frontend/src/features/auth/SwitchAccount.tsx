import { Loader2, LogOut } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { useAuth } from "@/features/auth/AuthProvider";
import { cn } from "@/utils/cn";

/** Sign out and go to the sign-in page (keeps `next` so the user lands where they meant to). */
export function useSwitchAccount() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true);
    try {
      await logout();
    } finally {
      setBusy(false);
      navigate("/login", { replace: true });
    }
  };
  return { busy, run };
}

/** "Signed in as … · Use a different account" line for setup pages. */
export function SwitchAccountNote({ className }: { className?: string }) {
  const { user } = useAuth();
  const { busy, run } = useSwitchAccount();
  if (!user) return null;
  return (
    <p className={cn("flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-muted-foreground", className)}>
      <span>Signed in as <span className="font-medium text-foreground">{user.email}</span></span>
      <span aria-hidden="true">·</span>
      <button type="button" onClick={run} disabled={busy} className="inline-flex items-center gap-1 font-medium text-forest-700 underline-offset-4 hover:underline disabled:opacity-60">
        {busy ? <Loader2 className="size-3.5 animate-spin" aria-hidden="true" /> : <LogOut className="size-3.5" aria-hidden="true" />}
        Use a different account
      </button>
    </p>
  );
}

/** Shown on /login and /register when an unfinished account is still signed in. */
export function PendingSessionCard({ onContinue }: { onContinue: () => void }) {
  const { user } = useAuth();
  const { busy, run } = useSwitchAccount();
  if (!user) return null;
  return (
    <div className="mx-auto w-full max-w-md px-4 py-12 sm:py-16">
      <div className="rounded-2xl border bg-card p-6 shadow-sm sm:p-8">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-forest-950">You're still signed in</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          <span className="font-medium text-foreground">{user.email}</span> hasn't finished setting up yet. Continue with this account, or sign out to use another one.
        </p>
        <div className="mt-6 grid gap-2">
          <Button onClick={onContinue}>Continue setup</Button>
          <Button variant="outline" onClick={run} disabled={busy}>
            {busy ? <Loader2 className="animate-spin" aria-hidden="true" /> : <LogOut aria-hidden="true" />} Sign out and use another account
          </Button>
        </div>
      </div>
    </div>
  );
}
