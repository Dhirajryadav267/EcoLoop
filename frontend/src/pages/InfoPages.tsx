import {
  BadgeCheck,
  Bell,
  Building2,
  Camera,
  CheckCircle2,
  Clock,
  HandHeart,
  Hotel,
  Laptop,
  Lock,
  MapPin,
  Package,
  Recycle,
  Scale,
  ShieldCheck,
  ShoppingBasket,
  Smartphone,
  Sparkles,
  Truck,
  Tv,
  UtensilsCrossed,
  XCircle,
} from "lucide-react";

import { EwasteIllustration, FoodIllustration } from "@/components/Illustrations";
import { AuthCta, CtaBand, Eyebrow, Faq, SectionTitle, StepList } from "@/components/marketing";
import { cn } from "@/utils/cn";

function Hero({ eyebrow, title, text, art, app, appLabel, guestLabel, tone }: {
  eyebrow: string; title: string; text: string; art: React.ReactNode; app: string; appLabel: string; guestLabel: string; tone: "food" | "ewaste";
}) {
  return (
    <section className="relative overflow-hidden">
      <div aria-hidden="true" className={cn("pointer-events-none absolute inset-0",
        tone === "food" ? "bg-[radial-gradient(ellipse_at_top_right,rgba(190,242,100,0.35),transparent_55%)]" : "bg-[radial-gradient(ellipse_at_top_right,rgba(251,146,60,0.25),transparent_55%)]")} />
      <div className="relative mx-auto grid max-w-7xl gap-12 px-4 py-14 sm:px-6 lg:grid-cols-2 lg:items-center lg:px-8 lg:py-20">
        <div>
          <Eyebrow className={tone === "ewaste" ? "text-orange-700" : undefined}>{eyebrow}</Eyebrow>
          <h1 className="mt-4 font-display text-4xl font-semibold leading-[1.05] tracking-tight text-forest-950 sm:text-5xl lg:text-6xl">{title}</h1>
          <p className="mt-5 max-w-xl text-lg leading-relaxed text-muted-foreground">{text}</p>
          <AuthCta app={app} appLabel={appLabel} guestLabel={guestLabel} className="mt-8" />
          <p className="mt-3 text-sm text-muted-foreground">Free. Takes about a minute to set up.</p>
        </div>
        <div className="overflow-hidden rounded-3xl border shadow-2xl shadow-forest-900/10">{art}</div>
      </div>
    </section>
  );
}

function Audience({ items }: { items: { icon: typeof Hotel; title: string; text: string }[] }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {items.map((i) => (
        <div key={i.title} className="rounded-2xl border bg-card p-5">
          <i.icon className="size-6 text-forest-700" aria-hidden="true" />
          <p className="mt-3 font-semibold text-forest-950">{i.title}</p>
          <p className="mt-1 text-sm text-muted-foreground">{i.text}</p>
        </div>
      ))}
    </div>
  );
}

function DoDont({ good, bad, goodTitle, badTitle }: { good: string[]; bad: string[]; goodTitle: string; badTitle: string }) {
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <div className="rounded-2xl border border-forest-100 bg-forest-50/60 p-6">
        <p className="font-semibold text-forest-950">{goodTitle}</p>
        <ul className="mt-4 space-y-2.5 text-sm">{good.map((g) => <li key={g} className="flex gap-2"><CheckCircle2 className="mt-0.5 size-4 shrink-0 text-forest-700" aria-hidden="true" />{g}</li>)}</ul>
      </div>
      <div className="rounded-2xl border border-red-100 bg-red-50/50 p-6">
        <p className="font-semibold text-red-950">{badTitle}</p>
        <ul className="mt-4 space-y-2.5 text-sm">{bad.map((b) => <li key={b} className="flex gap-2"><XCircle className="mt-0.5 size-4 shrink-0 text-red-700" aria-hidden="true" />{b}</li>)}</ul>
      </div>
    </div>
  );
}

