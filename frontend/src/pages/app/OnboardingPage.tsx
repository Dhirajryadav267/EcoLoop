import { Check, Loader2 } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { AuthCard, FormAlert } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { useAuth } from "@/features/auth/AuthProvider";
import { api, errorMessage } from "@/services/api";
import { SELF_SERVICE_ROLES, type Me, type Role } from "@/types/auth";
import { cn } from "@/utils/cn";

export function OnboardingPage() {
  const { user, setUser } = useAuth();
  const navigate = useNavigate();
  const [roles, setRoles] = useState<Role[]>([]);
  const [name, setName] = useState(user?.profile?.full_name ?? "");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const toggle = (role: Role) =>
    setRoles((current) => (current.includes(role) ? current.filter((r) => r !== role) : [...current, role]));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!roles.length) return setError("Choose at least one way you'll use EcoLoop.");
    if (!name.trim()) return setError("Enter your name.");
    setError(null);
    setSaving(true);
    try {
      const { data } = await api.post<Me>("/auth/onboarding", { roles, full_name: name.trim() });
      setUser(data);
      navigate("/dashboard", { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <AuthCard title="How will you use EcoLoop?" subtitle="Choose one or more. Organization roles are verified before partner features unlock.">
      <form onSubmit={submit} noValidate className="space-y-5">
        {error && <FormAlert>{error}</FormAlert>}
        <div className="space-y-1.5">
          <Label htmlFor="onboarding-name">Your name</Label>
          <Input id="onboarding-name" value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" />
        </div>
        <fieldset className="space-y-2">
          <legend className="mb-2 text-sm font-medium">Your roles</legend>
          {SELF_SERVICE_ROLES.map(({ role, label, description }) => {
            const selected = roles.includes(role);
            return (
              <label
                key={role}
                className={cn(
                  "flex cursor-pointer items-start gap-3 rounded-lg border p-3 transition-colors",
                  selected ? "border-forest-600 bg-forest-50" : "hover:bg-muted",
                )}
              >
                <input type="checkbox" className="sr-only" checked={selected} onChange={() => toggle(role)} />
                <span
                  aria-hidden="true"
                  className={cn(
                    "mt-0.5 flex size-5 shrink-0 items-center justify-center rounded border",
                    selected ? "border-forest-700 bg-forest-700 text-white" : "border-input bg-card",
                  )}
                >
                  {selected && <Check className="size-3.5" />}
                </span>
                <span>
                  <span className="block text-sm font-medium">{label}</span>
                  <span className="block text-xs text-muted-foreground">{description}</span>
                </span>
              </label>
            );
          })}
        </fieldset>
        <Button type="submit" className="w-full" disabled={saving}>
          {saving && <Loader2 className="animate-spin" aria-hidden="true" />}
          Continue
        </Button>
      </form>
    </AuthCard>
  );
}
