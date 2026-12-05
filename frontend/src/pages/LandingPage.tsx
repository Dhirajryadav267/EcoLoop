import {
  ArrowRight,
  BadgeCheck,
  Building2,
  Cpu,
  HandHeart,
  MapPinned,
  Recycle,
  ScanSearch,
  ShieldCheck,
  Sparkles,
  Truck,
  UtensilsCrossed,
} from "lucide-react";
import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { useEwasteSummary } from "@/features/ewaste/types";
import { useFoodSummary } from "@/features/food/api";
import { Stat } from "@/pages/food/MyDonationsPage";

function SectionHeading({ eyebrow, title, intro }: { eyebrow: string; title: string; intro: string }) {
  return (
    <div className="max-w-2xl">
      <p className="text-sm font-semibold uppercase tracking-wider text-forest-600">{eyebrow}</p>
      <h2 className="mt-2 font-display text-3xl font-semibold tracking-tight text-forest-950 sm:text-4xl">
        {title}
      </h2>
      <p className="mt-4 text-lg text-muted-foreground">{intro}</p>
    </div>
  );
}

function Feature({ icon: Icon, title, text }: { icon: typeof Recycle; title: string; text: string }) {
  return (
    <div className="flex gap-4">
      <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-forest-100 text-forest-800">
        <Icon className="size-5" aria-hidden="true" />
      </span>
      <div>
        <h3 className="font-semibold text-forest-950">{title}</h3>
        <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{text}</p>
      </div>
    </div>
  );
}

function Lifecycle({ label, steps }: { label: string; steps: string[] }) {
  return (
    <div className="rounded-lg border bg-card p-6">
      <p className="text-sm font-medium text-muted-foreground">{label}</p>
      <ol className="mt-4 space-y-3">
        {steps.map((step, i) => (
          <li key={step} className="flex items-center gap-3 text-sm">
            <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-forest-800 text-xs font-semibold text-white">
              {i + 1}
            </span>
            {step}
          </li>
        ))}
      </ol>
    </div>
  );
}

/** Live figures computed from completed records; never placeholder numbers. */
function ImpactSection() {
  const { data } = useFoodSummary("platform");
  const { data: ew } = useEwasteSummary("platform");
  if (!data) return null;
  const units = Object.entries(data.quantity_by_unit);
  return (
    <section id="impact" className="scroll-mt-20 border-t bg-card/60">
      <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
        <SectionHeading eyebrow="Impact so far" title="Measured from real pickups" intro="Every figure below is calculated from donations completed on EcoLoop." />
        {data.completed_donations === 0 ? (
          <p className="mt-8 text-muted-foreground">
            No donations have been completed yet{data.open_donations > 0 ? `, but ${data.open_donations} ${data.open_donations === 1 ? "is" : "are"} open right now` : ""}. Figures appear here as soon as they are.
          </p>
        ) : (
          <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Donations completed" value={data.completed_donations.toLocaleString()} />
            <Stat label="Estimated meals" value={data.estimated_meals.toLocaleString()} note={data.estimated_meals_note} />
            <Stat label="Food redistributed" value={units.map(([u, q]) => `${q.toLocaleString()} ${u}`).join(" · ")} />
            <Stat label="NGOs taking part" value={data.participating_ngos.toLocaleString()} />
          </div>
        )}
        {ew && ew.completed_collections > 0 && (
          <div className="mt-4 grid gap-4 sm:grid-cols-3">
            <Stat label="E-waste collections completed" value={ew.completed_collections.toLocaleString()} />
            <Stat label="Electronic items recycled" value={ew.items_collected.toLocaleString()} />
            <Stat label="E-waste weight recycled" value={`${ew.recycled_weight_kg.toLocaleString()} kg`} note={ew.recycled_weight_note} />
          </div>
        )}
      </div>
    </section>
  );
}