export function FoodRescuePage() {
  return (
    <>
      <Hero tone="food" eyebrow="Food rescue & redistribution" title="Your surplus food, someone's next meal."
        text="List what's left after service, an event or a busy day. Verified NGOs nearby are notified instantly, you choose who receives it, and a volunteer or the NGO's team collects it."
        art={<FoodIllustration className="h-72 w-full sm:h-96" />} app="/food/donations/new" appLabel="Donate food now" guestLabel="Create account to donate" />

      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <SectionTitle eyebrow="How it works" title="From surplus to served in four steps" />
        <div className="mt-10">
          <StepList steps={[
            { icon: UtensilsCrossed, title: "List your food", text: "Title, quantity, when it was made, how it's stored, the latest pickup time and a photo. The assistant can fill in details from a short description." },
            { icon: Bell, title: "Nearby NGOs see it", text: "Verified NGOs whose service area covers you and who accept that kind of food get notified and can request it." },
            { icon: HandHeart, title: "Accept one request", text: "See who asked, how far they are and their message. Accept one; the others are declined automatically." },
            { icon: Truck, title: "Picked up & delivered", text: "The NGO assigns its team or a nearby volunteer. You'll see each step until it's completed." },
          ]} />
        </div>
      </section>

      <section className="border-y bg-card/50">
        <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
          <SectionTitle eyebrow="Who donates" title="Built for kitchens of every size" />
          <div className="mt-10"><Audience items={[
            { icon: UtensilsCrossed, title: "Restaurants & cafés", text: "End-of-service dishes and prepared items." },
            { icon: Hotel, title: "Hotels & caterers", text: "Buffet surplus and event leftovers, in bulk." },
            { icon: ShoppingBasket, title: "Supermarkets", text: "Produce, bakery and packaged goods near their date." },
            { icon: HandHeart, title: "Households", text: "Extra food after a function or a big cook." },
          ]} /></div>
        </div>
      </section>

      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <SectionTitle eyebrow="Good practice" title="What makes a great donation" intro="EcoLoop never judges food safety. The receiving NGO checks food on collection, so honest details help everyone." />
        <div className="mt-10"><DoDont goodTitle="Please do" badTitle="Please don't"
          good={["Give an honest preparation time and how it's been stored", "Set a pickup deadline you're sure about", "Pack food in clean, closed containers", "Mention allergens you know about"]}
          bad={["List food that's been left out too long", "Guess temperatures or dates you don't know", "List anything already partly eaten", "Share contact details in the description"]} /></div>
        <div className="mt-10 grid gap-5 sm:grid-cols-3">
          {[
            { icon: BadgeCheck, t: "Verified NGOs only", d: "Only NGOs approved by the EcoLoop team can request food." },
            { icon: Lock, t: "Address shared on accept", d: "NGOs see your area; your address is shared only with the one you accept." },
            { icon: Clock, t: "Auto-closes on time", d: "Listings close at the pickup deadline, so nothing goes out late." },
          ].map((x) => (
            <div key={x.t} className="flex gap-3 rounded-2xl border bg-card p-5">
              <x.icon className="size-6 shrink-0 text-forest-700" aria-hidden="true" />
              <div><p className="font-semibold">{x.t}</p><p className="text-sm text-muted-foreground">{x.d}</p></div>
            </div>
          ))}
        </div>
      </section>

      <section className="mx-auto max-w-3xl px-4 pb-8 sm:px-6">
        <SectionTitle center eyebrow="FAQ" title="Donating food" />
        <div className="mt-8"><Faq items={[
          ["Do I need to be a business?", "No. Households can donate too; choose \"Individual\" when you set up your donor role."],
          ["What if nobody requests my food?", "It stays listed until the pickup deadline, then closes automatically. Nothing is collected without your acceptance."],
          ["Can several NGOs share a large donation?", "Today a donation goes to one NGO. If you have a lot, list it as separate donations."],
          ["I run an NGO. How do I receive food?", "Create an account, choose the NGO role and add your registration number. Once verified, you'll be notified of donations near you."],
        ]} /></div>
      </section>

      <CtaBand title="Got surplus today?" text="List it now. Nearby NGOs are notified the moment you publish." app="/food/donations/new" appLabel="Donate food now" />
    </>
  );
}

