import { CheckCircle2, CircleAlert, ClipboardList, MapPin, Recycle, Search, ShieldCheck, Truck, UserRound, UtensilsCrossed } from "lucide-react";
import { Link } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/features/auth/AuthProvider";
import { ConfirmEmailBanner } from "@/pages/auth/VerifyEmailPage";
import { VerificationBadge } from "@/features/onboarding/VerificationBadge";
import { ROLE_LABELS } from "@/types/auth";

function Tool({ to, icon: Icon, title, text }: { to: string; icon: typeof Search; title: string; text: string }) {
  return (
    <Link to={to} className="group flex gap-3 rounded-lg border bg-card p-4 transition-colors hover:border-forest-600 hover:bg-forest-50/50">
      <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-forest-100 text-forest-800">
        <Icon className="size-5" aria-hidden="true" />
      </span>
      <span>
        <span className="block font-medium group-hover:text-forest-800">{title}</span>
        <span className="block text-sm text-muted-foreground">{text}</span>
      </span>
    </Link>
  );
}

const ORG_KIND = { ngo: "NGO", recycler: "Recycler", food_business: "Food business" } as const;

export function DashboardPage() {
  const { user } = useAuth();
  if (!user) return null;
  const firstName = user.profile?.full_name.split(" ")[0] || "there";
  const hasLocation = user.profile?.latitude != null || Boolean(user.profile?.city);

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
      <ConfirmEmailBanner />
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
            <CardDescription>Platform overview, users, partner verification, activity and settings.</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            <Button asChild>
              <Link to="/admin">Open administration</Link>
            </Button>
            <Button asChild variant="outline">
              <Link to="/admin/verifications">Partner verification</Link>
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

      <h2 className="mt-8 font-semibold text-forest-950">Your tools</h2>
      <div className="mt-3 grid gap-4 sm:grid-cols-2">
        {user.roles.includes("food_donor") && (
          <Tool to="/food/donations" icon={UtensilsCrossed} title="Donate surplus food" text="List food, accept NGO requests and follow each pickup." />
        )}
        {user.roles.includes("ngo") && (
          <>
            <Tool to="/food/discover" icon={Search} title="Find food donations" text="Browse and request donations near your NGO." />
            <Tool to="/food/requests" icon={ClipboardList} title="Our requests" text="Track accepted donations and assign pickups." />
          </>
        )}
        {(user.roles.includes("volunteer") || user.roles.includes("ngo")) && (
          <Tool to="/pickups" icon={Truck} title="My pickups" text="Pickups assigned to you, from collection to delivery." />
        )}
        {user.roles.includes("citizen") && (
          <Tool to="/ewaste/requests" icon={Recycle} title="Recycle e-waste" text="Request collection of old electronics and track it to recycling." />
        )}
        {user.roles.includes("recycler") && (
          <Tool to="/ewaste/recycler" icon={Recycle} title="Collection requests" text="Accept requests, schedule pickups and record what you receive." />
        )}
      </div>

      <div className="mt-6">
        <Button asChild variant="outline">
          <Link to="/account">Manage your account</Link>
        </Button>
      </div>
    </div>
  );
}
