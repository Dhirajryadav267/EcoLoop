import { Loader2, MailCheck } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { AuthCard, FormAlert } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/features/auth/AuthProvider";
import { api, errorMessage } from "@/services/api";
import type { Me } from "@/types/auth";

/** Opened from the confirmation email. Works whether or not the user is signed in. */
export function VerifyEmailPage() {
  const [params] = useSearchParams();
  const token = params.get("token");
  const { user, setUser } = useAuth();
  const [state, setState] = useState<"working" | "done" | "error">(token ? "working" : "error");
  const [message, setMessage] = useState<string | null>(token ? null : "This page needs the link from your confirmation email.");
  const started = useRef(false);

  useEffect(() => {
    if (!token || started.current) return;
    started.current = true; // the link is single-use; don't submit twice
    api.post<{ message: string }>("/auth/email/verify", { token })
      .then(async ({ data }) => {
        setMessage(data.message);
        setState("done");
        if (user) setUser((await api.get<Me>("/auth/me")).data);
      })
      .catch((err) => {
        setMessage(errorMessage(err));
        setState("error");
      });
  }, [token, user, setUser]);

  return (
    <AuthCard title="Confirm your email">
      {state === "working" && <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Confirming…</p>}
      {state === "done" && (
        <div className="space-y-4">
          <FormAlert tone="success"><span className="inline-flex items-center gap-1.5"><MailCheck className="size-4" aria-hidden="true" /> {message}</span></FormAlert>
          <Button asChild className="w-full"><Link to={user ? "/dashboard" : "/login"}>{user ? "Go to your dashboard" : "Sign in"}</Link></Button>
        </div>
      )}
      {state === "error" && (
        <div className="space-y-4">
          <FormAlert>{message}</FormAlert>
          <p className="text-sm text-muted-foreground">Signed in? You can request a new link from your dashboard.</p>
          <Button asChild variant="outline" className="w-full"><Link to={user ? "/dashboard" : "/login"}>Continue</Link></Button>
        </div>
      )}
    </AuthCard>
  );
}

/** Dashboard banner for accounts whose email isn't confirmed yet. */
export function ConfirmEmailBanner() {
  const { user } = useAuth();
  const [status, setStatus] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  if (!user || user.email_verified) return null;
  const resend = async () => {
    setBusy(true);
    try {
      const { data } = await api.post<{ message: string }>("/auth/email/resend");
      setStatus({ tone: "success", text: data.message });
    } catch (err) {
      setStatus({ tone: "error", text: errorMessage(err) });
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
      <p>
        <strong>Confirm your email address.</strong> We sent a link to {user.email}. Confirming lets you recover your account if you forget your password.
        {status && <span className={status.tone === "error" ? " block text-red-800" : " block text-forest-800"}>{status.text}</span>}
      </p>
      <Button size="sm" variant="outline" onClick={resend} disabled={busy}>
        {busy && <Loader2 className="animate-spin" aria-hidden="true" />} Resend link
      </Button>
    </div>
  );
}
