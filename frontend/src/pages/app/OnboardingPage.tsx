import { ArrowLeft, ArrowRight, Check, Loader2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { cleanPhoneInput, nameError, PHONE_MAX_LENGTH, phoneError } from "@/utils/validation";
import { useNavigate } from "react-router-dom";

import { FormAlert } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { homeFor, useAuth } from "@/features/auth/AuthProvider";
import { SwitchAccountNote } from "@/features/auth/SwitchAccount";
import {
  EMPTY_LOCATION,
  LocationPicker,
  toLocation,
  validateLocation,
  type LocationDraft,
  type LocationErrors,
} from "@/features/onboarding/LocationPicker";
import { labelFor, useOptions } from "@/features/onboarding/options";
import {
  DonorFields,
  emptyDonor,
  emptyNgo,
  emptyRecycler,
  emptyVolunteer,
  hasErrors,
  NgoFields,
  orgPayload,
  RecyclerFields,
  TextInput,
  validateDonor,
  validateNgo,
  validateRecycler,
  validateVolunteer,
  VolunteerFields,
  volunteerPayload,
  type DonorDraft,
  type NgoDraft,
  type RecyclerDraft,
  type VolunteerDraft,
} from "@/features/onboarding/RoleFields";
import { api, errorCode, errorMessage } from "@/services/api";
import { SELF_SERVICE_ROLES, type Me, type Role } from "@/types/auth";
import { cn } from "@/utils/cn";

type StepId = "about" | "password" | "location" | "roles" | "details" | "review";
const STEP_TITLES: Record<StepId, string> = {
  about: "About you",
  password: "Password",
  location: "Location",
  roles: "Roles",
  details: "Details",
  review: "Review",
};
const DETAIL_ROLES: Role[] = ["food_donor", "ngo", "recycler", "volunteer"];

export function OnboardingPage() {
  const { user, setUser } = useAuth();
  const navigate = useNavigate();
  const { data: options, isError: optionsFailed, refetch } = useOptions();

  // The account may already be set up (e.g. an earlier attempt saved but the
  // reply was lost, or setup finished in another tab). Trust the server.
  const syncWithServer = useCallback(async () => {
    const me = (await api.get<Me>("/auth/me")).data;
    setUser(me);
    if (me.onboarding_completed) navigate(homeFor(me), { replace: true });
    return me;
  }, [navigate, setUser]);
  useEffect(() => {
    syncWithServer().catch(() => undefined);
  }, [syncWithServer]);

  const [fullName, setFullName] = useState(user?.profile?.full_name ?? "");
  const [phone, setPhone] = useState(user?.profile?.phone ?? "");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [skipPassword, setSkipPassword] = useState(false);
  const [location, setLocation] = useState<LocationDraft>(() => {
    const p = user?.profile;
    return p?.latitude != null && p.longitude != null && p.address_line && p.city && p.country
      ? { address_line: p.address_line, city: p.city, region: p.region, postal_code: p.postal_code, country: p.country, latitude: p.latitude, longitude: p.longitude }
      : { ...EMPTY_LOCATION };
  });
  // Accounts re-running setup keep the roles they already chose.
  const [roles, setRoles] = useState<Role[]>(() => (user?.roles ?? []).filter((r) => r !== "admin"));
  const [donor, setDonor] = useState<DonorDraft>(emptyDonor);
  const [ngo, setNgo] = useState<NgoDraft>(emptyNgo);
  const [recycler, setRecycler] = useState<RecyclerDraft>(emptyRecycler);
  const [volunteer, setVolunteer] = useState<VolunteerDraft>(emptyVolunteer);

  const [errors, setErrors] = useState<Record<string, unknown>>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const steps = useMemo<StepId[]>(() => {
    const s: StepId[] = ["about"];
    if (user && !user.has_password) s.push("password");
    s.push("location", "roles");
    if (roles.some((r) => DETAIL_ROLES.includes(r))) s.push("details");
    s.push("review");
    return s;
  }, [user, roles]);
  const [index, setIndex] = useState(0);
  const step = steps[Math.min(index, steps.length - 1)];

  if (!user) return null;

  const validate = (id: StepId): Record<string, unknown> => {
    switch (id) {
      case "about":
        return {
          fullName: nameError(fullName),
          phone: phoneError(phone, true),
        };
      case "password":
        if (skipPassword) return {};
        return {
          password: password.length >= 8 ? undefined : "Use at least 8 characters, or choose “Skip for now”.",
          confirm: password === confirm ? undefined : "Passwords don't match.",
        };
      case "location":
        return { location: validateLocation(location) };
      case "roles":
        return { roles: roles.length ? undefined : "Choose at least one." };
      case "details":
        return {
          donor: roles.includes("food_donor") ? validateDonor(donor) : undefined,
          ngo: roles.includes("ngo") ? validateNgo(ngo) : undefined,
          recycler: roles.includes("recycler") ? validateRecycler(recycler) : undefined,
          volunteer: roles.includes("volunteer") ? validateVolunteer(volunteer) : undefined,
        };
      default:
        return {};
    }
  };

  const next = () => {
    const e = validate(step);
    setErrors(e);
    if (hasErrors(e)) return;
    setIndex((i) => i + 1);
    window.scrollTo(0, 0);
  };
  const back = () => {
    setErrors({});
    setIndex((i) => Math.max(0, i - 1));
  };

  const submit = async () => {
    setServerError(null);
    setSaving(true);
    const body: Record<string, unknown> = {
      full_name: fullName.trim(),
      phone: phone.trim(),
      password: !user.has_password && !skipPassword ? password : null,
      location: toLocation(location),
      roles,
    };
    if (roles.includes("food_donor")) {
      body.food_donor = { donor_type: donor.donor_type, business: donor.donor_type === "individual" ? null : orgPayload(donor.business) };
    }
    if (roles.includes("ngo")) {
      body.ngo = { ...orgPayload(ngo.org), service_radius_km: Number(ngo.service_radius_km), daily_meal_capacity: Number(ngo.daily_meal_capacity), accepted_food_categories: ngo.accepted_food_categories };
    }
    if (roles.includes("recycler")) {
      body.recycler = { ...orgPayload(recycler.org), service_radius_km: Number(recycler.service_radius_km), monthly_capacity_kg: Number(recycler.monthly_capacity_kg), accepted_ewaste_categories: recycler.accepted_ewaste_categories };
    }
    if (roles.includes("volunteer")) body.volunteer = volunteerPayload(volunteer);
    try {
      const { data } = await api.post<Me>("/auth/onboarding", body);
      setUser(data);
      navigate("/dashboard", { replace: true });
    } catch (err) {
      if (errorCode(err) === "already_onboarded") {
        try {
          const me = await syncWithServer();
          if (me.onboarding_completed) return;
        } catch {
          /* fall through to the message */
        }
      }
      setServerError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const e = errors as Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any

  return (
    <div className="mx-auto max-w-2xl px-4 py-10 sm:px-6">
      <p className="text-sm font-medium text-forest-700">Set up your account</p>
      <h1 className="mt-1 font-display text-3xl font-semibold tracking-tight text-forest-950">{STEP_TITLES[step]}</h1>
      <SwitchAccountNote className="mt-2" />

      <ol className="mt-5 flex gap-1.5" aria-label="Progress">
        {steps.map((s, i) => (
          <li key={s} className="flex-1">
            <span className={cn("block h-1.5 rounded-full", i <= index ? "bg-forest-700" : "bg-border")} />
            <span className="sr-only">
              {STEP_TITLES[s]} {i < index ? "(done)" : i === index ? "(current)" : ""}
            </span>
          </li>
        ))}
      </ol>
      <p className="mt-2 text-xs text-muted-foreground">
        Step {index + 1} of {steps.length}
      </p>

      <div className="mt-6 rounded-2xl border bg-card p-5 shadow-sm sm:p-7">
        {step === "about" && (
          <div className="space-y-4">
            <TextInput id="ob-name" label="Full name" autoComplete="name" value={fullName} onChange={setFullName} error={e.fullName} />
            <TextInput id="ob-phone" label="Phone number" type="tel" autoComplete="tel" inputMode="tel" maxLength={PHONE_MAX_LENGTH} placeholder="+91 98765 43210" value={phone} onChange={(v) => setPhone(cleanPhoneInput(v))} error={e.phone}
              hint="Shared only with the people coordinating your pickups or donations." />
          </div>
        )}

        {step === "password" && (
          <div className="space-y-4">
            <p className="text-sm text-muted-foreground">
              You signed in with Google. Add a password if you'd also like to sign in with <strong>{user.email}</strong> and a password.
            </p>
            {!skipPassword && (
              <>
                <TextInput id="ob-pw" label="Password" type="password" autoComplete="new-password" value={password} onChange={setPassword} error={e.password}
                  hint="At least 8 characters." />
                <TextInput id="ob-pw2" label="Confirm password" type="password" autoComplete="new-password" value={confirm} onChange={setConfirm} error={e.confirm} />
              </>
            )}
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" className="size-4 accent-forest-700" checked={skipPassword} onChange={(ev) => setSkipPassword(ev.target.checked)} />
              Skip for now. I'll keep using Google (you can add a password later in Account).
            </label>
          </div>
        )}

        {step === "location" && (
          <div className="space-y-3">
            <p className="text-sm text-muted-foreground">
              Your location is used to match you with nearby donations, NGOs, recyclers and pickups. Your exact address is only
              shared with the people handling your pickups.
            </p>
            <LocationPicker value={location} onChange={setLocation} errors={(e.location as LocationErrors) ?? {}} />
          </div>
        )}

        {step === "roles" && (
          <fieldset className="space-y-2">
            <legend className="mb-2 text-sm text-muted-foreground">Choose every way you'll use EcoLoop. NGOs and recyclers are verified before partner features unlock.</legend>
            {SELF_SERVICE_ROLES.map(({ role, label, description }) => {
              const selected = roles.includes(role);
              return (
                <label key={role} className={cn("flex cursor-pointer items-start gap-3 rounded-lg border p-3 transition-colors has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring", selected ? "border-forest-600 bg-forest-50" : "hover:bg-muted")}>
                  <input type="checkbox" className="sr-only" checked={selected}
                    onChange={() => setRoles((r) => (r.includes(role) ? r.filter((x) => x !== role) : [...r, role]))} />
                  <span aria-hidden="true" className={cn("mt-0.5 flex size-5 shrink-0 items-center justify-center rounded border", selected ? "border-forest-700 bg-forest-700 text-white" : "border-input bg-card")}>
                    {selected && <Check className="size-3.5" />}
                  </span>
                  <span>
                    <span className="block text-sm font-medium">{label}</span>
                    <span className="block text-xs text-muted-foreground">{description}</span>
                  </span>
                </label>
              );
            })}
            {e.roles && <p className="text-sm text-destructive">{e.roles}</p>}
          </fieldset>
        )}

        {step === "details" && !options && (
          optionsFailed ? (
            <FormAlert>
              Couldn't load the form options.{" "}
              <button type="button" className="underline" onClick={() => refetch()}>Try again</button>
            </FormAlert>
          ) : (
            <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>
          )
        )}
        {step === "details" && options && (
          <div className="space-y-8">
            {roles.includes("food_donor") && (
              <section aria-labelledby="sec-donor">
                <h2 id="sec-donor" className="mb-3 font-semibold">Food donor</h2>
                <DonorFields value={donor} onChange={setDonor} errors={e.donor} donorTypes={options.donor_types} />
              </section>
            )}
            {roles.includes("ngo") && (
              <section aria-labelledby="sec-ngo">
                <h2 id="sec-ngo" className="mb-3 font-semibold">NGO</h2>
                <NgoFields value={ngo} onChange={setNgo} errors={e.ngo} foodCategories={options.food_categories} />
              </section>
            )}
            {roles.includes("recycler") && (
              <section aria-labelledby="sec-rec">
                <h2 id="sec-rec" className="mb-3 font-semibold">Recycler</h2>
                <RecyclerFields value={recycler} onChange={setRecycler} errors={e.recycler} ewasteCategories={options.ewaste_categories} />
              </section>
            )}
            {roles.includes("volunteer") && (
              <section aria-labelledby="sec-vol">
                <h2 id="sec-vol" className="mb-3 font-semibold">Volunteer</h2>
                <VolunteerFields value={volunteer} onChange={setVolunteer} errors={e.volunteer} vehicleTypes={options.vehicle_types} weekdays={options.weekdays} />
              </section>
            )}
          </div>
        )}

        {step === "review" && (
          <div className="space-y-4 text-sm">
            {serverError && <FormAlert>{serverError}</FormAlert>}
            <dl className="divide-y">
              <Row label="Name">{fullName}</Row>
              <Row label="Phone">{phone}</Row>
              {!user.has_password && <Row label="Password">{skipPassword ? "Not set (Google only)" : "Will be set"}</Row>}
              <Row label="Location">{[location.address_line, location.city, location.country].filter(Boolean).join(", ")}</Row>
              <Row label="Roles">{roles.map((r) => SELF_SERVICE_ROLES.find((x) => x.role === r)?.label).join(", ")}</Row>
              {roles.includes("food_donor") && (
                <Row label="Donor">
                  {labelFor(options?.donor_types, donor.donor_type)}
                  {donor.donor_type !== "individual" && donor.business.name ? ` · ${donor.business.name}` : ""}
                </Row>
              )}
              {roles.includes("ngo") && <Row label="NGO">{ngo.org.name} · {ngo.daily_meal_capacity} meals/day · {ngo.service_radius_km} km</Row>}
              {roles.includes("recycler") && <Row label="Recycler">{recycler.org.name} · {recycler.monthly_capacity_kg} kg/month · {recycler.service_radius_km} km</Row>}
              {roles.includes("volunteer") && (
                <Row label="Volunteer">
                  {labelFor(options?.vehicle_types, volunteer.vehicle_type)} · {volunteer.availability_days.map((d) => labelFor(options?.weekdays, d)).join(", ")}
                </Row>
              )}
            </dl>
            {(roles.includes("ngo") || roles.includes("recycler")) && (
              <p className="rounded-md bg-amber-50 p-3 text-amber-900">
                Your organization will be reviewed by the EcoLoop team. You can use the rest of EcoLoop while you wait.
              </p>
            )}
          </div>
        )}

        <div className="mt-8 flex items-center justify-between gap-3">
          <Button type="button" variant="ghost" onClick={back} disabled={index === 0 || saving}>
            <ArrowLeft aria-hidden="true" /> Back
          </Button>
          {step === "review" ? (
            <Button type="button" onClick={submit} disabled={saving}>
              {saving && <Loader2 className="animate-spin" aria-hidden="true" />} Finish setup
            </Button>
          ) : (
            <Button type="button" onClick={next}>
              Continue <ArrowRight aria-hidden="true" />
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-1 py-2.5 sm:grid-cols-[8rem_1fr]">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="font-medium">{children}</dd>
    </div>
  );
}
