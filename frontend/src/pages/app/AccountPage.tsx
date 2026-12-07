import { Loader2, LogOut } from "lucide-react";
import { useState } from "react";
import { cleanPhoneInput, nameError, PHONE_MAX_LENGTH, phoneError } from "@/utils/validation";
import { useNavigate } from "react-router-dom";

import { FormAlert } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/features/auth/AuthProvider";
import { DeleteAccountCard } from "@/features/auth/DeleteAccountCard";
import { AddRolesCard } from "@/features/onboarding/AddRolesCard";
import { VerificationBadge } from "@/features/onboarding/VerificationBadge";
import {
  EMPTY_LOCATION,
  LocationPicker,
  toLocation,
  validateLocation,
  type LocationDraft,
  type LocationErrors,
} from "@/features/onboarding/LocationPicker";
import { useOptions } from "@/features/onboarding/options";
import {
  ChoiceChips,
  hasErrors,
  NgoFields,
  OrgFields,
  orgDraftFrom,
  orgPayload,
  RecyclerFields,
  TextInput,
  validateNgo,
  validateOrg,
  validateRecycler,
  validateVolunteer,
  VolunteerFields,
  volunteerDraftFrom,
  volunteerPayload,
  type NgoDraft,
  type OrgDraft,
  type RecyclerDraft,
  type VolunteerDraft,
} from "@/features/onboarding/RoleFields";
import { ReputationCard } from "@/features/reviews/Reviews";
import { ChangePasswordForm } from "@/pages/auth/PasswordPages";
import { api, errorMessage } from "@/services/api";
import type { Me, Organization } from "@/types/auth";

type Status = { tone: "error" | "success"; text: string } | null;

function SaveButton({ busy, children = "Save" }: { busy: boolean; children?: React.ReactNode }) {
  return (
    <Button type="submit" disabled={busy}>
      {busy && <Loader2 className="animate-spin" aria-hidden="true" />}
      {children}
    </Button>
  );
}

/** Runs a save, tracks busy state and shows success/error. */
function useSaver() {
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<Status>(null);
  const run = async (fn: () => Promise<void>, success: string) => {
    setBusy(true);
    setStatus(null);
    try {
      await fn();
      setStatus({ tone: "success", text: success });
    } catch (err) {
      setStatus({ tone: "error", text: errorMessage(err) });
    } finally {
      setBusy(false);
    }
  };
  return { busy, status, setStatus, run };
}

function PersonalCard({ user, onSaved }: { user: Me; onSaved: (me: Me) => void }) {
  const [name, setName] = useState(user.profile?.full_name ?? "");
  const [phone, setPhone] = useState(user.profile?.phone ?? "");
  const [errors, setErrors] = useState<Record<string, string | undefined>>({});
  const { busy, status, run } = useSaver();

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const errs = {
      name: nameError(name),
      phone: phoneError(phone, true),
    };
    setErrors(errs);
    if (hasErrors(errs)) return;
    void run(async () => onSaved((await api.patch<Me>("/profiles/me", { full_name: name.trim(), phone: phone.trim() })).data), "Saved.");
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Personal details</CardTitle>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} noValidate className="space-y-4">
          {status && <FormAlert tone={status.tone}>{status.text}</FormAlert>}
          <div className="grid gap-4 sm:grid-cols-2">
            <TextInput id="acc-name" label="Full name" autoComplete="name" value={name} onChange={setName} error={errors.name} />
            <TextInput id="acc-phone" label="Phone" type="tel" autoComplete="tel" inputMode="tel" maxLength={PHONE_MAX_LENGTH} placeholder="98765 43210" value={phone} onChange={(v) => setPhone(cleanPhoneInput(v))} error={errors.phone} />
          </div>
          <SaveButton busy={busy} />
        </form>
      </CardContent>
    </Card>
  );
}

function LocationCard({ user, onSaved }: { user: Me; onSaved: (me: Me) => void }) {
  const p = user.profile;
  const [value, setValue] = useState<LocationDraft>(() =>
    p?.address_line && p.city && p.country
      ? { address_line: p.address_line, city: p.city, region: p.region, postal_code: p.postal_code, country: p.country, latitude: p.latitude, longitude: p.longitude }
      : { ...EMPTY_LOCATION },
  );
  const [errors, setErrors] = useState<LocationErrors>({});
  const { busy, status, run } = useSaver();

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const errs = validateLocation(value);
    setErrors(errs);
    if (hasErrors(errs)) return;
    void run(async () => onSaved((await api.patch<Me>("/profiles/me", toLocation(value))).data), "Location saved.");
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Your location</CardTitle>
        <CardDescription>Used to match you with nearby donations, recyclers and pickups.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} noValidate className="space-y-4">
          {status && <FormAlert tone={status.tone}>{status.text}</FormAlert>}
          <LocationPicker idPrefix="acc-loc" value={value} onChange={setValue} errors={errors} />
          <SaveButton busy={busy}>Save location</SaveButton>
        </form>
      </CardContent>
    </Card>
  );
}

const KIND_TITLES = { ngo: "NGO", recycler: "Recycling organization", food_business: "Food business" } as const;

