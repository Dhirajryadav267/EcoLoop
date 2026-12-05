import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2 } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { AuthCard, FormAlert, TextField } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { homeFor, useAuth } from "@/features/auth/AuthProvider";
import { GoogleButton } from "@/features/auth/GoogleButton";
import { loginSchema, type LoginValues } from "@/features/auth/schemas";
import { api, errorMessage } from "@/services/api";
import type { SessionResponse } from "@/types/auth";

const GOOGLE_ERRORS: Record<string, string> = {
  google_cancelled: "Google sign-in was cancelled.",
  google_state: "Google sign-in expired or was interrupted. Please try again.",
  google_exchange: "We couldn't reach Google. Please try again.",
  google_token: "Google sign-in couldn't be verified. Please try again.",
  google_email_unverified: "Your Google account's email address isn't verified.",
  google_admin_blocked: "For security, administrator accounts on this email domain sign in with their email and password.",
  google_unavailable: "Google sign-in isn't available right now. Use your email and password.",
  account_disabled: "This account has been disabled.",
  account_deleted: "This account was deleted. Contact the EcoLoop team within 30 days of deletion to restore it.",
  rate_limited: "Too many attempts. Please wait a few minutes and try again.",
};

export function LoginPage() {
  const [params] = useSearchParams();
  const next = params.get("next");
  const navigate = useNavigate();
  const { acceptSession } = useAuth();
  const [serverError, setServerError] = useState<string | null>(() => {
    const code = params.get("error");
    return code ? (GOOGLE_ERRORS[code] ?? "Sign-in failed. Please try again.") : null;
  });

  const { register, handleSubmit, formState } = useForm<LoginValues>({ resolver: zodResolver(loginSchema) });

  const onSubmit = handleSubmit(async (values) => {
    setServerError(null);
    try {
      const { data } = await api.post<SessionResponse>("/auth/login", values);
      acceptSession(data);
      navigate(homeFor(data.user, next), { replace: true });
    } catch (err) {
      setServerError(errorMessage(err));
    }
  });

  return (
    <AuthCard
      title="Welcome back"
      subtitle="Sign in to manage donations, collections and pickups."
      footer={
        <>
          New to EcoLoop?{" "}
          <Link to={`/register${next ? `?next=${encodeURIComponent(next)}` : ""}`} className="font-medium text-primary hover:underline">
            Create an account
          </Link>
        </>
      }
    >
      <GoogleButton next={next} />
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        {serverError && <FormAlert>{serverError}</FormAlert>}
        <TextField label="Email" type="email" autoComplete="email" registration={register("email")} error={formState.errors.email} />
        <TextField
          label="Password"
          type="password"
          autoComplete="current-password"
          registration={register("password")}
          error={formState.errors.password}
        />
        <div className="flex justify-end">
          <Link to="/forgot-password" className="text-sm text-primary hover:underline">
            Forgot password?
          </Link>
        </div>
        <Button type="submit" className="w-full" disabled={formState.isSubmitting}>
          {formState.isSubmitting && <Loader2 className="animate-spin" aria-hidden="true" />}
          Sign in
        </Button>
      </form>
    </AuthCard>
  );
}
