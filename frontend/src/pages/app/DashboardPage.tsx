import { CheckCircle2, CircleAlert, MapPin, ShieldCheck, UserRound } from "lucide-react";
import { Link } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/features/auth/AuthProvider";
import { VerificationBadge } from "@/features/onboarding/VerificationBadge";
import { ROLE_LABELS, SELF_SERVICE_ROLES } from "@/types/auth";

const ORG_KIND = { ngo: "NGO", recycler: "Recycler", food_business: "Food business" } as const;

export function DashboardPage() {
  const { user } = useAuth();
  if (!user) return null;
  const firstName = user.profile?.full_name.split(" ")[0] || "there";
  const hasLocation = user.profile?.latitude != null || Boolean(user.profile?.city);

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
      <h1 className="font-display text-3xl font-semibold tracking-tight text-forest-950 sm:text-4xl">Hello, {firstName}</h1>
      <p className="mt-2 text-muted-foreground">Here's an overview of your EcoLoop account.</p>

      <div className="mt-8 grid gap-4 md:grid-cols-3">
        <Card>
          <CardHeader className="pb-3">
            <CardDescription className="flex items-center gap-2">
              <UserRound className="size-4" aria-hidden="true" /> Your roles
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {user.roles.map((role) => (
              <Badge key={role} variant={role === "admin" ? "warning" : "success"}>
                {ROLE_LABELS[role]}
              </Badge>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-3">
            <CardDescription className="flex items-center gap-2">
              <ShieldCheck className="size-4" aria-hidden="true" /> Sign-in methods
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-1 text-sm">
            <p>{user.has_password ? "Email and password" : "No password set"}</p>
            <p>{user.google_linked ? "Google account linked" : "Google not linked"}</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-3">
            <CardDescription className="flex items-center gap-2">
              <MapPin className="size-4" aria-hidden="true" /> Location
            </CardDescription>
          </CardHeader>
          <CardContent className="text-sm">
            {hasLocation ? (
              <p className="flex items-center gap-2">
                <CheckCircle2 className="size-4 text-forest-700" aria-hidden="true" />
                {[user.profile?.city, user.profile?.country].filter(Boolean).join(", ") || "Saved"}
              </p>
            ) : (
              <p className="flex items-center gap-2 text-muted-foreground">
                <CircleAlert className="size-4 text-amber-600" aria-hidden="true" />
                <Link to="/account" className="underline">Add your location</Link> so we can match you nearby.
              </p>
            )}
          </CardContent>
        </Card>
      </div>

      {user.roles.includes("admin") && (
        <Card className="mt-6 border-amber-200 bg-amber-50/50">
          <CardHeader>
            <CardTitle>Administration</CardTitle>
            <CardDescription>Review NGOs, recyclers and food businesses waiting for verification.</CardDescription>
          </CardHeader>
          <CardContent>
            <Button asChild>
              <Link to="/admin/verifications">Open partner verification</Link>
            </Button>
          </CardContent>
        </Card>
      )}

      {user.organizations.length > 0 && (
        <Card className="mt-6">
          <CardHeader>
            <CardTitle>Your organizations</CardTitle>
            <CardDescription>Partner features unlock once an organization is verified by the EcoLoop team.</CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="divide-y">
              {user.organizations.map((org) => (
                <li key={org.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                  <div>
                    <p className="font-medium">{org.name}</p>
                    <p className="text-sm text-muted-foreground">{ORG_KIND[org.kind]} · {org.location.city}</p>
                    {org.verification_status === "rejected" && org.verification_note && (
                      <p className="mt-1 text-sm text-red-800">Reason: {org.verification_note}</p>
                    )}
                  </div>
                  <VerificationBadge status={org.verification_status} />
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}

      <Card className="mt-6">
        <CardHeader>
          <CardTitle>What you can do</CardTitle>
          <CardDescription>
            Donation, collection and pickup tools are being added to EcoLoop. Your roles are saved, so the tools for
            them will appear on this page as each one goes live.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <ul className="divide-y">
            {user.roles.includes("admin") && (
              <li className="py-3">
                <p className="font-medium">Administrator</p>
                <p className="text-sm text-muted-foreground">Verify partner organizations, manage users and review activity.</p>
              </li>
            )}
            {SELF_SERVICE_ROLES.filter((r) => user.roles.includes(r.role)).map((r) => (
              <li key={r.role} className="py-3">
                <p className="font-medium">{r.label}</p>
                <p className="text-sm text-muted-foreground">{r.description}</p>
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>

      <div className="mt-6">
        <Button asChild variant="outline">
          <Link to="/account">Manage your account</Link>
        </Button>
      </div>
    </div>
  );
}
