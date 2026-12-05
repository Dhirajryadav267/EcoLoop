import { Loader2 } from "lucide-react";
import { useState } from "react";

import { FormAlert } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useOptions } from "@/features/onboarding/options";
import {
  ChoiceChips,
  DonorFields,
  emptyDonor,
  emptyNgo,
  emptyRecycler,
  emptyVolunteer,
  hasErrors,
  NgoFields,
  orgPayload,
  RecyclerFields,
  validateDonor,
  validateNgo,
  validateRecycler,
  validateVolunteer,
  VolunteerFields,
  volunteerPayload,
} from "@/features/onboarding/RoleFields";
import { api, errorMessage } from "@/services/api";
import { SELF_SERVICE_ROLES, type Me, type Role } from "@/types/auth";

/** Add self-service roles after onboarding, with each role's details. */
export function AddRolesCard({ user, onSaved }: { user: Me; onSaved: (me: Me) => void }) {
  const { data: options } = useOptions();
  const available = SELF_SERVICE_ROLES.filter((r) => !user.roles.includes(r.role));
  const [roles, setRoles] = useState<Role[]>([]);
  const [donor, setDonor] = useState(emptyDonor);
  const [ngo, setNgo] = useState(emptyNgo);
  const [recycler, setRecycler] = useState(emptyRecycler);
  const [volunteer, setVolunteer] = useState(emptyVolunteer);
  const [errors, setErrors] = useState<Record<string, any>>({}); // eslint-disable-line @typescript-eslint/no-explicit-any
  const [status, setStatus] = useState<{ tone: "error" | "success"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  if (available.length === 0) return null;
  const has = (k: string) => user.organizations.some((o) => o.kind === k);
  const needs = {
    food_donor: roles.includes("food_donor"),
    ngo: roles.includes("ngo") && !has("ngo"),
    recycler: roles.includes("recycler") && !has("recycler"),
    volunteer: roles.includes("volunteer") && !user.volunteer,
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const errs = {
      roles: roles.length ? undefined : "Choose at least one role.",
      donor: needs.food_donor ? validateDonor(donor) : undefined,
      ngo: needs.ngo ? validateNgo(ngo) : undefined,
      recycler: needs.recycler ? validateRecycler(recycler) : undefined,
      volunteer: needs.volunteer ? validateVolunteer(volunteer) : undefined,
    };
    setErrors(errs);
    if (hasErrors(errs)) return;
    const body: Record<string, unknown> = { roles };
    if (needs.food_donor) body.food_donor = { donor_type: donor.donor_type, business: donor.donor_type === "individual" ? null : orgPayload(donor.business) };
    if (needs.ngo) body.ngo = { ...orgPayload(ngo.org), service_radius_km: Number(ngo.service_radius_km), daily_meal_capacity: Number(ngo.daily_meal_capacity), accepted_food_categories: ngo.accepted_food_categories };
    if (needs.recycler) body.recycler = { ...orgPayload(recycler.org), service_radius_km: Number(recycler.service_radius_km), monthly_capacity_kg: Number(recycler.monthly_capacity_kg), accepted_ewaste_categories: recycler.accepted_ewaste_categories };
    if (needs.volunteer) body.volunteer = volunteerPayload(volunteer);
    setBusy(true);
    setStatus(null);
    try {
      const { data } = await api.post<Me>("/auth/roles", body);
      onSaved(data);
      setRoles([]);
      setStatus({ tone: "success", text: "Roles added." + (needs.ngo || needs.recycler ? " Your organization will be reviewed by the EcoLoop team." : "") });
    } catch (err) {
      setStatus({ tone: "error", text: errorMessage(err) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Add a role</CardTitle>
        <CardDescription>Start using EcoLoop in another way. Organizations use your saved location unless you change it.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} noValidate className="space-y-6">
          {status && <FormAlert tone={status.tone}>{status.text}</FormAlert>}
          <ChoiceChips legend="Roles to add" options={available.map((r) => ({ value: r.role, label: r.label }))}
            selected={roles} onChange={(v) => setRoles(v as Role[])} error={errors.roles} />
          {options && needs.food_donor && <DonorFields value={donor} onChange={setDonor} errors={errors.donor} donorTypes={options.donor_types} />}
          {options && needs.ngo && <NgoFields value={ngo} onChange={setNgo} errors={errors.ngo} foodCategories={options.food_categories} />}
          {options && needs.recycler && <RecyclerFields value={recycler} onChange={setRecycler} errors={errors.recycler} ewasteCategories={options.ewaste_categories} />}
          {options && needs.volunteer && <VolunteerFields value={volunteer} onChange={setVolunteer} errors={errors.volunteer} vehicleTypes={options.vehicle_types} weekdays={options.weekdays} />}
          <Button type="submit" disabled={busy || roles.length === 0}>
            {busy && <Loader2 className="animate-spin" aria-hidden="true" />} Add roles
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