function OrganizationCard({ org, onSaved }: { org: Organization; onSaved: () => Promise<void> }) {
  const { data: options } = useOptions();
  const { busy, status, run } = useSaver();
  const [ngo, setNgo] = useState<NgoDraft>(() => ({
    org: orgDraftFrom(org),
    service_radius_km: String(org.service_radius_km ?? ""),
    daily_meal_capacity: String(org.daily_meal_capacity ?? ""),
    accepted_food_categories: org.accepted_food_categories ?? [],
  }));
  const [rec, setRec] = useState<RecyclerDraft>(() => ({
    org: orgDraftFrom(org),
    service_radius_km: String(org.service_radius_km ?? ""),
    monthly_capacity_kg: String(org.monthly_capacity_kg ?? ""),
    accepted_ewaste_categories: org.accepted_ewaste_categories ?? [],
  }));
  const [biz, setBiz] = useState<OrgDraft>(() => orgDraftFrom(org));
  const [businessType, setBusinessType] = useState(org.business_type ?? "");
  const [errors, setErrors] = useState<Record<string, any>>({}); // eslint-disable-line @typescript-eslint/no-explicit-any

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    let errs: Record<string, unknown>;
    let body: Record<string, unknown>;
    if (org.kind === "ngo") {
      errs = validateNgo(ngo);
      body = { ...orgPayload(ngo.org), service_radius_km: Number(ngo.service_radius_km), daily_meal_capacity: Number(ngo.daily_meal_capacity), accepted_food_categories: ngo.accepted_food_categories };
    } else if (org.kind === "recycler") {
      errs = validateRecycler(rec);
      body = { ...orgPayload(rec.org), service_radius_km: Number(rec.service_radius_km), monthly_capacity_kg: Number(rec.monthly_capacity_kg), accepted_ewaste_categories: rec.accepted_ewaste_categories };
    } else {
      errs = { org: validateOrg(biz, { registrationRequired: false }), business_type: businessType ? undefined : "Choose a type." };
      body = { ...orgPayload(biz), business_type: businessType };
    }
    setErrors(errs);
    if (hasErrors(errs)) return;
    void run(async () => {
      await api.patch(`/organizations/${org.id}`, body);
      await onSaved();
    }, "Organization saved. Changing the name or registration number sends it back for verification.");
  };

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle>{KIND_TITLES[org.kind]}</CardTitle>
          <VerificationBadge status={org.verification_status} />
        </div>
        {org.verification_note && org.verification_status !== "verified" && (
          <CardDescription>Note from the EcoLoop team: {org.verification_note}</CardDescription>
        )}
      </CardHeader>
      <CardContent>
        {!options ? (
          <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>
        ) : (
          <form onSubmit={submit} noValidate className="space-y-5">
            {status && <FormAlert tone={status.tone}>{status.text}</FormAlert>}
            {org.kind === "ngo" && <NgoFields value={ngo} onChange={setNgo} errors={errors as ReturnType<typeof validateNgo>} foodCategories={options.food_categories} />}
            {org.kind === "recycler" && <RecyclerFields value={rec} onChange={setRec} errors={errors as ReturnType<typeof validateRecycler>} ewasteCategories={options.ewaste_categories} />}
            {org.kind === "food_business" && (
              <>
                <ChoiceChips legend="Business type" multiple={false} options={options.donor_types.filter((o) => o.value !== "individual")}
                  selected={businessType ? [businessType] : []} onChange={(v) => setBusinessType(v[0] ?? "")} error={errors.business_type} />
                <OrgFields prefix={`biz-${org.id}`} value={biz} onChange={setBiz} errors={errors.org ?? {}} registrationLabel="Business licence number (optional)" allowSameLocation={false} />
              </>
            )}
            <SaveButton busy={busy}>Save organization</SaveButton>
          </form>
        )}
      </CardContent>
    </Card>
  );
}

function VolunteerCard({ user, onSaved }: { user: Me; onSaved: (me: Me) => void }) {
  const { data: options } = useOptions();
  const [value, setValue] = useState<VolunteerDraft>(() =>
    user.volunteer ? volunteerDraftFrom(user.volunteer) : { vehicle_type: "", availability_days: [], service_radius_km: "5" },
  );
  const [errors, setErrors] = useState<ReturnType<typeof validateVolunteer>>();
  const { busy, status, run } = useSaver();

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const errs = validateVolunteer(value);
    setErrors(errs);
    if (hasErrors(errs)) return;
    void run(async () => onSaved((await api.put<Me>("/profiles/me/volunteer", volunteerPayload(value))).data), "Volunteer details saved.");
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Volunteer details</CardTitle>
      </CardHeader>
      <CardContent>
        {options && (
          <form onSubmit={submit} noValidate className="space-y-5">
            {status && <FormAlert tone={status.tone}>{status.text}</FormAlert>}
            <VolunteerFields value={value} onChange={setValue} errors={errors} vehicleTypes={options.vehicle_types} weekdays={options.weekdays} />
            <SaveButton busy={busy} />
          </form>
        )}
      </CardContent>
    </Card>
  );
}

export function AccountPage() {
  const { user, setUser, logout } = useAuth();
  const navigate = useNavigate();
  const [passwordMsg, setPasswordMsg] = useState<string | null>(null);
  const [confirmAll, setConfirmAll] = useState(false);
  const [busy, setBusy] = useState(false);
  if (!user) return null;

  const reload = async () => setUser((await api.get<Me>("/auth/me")).data);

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

      <PersonalCard user={user} onSaved={setUser} />
      <LocationCard user={user} onSaved={setUser} />
      {user.organizations.map((org) => (
        <OrganizationCard key={org.id} org={org} onSaved={reload} />
      ))}
      {user.roles.includes("volunteer") && <VolunteerCard user={user} onSaved={setUser} />}
      <ReputationCard userId={user.id} isDonor={user.roles.includes("food_donor")} isCitizen={user.roles.includes("citizen")}
        orgs={user.organizations.filter((o) => o.kind === "ngo" || o.kind === "recycler").map((o) => ({ id: o.id, name: o.name }))} />
      <AddRolesCard user={user} onSaved={setUser} />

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
              await reload();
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
              <Button onClick={signOutEverywhere} disabled={busy}>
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

      <DeleteAccountCard user={user} />
    </div>
  );
}
