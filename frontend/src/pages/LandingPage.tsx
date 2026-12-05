import {
  ArrowRight,
  BadgeCheck,
  Bell,
  Building2,
  Camera,
  CheckCircle2,
  Cpu,
  HandHeart,
  Leaf,
  Lock,
  MapPin,
  Recycle,
  Scale,
  ShieldCheck,
  Sparkles,
  Truck,
  UserRound,
  UtensilsCrossed,
} from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { EwasteIllustration, FoodIllustration, MapIllustration } from "@/components/Illustrations";
import { CtaBand, Eyebrow, Faq, SectionTitle, StepList } from "@/components/marketing";
import { Button } from "@/components/ui/button";
import { useEwasteSummary } from "@/features/ewaste/types";
import { useFoodSummary } from "@/features/food/api";
import { cn } from "@/utils/cn";

/** A product preview built from UI parts. Clearly marked as an example. */
function ProductPreview() {
  return (
    <div className="relative mx-auto w-full max-w-md lg:max-w-none" aria-label="Example of the EcoLoop app">
      <div className="relative overflow-hidden rounded-3xl border bg-card shadow-2xl shadow-forest-900/10">
        <div className="flex items-center gap-1.5 border-b px-4 py-3">
          <span className="size-2.5 rounded-full bg-red-300" /><span className="size-2.5 rounded-full bg-amber-300" /><span className="size-2.5 rounded-full bg-lime-400" />
          <span className="ml-3 text-xs text-muted-foreground">Live near you</span>
          <span className="ml-auto rounded-full bg-muted px-2 py-0.5 text-[10px] text-muted-foreground">Example</span>
        </div>
        <MapIllustration className="h-44 w-full sm:h-52" />
        <div className="grid grid-cols-2 gap-3 p-4">
          {[
            { img: <FoodIllustration className="h-24 w-full" />, chip: "Food", chipCls: "bg-forest-100 text-forest-800", title: "Veg biryani · 40 plates", meta: "1.2 km · pickup by 9 pm" },
            { img: <EwasteIllustration className="h-24 w-full" />, chip: "E-waste", chipCls: "bg-orange-100 text-orange-900", title: "Laptop + 2 chargers", meta: "Pickup scheduled · Sat" },
          ].map((c) => (
            <div key={c.title} className="overflow-hidden rounded-xl border bg-background">
              <div className="relative">{c.img}<span className={cn("absolute left-2 top-2 rounded-full px-2 py-0.5 text-[10px] font-semibold", c.chipCls)}>{c.chip}</span></div>
              <div className="p-2.5">
                <p className="text-xs font-medium">{c.title}</p>
                <p className="text-[11px] text-muted-foreground">{c.meta}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
      <div className="absolute -left-4 top-24 hidden w-60 rounded-2xl border bg-card p-3 shadow-xl sm:block lg:-left-10">
        <p className="flex items-center gap-2 text-xs font-medium"><Bell className="size-4 text-forest-700" aria-hidden="true" /> Annapurna Food Bank requested your donation</p>
        <p className="mt-1 text-[11px] text-muted-foreground">Accept to share the pickup address</p>
      </div>
      <div className="absolute -bottom-5 right-4 hidden rounded-2xl border bg-card px-4 py-3 shadow-xl sm:block">
        <p className="flex items-center gap-2 text-xs font-medium"><Sparkles className="size-4 text-orange-600" aria-hidden="true" /> Photo suggests: Laptops</p>
        <p className="text-[11px] text-muted-foreground">You confirm the category</p>
      </div>
    </div>
  );
}

function LiveStrip() {
  const food = useFoodSummary("platform").data;
  const ew = useEwasteSummary("platform").data;
  const tiles: [string, string][] = [
    [food ? food.completed_donations.toLocaleString() : "–", "food donations completed"],
    [food ? food.estimated_meals.toLocaleString() : "–", "meals redistributed (est.)"],
    [ew ? `${ew.recycled_weight_kg.toLocaleString()} kg` : "–", "e-waste recycled"],
    [food ? food.open_donations.toLocaleString() : "–", "donations open right now"],
  ];
  return (
    <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
      <div className="grid grid-cols-2 gap-px overflow-hidden rounded-2xl border bg-border lg:grid-cols-4">
        {tiles.map(([n, label]) => (
          <div key={label} className="bg-card px-5 py-6">
            <p className="font-display text-3xl font-semibold tabular-nums text-forest-950 sm:text-4xl">{n}</p>
            <p className="mt-1 text-sm text-muted-foreground">{label}</p>
          </div>
        ))}
      </div>
      <p className="mt-2 text-xs text-muted-foreground">Live figures, calculated from completed records. Meals are estimated only for plates and portions.</p>
    </div>
  );
}

function ModuleCards() {
  const cards = [
    {
      to: "/food-rescue", art: <FoodIllustration className="h-48 w-full sm:h-56" />, eyebrow: "Food rescue", title: "Surplus food, to people who need it",
      text: "Restaurants, hotels, caterers and households list what's left. Verified NGOs nearby request it, and a volunteer or the NGO's team collects it.",
      points: ["Listing in a minute, with a photo", "You choose which NGO receives it", "Tracked from pickup to delivery"], cta: "Donate surplus food",
    },
    {
      to: "/e-waste", art: <EwasteIllustration className="h-48 w-full sm:h-56" />, eyebrow: "E-waste recycling", title: "Old electronics, recycled responsibly",
      text: "Photograph what you have, confirm the category, and choose a verified recycler that accepts it in your area. Follow it until it's recycled.",
      points: ["Photo-assisted categorizing", "Recyclers matched to your items", "Pickup scheduled at your door"], cta: "Recycle e-waste",
    },
  ];
  return (
    <section className="mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8" aria-labelledby="modules-title">
      <SectionTitle eyebrow="What you can do" title={<span id="modules-title">Two ways to make an impact</span>} intro="One account works for both. Pick a role, or several." />
      <div className="mt-12 grid gap-6 lg:grid-cols-2">
        {cards.map((c) => (
          <Link key={c.to} to={c.to} className="group overflow-hidden rounded-3xl border bg-card shadow-sm transition-all hover:-translate-y-1 hover:shadow-xl">
            <div className="overflow-hidden">{c.art}</div>
            <div className="p-6 sm:p-8">
              <Eyebrow>{c.eyebrow}</Eyebrow>
              <h3 className="mt-2 font-display text-2xl font-semibold text-forest-950 sm:text-3xl">{c.title}</h3>
              <p className="mt-3 text-muted-foreground">{c.text}</p>
              <ul className="mt-5 space-y-2 text-sm">
                {c.points.map((p) => <li key={p} className="flex items-center gap-2"><CheckCircle2 className="size-4 text-forest-600" aria-hidden="true" />{p}</li>)}
              </ul>
              <span className="mt-6 inline-flex items-center gap-2 font-semibold text-forest-800">{c.cta} <ArrowRight className="size-4 transition-transform group-hover:translate-x-1" aria-hidden="true" /></span>
            </div>
          </Link>
        ))}
      </div>
    </section>
  );
}

function HowItWorks() {
  const [tab, setTab] = useState<"food" | "ewaste">("food");
  const food = [
    { icon: UtensilsCrossed, title: "List it", text: "Describe the food, add a photo, set when it was made and the latest pickup time." },
    { icon: Bell, title: "NGOs are notified", text: "Verified NGOs whose area covers you, and who accept that food, see it and request it." },
    { icon: HandHeart, title: "You choose", text: "Accept one request. Only then are your address and phone shared with that NGO." },
    { icon: Truck, title: "Collected & delivered", text: "The NGO's team or a volunteer picks it up; everyone follows each step." },
  ];
  const ewaste = [
    { icon: Camera, title: "Snap a photo", text: "Get a category suggestion from the photo, then confirm or correct it yourself." },
    { icon: MapPin, title: "Set pickup", text: "Add your address and when you're available. Add as many items as you like." },
    { icon: Building2, title: "Choose a recycler", text: "Verified recyclers that accept every item in your area are ranked, with reasons." },
    { icon: Recycle, title: "Recycled", text: "The recycler collects, weighs and processes it, and records when it's recycled." },
  ];
  const roles = [
    { icon: UtensilsCrossed, name: "Food donors", text: "List surplus and choose who receives it." },
    { icon: Building2, name: "NGOs", text: "Find and request food that fits your capacity." },
    { icon: Truck, name: "Volunteers", text: "Collect and deliver donations nearby." },
    { icon: UserRound, name: "Citizens", text: "Request collection of old electronics." },
    { icon: Recycle, name: "Recyclers", text: "Receive requests for items you accept." },
    { icon: ShieldCheck, name: "Administrators", text: "Verify partners and keep things safe." },
  ];
  return (
    <section id="how-it-works" className="scroll-mt-20 border-y bg-card/50" aria-labelledby="hiw-title">
      <div className="mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8">
        <div className="flex flex-wrap items-end justify-between gap-6">
          <SectionTitle eyebrow="How it works" title={<span id="hiw-title">Simple for everyone involved</span>} intro="Four steps from surplus to someone's plate, or from drawer to recycler." />
          <div role="tablist" aria-label="Choose a flow" className="inline-flex rounded-full border bg-background p-1">
            {(["food", "ewaste"] as const).map((t) => (
              <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
                className={cn("rounded-full px-5 py-2 text-sm font-medium", tab === t ? (t === "food" ? "bg-forest-800 text-white" : "bg-orange-600 text-white") : "text-muted-foreground")}>
                {t === "food" ? "Food rescue" : "E-waste"}
              </button>
            ))}
          </div>
        </div>
        <div className="mt-10"><StepList steps={tab === "food" ? food : ewaste} accent={tab === "food" ? "forest" : "orange"} /></div>

        <h3 className="mt-16 font-display text-2xl font-semibold text-forest-950">Who's on EcoLoop</h3>
        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {roles.map((r) => (
            <div key={r.name} className="flex gap-4 rounded-2xl border bg-background p-5">
              <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-forest-950 text-lime-300"><r.icon className="size-5" aria-hidden="true" /></span>
              <div>
                <p className="font-semibold text-forest-950">{r.name}</p>
                <p className="text-sm text-muted-foreground">{r.text}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

function ImpactSection() {
  const food = useFoodSummary("platform").data;
  const ew = useEwasteSummary("platform").data;
  const started = (food?.completed_donations ?? 0) + (ew?.completed_collections ?? 0) > 0;
  const big: [string, string, string][] = [
    [food ? food.estimated_meals.toLocaleString() : "0", "meals redistributed", "Estimated: one meal per plate or portion delivered"],
    [ew ? `${ew.recycled_weight_kg.toLocaleString()} kg` : "0 kg", "e-waste recycled", "Weighed by recyclers when they receive it"],
    [food ? String(food.participating_ngos) : "0", "NGOs receiving food", "Verified organizations that accepted a donation"],
    [ew ? String(ew.items_collected) : "0", "electronic items collected", "Counted from completed collections"],
  ];
  return (
    <section id="impact" className="scroll-mt-20 relative overflow-hidden bg-forest-950 text-white" aria-labelledby="impact-title">
      <div aria-hidden="true" className="absolute -right-40 top-0 size-[32rem] rounded-full bg-lime-300/10 blur-3xl" />
      <div className="relative mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8">
        <div className="grid gap-12 lg:grid-cols-[1fr_1.4fr] lg:items-center">
          <div>
            <SectionTitle dark eyebrow="Impact so far" title={<span id="impact-title">Measured, never guessed</span>}
              intro="Every number here comes from a pickup that actually happened on EcoLoop. No projections, no made-up multipliers." />
            {!started && (
              <p className="mt-6 rounded-xl border border-white/15 bg-white/5 p-4 text-sm text-forest-100/80">
                The counters start with the first completed pickup. {food && food.open_donations > 0 ? `${food.open_donations} donation${food.open_donations === 1 ? " is" : "s are"} open right now.` : "Be one of the first."}
              </p>
            )}
            <ul className="mt-8 space-y-3 text-sm text-forest-100/80">
              <li className="flex gap-2"><Scale className="size-4 shrink-0 text-lime-300" aria-hidden="true" /> Weights recorded by recyclers on receipt</li>
              <li className="flex gap-2"><UtensilsCrossed className="size-4 shrink-0 text-lime-300" aria-hidden="true" /> Meals counted only for plates and portions</li>
              <li className="flex gap-2"><Leaf className="size-4 shrink-0 text-lime-300" aria-hidden="true" /> No environmental figures we can't measure</li>
            </ul>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            {big.map(([n, label, note]) => (
              <div key={label} className="rounded-2xl border border-white/10 bg-white/5 p-6 backdrop-blur">
                <p className="font-display text-4xl font-semibold tabular-nums text-lime-300 sm:text-5xl">{n}</p>
                <p className="mt-2 font-medium">{label}</p>
                <p className="mt-1 text-xs text-forest-100/60">{note}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

function Principles() {
  const items = [
    { icon: BadgeCheck, title: "Verified partners", text: "NGOs and recyclers are checked by the EcoLoop team before they can request or collect anything." },
    { icon: Lock, title: "Private by default", text: "Your exact address and phone are shared only with whoever is handling your pickup." },
    { icon: Sparkles, title: "AI that assists", text: "Photo and listing suggestions help you go faster; you always make the decision." },
    { icon: ShieldCheck, title: "People check food", text: "EcoLoop never certifies food safety. Receiving NGOs check food on collection." },
  ];
  return (
    <section className="mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8" aria-labelledby="trust-title">
      <SectionTitle center eyebrow="Built on trust" title={<span id="trust-title">Safe for donors, partners and neighbours</span>} />
      <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
        {items.map((i) => (
          <div key={i.title} className="rounded-2xl border bg-card p-6">
            <i.icon className="size-7 text-forest-700" aria-hidden="true" />
            <p className="mt-4 font-semibold text-forest-950">{i.title}</p>
            <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{i.text}</p>
          </div>
        ))}
      </div>
    </section>
  );
}

const FAQ: [string, string][] = [
  ["Is EcoLoop free?", "Yes. Creating an account, listing food and requesting e-waste collection are free."],
  ["Who can request donated food?", "Only NGOs verified by the EcoLoop team. Donors then choose which request to accept."],
  ["Is my address public?", "No. Others see only an approximate area. Your exact address and phone are shared with the NGO or recycler handling your pickup, once you've accepted or they've accepted."],
  ["Does EcoLoop check that food is safe?", "No. Donors describe the food honestly, and the receiving NGO checks it on collection under applicable food-safety rules."],
  ["How does the photo suggestion work?", "An AI model suggests a category from your photo with its own confidence estimate. You always confirm or correct it, and uncertain suggestions ask you to choose."],
  ["Can I be a donor and a volunteer?", "Yes. An account can hold several roles; add more any time from your account."],
];

export function LandingPage() {
  return (
    <>
      <section className="relative overflow-hidden">
        <div aria-hidden="true" className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top_right,rgba(190,242,100,0.35),transparent_55%),radial-gradient(ellipse_at_bottom_left,rgba(16,185,129,0.12),transparent_50%)]" />
        <div className="relative mx-auto grid max-w-7xl gap-14 px-4 pb-16 pt-12 sm:px-6 sm:pt-16 lg:grid-cols-[1.05fr_1fr] lg:items-center lg:px-8 lg:pb-24 lg:pt-20">
          <div>
            <p className="inline-flex items-center gap-2 rounded-full border bg-card/80 px-3 py-1 text-xs font-medium text-forest-800 shadow-sm">
              <Recycle className="size-3.5" aria-hidden="true" /> Food rescue · E-waste recycling · One platform
            </p>
            <h1 className="mt-6 font-display text-5xl font-semibold leading-[1.02] tracking-tight text-forest-950 sm:text-6xl lg:text-7xl">
              Turn Waste Into <span className="relative whitespace-nowrap text-forest-700">Opportunity.<svg aria-hidden="true" viewBox="0 0 300 12" className="absolute -bottom-2 left-0 w-full"><path d="M2 9 Q150 -2 298 8" fill="none" stroke="#bef264" strokeWidth="5" strokeLinecap="round" /></svg></span>
            </h1>
            <p className="mt-6 max-w-xl text-lg leading-relaxed text-muted-foreground">
              Connect surplus food with people who need it and give unwanted electronics a responsible path to recycling. One intelligent platform. A better circular future.
            </p>
            <div className="mt-8 flex flex-col gap-3 sm:flex-row">
              <Button asChild size="lg" className="rounded-full px-7"><Link to="/food-rescue"><UtensilsCrossed aria-hidden="true" /> Donate Surplus Food</Link></Button>
              <Button asChild size="lg" variant="outline" className="rounded-full border-orange-300 px-7 hover:bg-orange-50"><Link to="/e-waste"><Cpu aria-hidden="true" /> Recycle E-Waste</Link></Button>
            </div>
            <ul className="mt-8 flex flex-wrap gap-x-6 gap-y-2 text-sm text-muted-foreground">
              {["Free to use", "Verified NGOs & recyclers", "Works on any device"].map((t) => (
                <li key={t} className="inline-flex items-center gap-1.5"><CheckCircle2 className="size-4 text-forest-600" aria-hidden="true" />{t}</li>
              ))}
            </ul>
          </div>
          <ProductPreview />
        </div>
      </section>

      <LiveStrip />
      <ModuleCards />
      <HowItWorks />
      <ImpactSection />
      <Principles />

      <section id="faq" className="scroll-mt-20 mx-auto max-w-3xl px-4 pb-8 sm:px-6" aria-labelledby="faq-title">
        <SectionTitle center eyebrow="Questions" title={<span id="faq-title">Good to know</span>} />
        <div className="mt-10"><Faq items={FAQ} /></div>
      </section>

      <CtaBand title="Ready to close the loop?" text="Create a free account in a minute. List food, request a pickup, or register your organization." app="/dashboard" appLabel="Open EcoLoop" />
    </>
  );
}