export function LandingPage() {
  return (
    <>
      {/* Hero */}
      <section className="relative overflow-hidden">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-40 -top-40 size-[36rem] rounded-full bg-gradient-to-br from-lime-200/60 via-emerald-100/50 to-transparent blur-3xl"
        />
        <div className="relative mx-auto grid max-w-6xl gap-12 px-4 py-16 sm:px-6 md:py-24 lg:grid-cols-[1.1fr_0.9fr] lg:items-center">
          <div>
            <p className="inline-flex items-center gap-2 rounded-full border bg-card px-3 py-1 text-xs font-medium text-forest-800">
              <Sparkles className="size-3.5" aria-hidden="true" /> Food rescue · E-waste recycling
            </p>
            <h1 className="mt-6 font-display text-5xl font-semibold leading-[1.05] tracking-tight text-forest-950 sm:text-6xl">
              Turn Waste Into Opportunity.
            </h1>
            <p className="mt-6 max-w-xl text-lg leading-relaxed text-muted-foreground">
              Connect surplus food with people who need it and give unwanted electronics a responsible
              path to recycling. One intelligent platform. A better circular future.
            </p>
            <div className="mt-8 flex flex-col gap-3 sm:flex-row">
              <Button asChild size="lg">
                <Link to="/#food-rescue">
                  <UtensilsCrossed aria-hidden="true" /> Donate Surplus Food
                </Link>
              </Button>
              <Button asChild size="lg" variant="outline">
                <Link to="/#e-waste">
                  <Recycle aria-hidden="true" /> Recycle E-Waste
                </Link>
              </Button>
            </div>
          </div>

          {/* Illustrative flow — describes the two journeys, not real activity. */}
          <div className="rounded-2xl border bg-card p-6 shadow-sm" aria-label="The two EcoLoop journeys">
            {[
              {
                icon: UtensilsCrossed,
                from: "Surplus from a kitchen",
                to: "Matched to a nearby NGO",
                tone: "bg-lime-100 text-lime-900",
              },
              {
                icon: Cpu,
                from: "An old laptop at home",
                to: "Collected by a recycler",
                tone: "bg-emerald-100 text-emerald-900",
              },
            ].map(({ icon: Icon, from, to, tone }) => (
              <div key={from} className="flex items-center gap-4 border-b py-5 first:pt-0 last:border-b-0 last:pb-0">
                <span className={`flex size-12 shrink-0 items-center justify-center rounded-xl ${tone}`}>
                  <Icon className="size-6" aria-hidden="true" />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="font-medium text-forest-950">{from}</p>
                  <p className="mt-0.5 flex items-center gap-1.5 text-sm text-muted-foreground">
                    <ArrowRight className="size-3.5 shrink-0" aria-hidden="true" /> {to}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Food rescue */}
      <section id="food-rescue" className="scroll-mt-20 border-t bg-card/60">
        <div className="mx-auto grid max-w-6xl gap-12 px-4 py-20 sm:px-6 lg:grid-cols-2">
          <div>
            <SectionHeading
              eyebrow="Module A"
              title="Food rescue & redistribution"
              intro="Restaurants, hotels, supermarkets and caterers list surplus food. Verified NGOs nearby find it, request it, and arrange collection with volunteers."
            />
            <div className="mt-10 space-y-6">
              <Feature
                icon={HandHeart}
                title="Donors stay in control"
                text="Donors describe what they have, set a pickup deadline, and approve or decline each request."
              />
              <Feature
                icon={MapPinned}
                title="Matched by distance and fit"
                text="Recommendations weigh distance, food category, NGO capacity and deadline — and show why each match was suggested."
              />
              <Feature
                icon={ShieldCheck}
                title="People check food safety"
                text="EcoLoop never certifies food as safe. Suitability is confirmed by donors and NGOs under applicable food-safety rules."
              />
            </div>
          </div>
          <Lifecycle
            label="A donation's journey"
            steps={[
              "Donor lists surplus food with a pickup deadline",
              "Nearby verified NGOs request it",
              "Donor accepts a request",
              "A volunteer or the NGO is assigned the pickup",
              "Food is picked up and delivered",
              "Donation is completed and counted",
            ]}
          />
        </div>
      </section>

      {/* E-waste */}
      <section id="e-waste" className="scroll-mt-20 border-t">
        <div className="mx-auto grid max-w-6xl gap-12 px-4 py-20 sm:px-6 lg:grid-cols-2">
          <div className="lg:order-2">
            <SectionHeading
              eyebrow="Module B"
              title="E-waste collection & recycling"
              intro="Households and organizations request collection of unwanted electronics. Recycling partners that accept those items in that area pick them up."
            />
            <div className="mt-10 space-y-6">
              <Feature
                icon={ScanSearch}
                title="Photo-assisted categorizing"
                text="Upload a photo for a suggested category. You always confirm or correct it, and low-confidence suggestions ask you to choose."
              />
              <Feature
                icon={Building2}
                title="The right recycler for the item"
                text="Requests go to partners that accept the category, serve your area and have capacity."
              />
              <Feature
                icon={Truck}
                title="Tracked to the end"
                text="Follow your request from pickup through receipt, processing and recycling."
              />
            </div>
          </div>
          <Lifecycle
            label="A collection request's journey"
            steps={[
              "Photograph the item and confirm its category",
              "Schedule a pickup time and address",
              "A matching recycler accepts the request",
              "Items are collected",
              "The recycler receives and processes them",
              "Recycling is recorded and the request completed",
            ]}
          />
        </div>
      </section>

      <ImpactSection />

      {/* How it works */}
      <section id="how-it-works" className="scroll-mt-20 border-t bg-forest-950 text-forest-50">
        <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
          <p className="text-sm font-semibold uppercase tracking-wider text-lime-300">How it works</p>
          <h2 className="mt-2 max-w-2xl font-display text-3xl font-semibold tracking-tight sm:text-4xl">
            One platform, six ways to take part.
          </h2>
          <div className="mt-12 grid gap-px overflow-hidden rounded-xl bg-white/10 sm:grid-cols-2 lg:grid-cols-3">
            {[
              ["Citizens", "Request collection of unwanted electronics and track it to recycling."],
              ["Food donors", "List surplus food and choose which organization receives it."],
              ["NGOs", "Discover nearby donations that match your needs and capacity."],
              ["Recyclers", "Receive collection requests for the categories you accept."],
              ["Volunteers", "Take on pickups and confirm deliveries along the way."],
              ["Administrators", "Verify partners, oversee workflows and review activity."],
            ].map(([role, text]) => (
              <div key={role} className="bg-forest-950 p-6">
                <h3 className="flex items-center gap-2 font-semibold text-white">
                  <BadgeCheck className="size-4 text-lime-300" aria-hidden="true" /> {role}
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-forest-100/75">{text}</p>
              </div>
            ))}
          </div>
          <p className="mt-10 max-w-2xl text-sm text-forest-100/70">
            AI features are assistive: they suggest, people decide. Every workflow keeps working when AI
            services are unavailable.
          </p>
        </div>
      </section>
    </>
  );
}
