import { zodResolver } from "@hookform/resolvers/zod";
import { SwitchAccountNote } from "@/features/auth/SwitchAccount";
import { Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { AuthCard, FormAlert, TextField } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { homeFor, useAuth } from "@/features/auth/AuthProvider";
import { useProviders } from "@/features/auth/GoogleButton";
import {
  changePasswordSchema,
  forgotSchema,
  resetSchema,
  type ChangePasswordValues,
  type ForgotValues,
  type ResetValues,
} from "@/features/auth/schemas";
import { api, errorMessage } from "@/services/api";
import type { Me } from "@/types/auth";

export function ForgotPasswordPage() {
  const [done, setDone] = useState<string | null>(null);
  const [serverError, setServerError] = useState<string | null>(null);
  const { data: providers } = useProviders();
  const { register, handleSubmit, formState } = useForm<ForgotValues>({ resolver: zodResolver(forgotSchema) });

  const onSubmit = handleSubmit(async (values) => {
    setServerError(null);
    try {
      const { data } = await api.post<{ message: string }>("/auth/password/forgot", values);
      setDone(data.message);
    } catch (err) {
      setServerError(errorMessage(err));
    }
  });

  return (
    <AuthCard
      title="Reset your password"
      subtitle="Enter your account's email and we'll send you a link to choose a new password."
      footer={
        <Link to="/login" className="font-medium text-primary hover:underline">
          Back to sign in
        </Link>
      }
    >
      {providers && !providers.password_reset_email && (
        <div className="mb-4">
          <FormAlert>
            Password reset emails aren't available yet. If you signed up with Google, use “Continue with Google”.
            Otherwise, contact the EcoLoop team.
          </FormAlert>
        </div>
      )}
      {done ? (
        <FormAlert tone="success">{done}</FormAlert>
      ) : (
        <form onSubmit={onSubmit} noValidate className="space-y-4">
          {serverError && <FormAlert>{serverError}</FormAlert>}
          <TextField label="Email" type="email" autoComplete="email" registration={register("email")} error={formState.errors.email} />
          <Button type="submit" className="w-full" disabled={formState.isSubmitting || providers?.password_reset_email === false}>
            {formState.isSubmitting && <Loader2 className="animate-spin" aria-hidden="true" />}
            Send reset link
          </Button>
        </form>
      )}
    </AuthCard>
  );
}

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const token = params.get("token");
  const [done, setDone] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);
  const { register, handleSubmit, formState } = useForm<ResetValues>({ resolver: zodResolver(resetSchema) });

  const onSubmit = handleSubmit(async ({ new_password }) => {
    setServerError(null);
    try {
      await api.post("/auth/password/reset", { token, new_password });
      setDone(true);
    } catch (err) {
      setServerError(errorMessage(err));
    }
  });

  if (!token) {
    return (
      <AuthCard title="Reset link missing">
        <FormAlert>This page needs the link from your reset email.</FormAlert>
        <Button asChild className="mt-4 w-full">
          <Link to="/forgot-password">Request a new link</Link>
        </Button>
      </AuthCard>
    );
  }

  return (
    <AuthCard title="Choose a new password">
      {done ? (
        <>
          <FormAlert tone="success">Your password has been reset. You've been signed out on all devices.</FormAlert>
          <Button asChild className="mt-4 w-full">
            <Link to="/login">Sign in</Link>
          </Button>
        </>
      ) : (
        <form onSubmit={onSubmit} noValidate className="space-y-4">
          {serverError && <FormAlert>{serverError}</FormAlert>}
          <TextField label="New password" type="password" autoComplete="new-password" registration={register("new_password")} error={formState.errors.new_password} />
          <TextField label="Confirm new password" type="password" autoComplete="new-password" registration={register("confirm")} error={formState.errors.confirm} />
          <Button type="submit" className="w-full" disabled={formState.isSubmitting}>
            {formState.isSubmitting && <Loader2 className="animate-spin" aria-hidden="true" />}
            Reset password
          </Button>
        </form>
      )}
    </AuthCard>
  );
}

/** Change-password form, shared by the forced first-sign-in page and Account. */
export function ChangePasswordForm({ user, onDone }: { user: Me; onDone: (msg: string) => void }) {
  const [serverError, setServerError] = useState<string | null>(null);
  const { register, handleSubmit, formState, reset } = useForm<ChangePasswordValues>({
    resolver: zodResolver(changePasswordSchema),
    defaultValues: { current_password: "", new_password: "", confirm: "" },
  });

  const onSubmit = handleSubmit(async ({ current_password, new_password }) => {
    setServerError(null);
    try {
      const { data } = await api.post<{ message: string }>("/auth/password/change", {
        current_password: user.has_password ? current_password : null,
        new_password,
      });
      reset();
      onDone(data.message);
    } catch (err) {
      setServerError(errorMessage(err));
    }
  });

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4">
      {serverError && <FormAlert>{serverError}</FormAlert>}
      {user.has_password && (
        <TextField label="Current password" type="password" autoComplete="current-password" registration={register("current_password")} error={formState.errors.current_password} />
      )}
      <TextField label="New password" type="password" autoComplete="new-password" registration={register("new_password")} error={formState.errors.new_password} />
      <TextField label="Confirm new password" type="password" autoComplete="new-password" registration={register("confirm")} error={formState.errors.confirm} />
      <Button type="submit" disabled={formState.isSubmitting}>
        {formState.isSubmitting && <Loader2 className="animate-spin" aria-hidden="true" />}
        {user.has_password ? "Change password" : "Set password"}
      </Button>
    </form>
  );
}

/** Accounts created with a temporary password land here first. */
export function SetPasswordPage() {
  const { user, setUser } = useAuth();
  const navigate = useNavigate();
  if (!user) return null;
  return (
    <AuthCard
      title="Set your own password"
      subtitle="Your account was created with a temporary password. Choose a new one to continue."
      footer={<SwitchAccountNote className="justify-center" />}
    >
      <ChangePasswordForm
        user={user}
        onDone={async () => {
          const me = (await api.get<Me>("/auth/me")).data;
          setUser(me);
          navigate(homeFor(me), { replace: true });
        }}
      />
    </AuthCard>
  );
}

/** Google sign-in returns here; the refresh cookie is already set. */
export function AuthCallbackPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  // AuthProvider restores the session from the cookie on load; just wait for it.
  const { status, user } = useAuth();
  const failed = status === "anonymous";

  useEffect(() => {
    if (status === "authenticated" && user) navigate(homeFor(user, params.get("next")), { replace: true });
  }, [status, user, navigate, params]);

  return (
    <AuthCard title={failed ? "Sign-in didn't complete" : "Signing you in…"}>
      {failed ? (
        <Button asChild className="w-full">
          <Link to="/login">Back to sign in</Link>
        </Button>
      ) : (
        <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status">
          <Loader2 className="size-4 animate-spin" aria-hidden="true" /> One moment…
        </p>
      )}
    </AuthCard>
  );
}
