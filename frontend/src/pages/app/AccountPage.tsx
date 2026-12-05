import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2, LogOut } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { z } from "zod";

import { FormAlert, TextField } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/features/auth/AuthProvider";
import { ChangePasswordForm } from "@/pages/auth/PasswordPages";
import { api, errorMessage } from "@/services/api";
import type { Me } from "@/types/auth";

const optional = (max: number) => z.string().trim().max(max);
const profileSchema = z.object({
  full_name: z.string().trim().min(1, "Enter your name.").max(200),
  phone: optional(32).regex(/^[0-9+()\-\s]*$/, "Use digits, spaces and + ( ) - only."),
  address_line: optional(500),
  city: optional(120),
  region: optional(120),
  postal_code: optional(20),
  country: z.string().trim().refine((v) => v === "" || /^[A-Za-z]{2}$/.test(v), "Use a 2-letter country code, e.g. IN."),
});
type ProfileValues = z.infer<typeof profileSchema>;

function ProfileForm({ user, onSaved }: { user: Me; onSaved: (me: Me) => void }) {
  const p = user.profile;
  const [status, setStatus] = useState<{ tone: "error" | "success"; text: string } | null>(null);
  const { register, handleSubmit, formState } = useForm<ProfileValues>({
    resolver: zodResolver(profileSchema),
    defaultValues: {
      full_name: p?.full_name ?? "",
      phone: p?.phone ?? "",
      address_line: p?.address_line ?? "",
      city: p?.city ?? "",
      region: p?.region ?? "",
      postal_code: p?.postal_code ?? "",
      country: p?.country ?? "",
    },
  });

  const onSubmit = handleSubmit(async (values) => {
    setStatus(null);
    // Empty strings clear a field.
    const body = Object.fromEntries(Object.entries(values).map(([k, v]) => [k, v === "" ? null : v]));
    try {
      const { data } = await api.patch<Me>("/profiles/me", body);
      onSaved(data);
      setStatus({ tone: "success", text: "Profile saved." });
    } catch (err) {
      setStatus({ tone: "error", text: errorMessage(err) });
    }
  });

  const e = formState.errors;
  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4">
      {status && <FormAlert tone={status.tone}>{status.text}</FormAlert>}
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label="Full name" autoComplete="name" registration={register("full_name")} error={e.full_name} />
        <TextField label="Phone" type="tel" autoComplete="tel" registration={register("phone")} error={e.phone} />
      </div>
      <TextField label="Address" autoComplete="street-address" registration={register("address_line")} error={e.address_line} />
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label="City" autoComplete="address-level2" registration={register("city")} error={e.city} />
        <TextField label="State / region" autoComplete="address-level1" registration={register("region")} error={e.region} />
        <TextField label="Postal code" autoComplete="postal-code" registration={register("postal_code")} error={e.postal_code} />
        <TextField label="Country code" autoComplete="country" placeholder="IN" registration={register("country")} error={e.country} />
      </div>
      <Button type="submit" disabled={formState.isSubmitting}>
        {formState.isSubmitting && <Loader2 className="animate-spin" aria-hidden="true" />}
        Save profile
      </Button>
    </form>
  );
}

export function AccountPage() {
  const { user, setUser, logout } = useAuth();
  const navigate = useNavigate();
  const [passwordMsg, setPasswordMsg] = useState<string | null>(null);
  const [confirmAll, setConfirmAll] = useState(false);
  const [busy, setBusy] = useState(false);
  if (!user) return null;

  const signOutEverywhere = async () => {
    setBusy(true);
    try {
      await api.post("/auth/logout-all");
    } finally {
      await logout();
      navigate("/login", { replace: true });
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6 px-4 py-10 sm:px-6">
      <div>
        <h1 className="font-display text-3xl font-semibold tracking-tight text-forest-950">Account</h1>
        <p className="mt-1 text-muted-foreground">{user.email}</p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Profile</CardTitle>
          <CardDescription>Used to show nearby donations, recyclers and pickups.</CardDescription>
        </CardHeader>
        <CardContent>
          <ProfileForm user={user} onSaved={setUser} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>{user.has_password ? "Change password" : "Set a password"}</CardTitle>
          <CardDescription>
            {user.has_password
              ? "Changing your password keeps you signed in here."
              : "You sign in with Google. Add a password to also sign in with your email."}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {passwordMsg && <FormAlert tone="success">{passwordMsg}</FormAlert>}
          <ChangePasswordForm
            user={user}
            onDone={async (msg) => {
              setPasswordMsg(msg);
              setUser((await api.get<Me>("/auth/me")).data);
            }}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Sessions</CardTitle>
          <CardDescription>Sign out of EcoLoop on every browser and device, including this one.</CardDescription>
        </CardHeader>
        <CardContent>
          {confirmAll ? (
            <div className="flex flex-wrap items-center gap-3">
              <span className="text-sm">Sign out everywhere?</span>
              <Button variant="default" onClick={signOutEverywhere} disabled={busy}>
                {busy && <Loader2 className="animate-spin" aria-hidden="true" />} Yes, sign out
              </Button>
              <Button variant="ghost" onClick={() => setConfirmAll(false)} disabled={busy}>
                Cancel
              </Button>
            </div>
          ) : (
            <Button variant="outline" onClick={() => setConfirmAll(true)}>
              <LogOut aria-hidden="true" /> Sign out on all devices
            </Button>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