export function EwastePage() {
  return (
    <>
      <Hero tone="ewaste" eyebrow="E-waste collection & recycling" title="Old electronics deserve a better ending."
        text="Phones, laptops, chargers and batteries contain valuable and hazardous materials. Photograph what you have, choose a verified recycler that accepts it, and have it collected from your door."
        art={<EwasteIllustration className="h-72 w-full sm:h-96" />} app="/ewaste/requests/new" appLabel="Request a collection" guestLabel="Create account to recycle" />

      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <SectionTitle eyebrow="How it works" title="From drawer to recycler in four steps" />
        <div className="mt-10">
          <StepList accent="orange" steps={[
            { icon: Camera, title: "Photograph each item", text: "A category is suggested from the photo with the model's confidence. You confirm or correct it." },
            { icon: MapPin, title: "Pickup details", text: "Add quantity, rough weight and condition, your address and when you're available." },
            { icon: Building2, title: "Choose a recycler", text: "Verified recyclers that accept all your items in your area are ranked, with the reasons shown." },
            { icon: Recycle, title: "Collected & recycled", text: "They schedule the pickup, weigh what they receive and record when it's processed and recycled." },
          ]} />
        </div>
      </section>

      <section className="border-y bg-card/50">
        <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
          <SectionTitle eyebrow="What we collect" title="If it has a plug or a battery, it probably belongs here" />
          <div className="mt-10"><Audience items={[
            { icon: Smartphone, title: "Phones & tablets", text: "Smartphones, feature phones, tablets and e-readers." },
            { icon: Laptop, title: "Computers", text: "Laptops, desktops, monitors, keyboards and mice." },
            { icon: Tv, title: "TVs & printers", text: "Televisions, printers, scanners and copiers." },
            { icon: Package, title: "Small parts", text: "Chargers, cables, batteries and circuit boards." },
          ]} /></div>
        </div>
      </section>

      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <SectionTitle eyebrow="Before pickup" title="Prepare your devices safely" />
        <div className="mt-10"><DoDont goodTitle="Please do" badTitle="Please don't"
          good={["Back up and factory-reset phones and laptops", "Remove SIM and memory cards", "Tape over battery terminals", "Keep cracked screens wrapped"]}
          bad={["Throw electronics in household waste", "Dismantle devices yourself", "Charge a swollen or leaking battery", "Hand items to anyone except your named collector"]} /></div>
        <div className="mt-10 grid gap-5 sm:grid-cols-3">
          {[
            { icon: ShieldCheck, t: "Verified recyclers", d: "Only recyclers approved by the EcoLoop team can receive requests." },
            { icon: Sparkles, t: "AI suggests, you decide", d: "Photo suggestions are hints; you always confirm the category." },
            { icon: Scale, t: "Weighed on receipt", d: "Recyclers record the real weight, which is what our impact figures use." },
          ].map((x) => (
            <div key={x.t} className="flex gap-3 rounded-2xl border bg-card p-5">
              <x.icon className="size-6 shrink-0 text-orange-700" aria-hidden="true" />
              <div><p className="font-semibold">{x.t}</p><p className="text-sm text-muted-foreground">{x.d}</p></div>
            </div>
          ))}
        </div>
      </section>

      <section className="mx-auto max-w-3xl px-4 pb-8 sm:px-6">
        <SectionTitle center eyebrow="FAQ" title="Recycling electronics" />
        <div className="mt-8"><Faq items={[
          ["Who sees my photos?", "Only you and the recycler you choose. E-waste photos are never shown publicly."],
          ["Is my data safe?", "Factory-reset devices before pickup. You can also ask the recycler to destroy storage drives."],
          ["What if no recycler covers my area?", "Your request is saved. As recyclers join and get verified, you can choose one."],
          ["I'm a recycler. How do I join?", "Create an account, choose the Recycler role and add your authorization number. Once verified, you'll receive requests for the categories you accept."],
        ]} /></div>
      </section>

      <CtaBand title="Clear out that drawer" text="Request a collection in a couple of minutes, and follow it until it's recycled." app="/ewaste/requests/new" appLabel="Request a collection" />
    </>
  );
}

