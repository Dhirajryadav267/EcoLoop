import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2 } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { AuthCard, FormAlert, TextField } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { homeFor, useAuth } from "@/features/auth/AuthProvider";
import { GoogleButton } from "@/features/auth/GoogleButton";
import { registerSchema, type RegisterValues } from "@/features/auth/schemas";
import { api, errorMessage } from "@/services/api";
import type { SessionResponse } from "@/types/auth";

export function RegisterPage() {
  const [params] = useSearchParams();
  const next = params.get("next");
  const navigate = useNavigate();
  const { acceptSession } = useAuth();
  const [serverError, setServerError] = useState<string | null>(null);
  const { register, handleSubmit, formState } = useForm<RegisterValues>({ resolver: zodResolver(registerSchema) });

  const onSubmit = handleSubmit(async ({ confirm: _confirm, ...values }) => {
    setServerError(null);
    try {
      const { data } = await api.post<SessionResponse>("/auth/register", values);
      acceptSession(data);
      navigate(homeFor(data.user, next), { replace: true });
    } catch (err) {
      setServerError(errorMessage(err));
    }
  });

  return (
    <AuthCard
      title="Create your account"
      subtitle="Join EcoLoop to rescue food and recycle electronics responsibly."
      footer={
        <>
          Already have an account?{" "}
          <Link to="/login" className="font-medium text-primary hover:underline">
            Sign in
          </Link>
        </>
      }
    >
      <GoogleButton next={next ?? "/onboarding"} />
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        {serverError && <FormAlert>{serverError}</FormAlert>}
        <TextField label="Full name" autoComplete="name" registration={register("full_name")} error={formState.errors.full_name} />
        <TextField label="Email" type="email" autoComplete="email" registration={register("email")} error={formState.errors.email} />
        <TextField
          label="Password"
          type="password"
          autoComplete="new-password"
          registration={register("password")}
          error={formState.errors.password}
          hint="At least 8 characters. A short phrase is easier to remember and harder to guess."
        />
        <TextField
          label="Confirm password"
          type="password"
          autoComplete="new-password"
          registration={register("confirm")}
          error={formState.errors.confirm}
        />
        <Button type="submit" className="w-full" disabled={formState.isSubmitting}>
          {formState.isSubmitting && <Loader2 className="animate-spin" aria-hidden="true" />}
          Create account
        </Button>
      </form>
    </AuthCard>
  );
}
