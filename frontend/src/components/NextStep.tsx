import { CheckCircle2, Clock, Hand, XCircle } from "lucide-react";

import type { EwasteStatus } from "@/features/ewaste/types";
import type { DonationStatus } from "@/features/food/types";
import { cn } from "@/utils/cn";

type Party = "citizen" | "recycler" | "donor" | "ngo" | "collector" | "ngos";
interface Step {
  who: Party | null; // null: nothing left to do (finished or closed)
  text: string;
  done?: "ok" | "closed";
}

const PARTY_LABEL: Record<Party, string> = {
  citizen: "the requester", recycler: "the recycler", donor: "the donor", ngo: "the NGO",
  collector: "the person collecting", ngos: "NGOs nearby",
};

const EWASTE: Record<EwasteStatus, Step> = {
  requested: { who: "citizen", text: "Confirm the items in the request." },
  ai_classified: { who: "citizen", text: "Check the suggested categories and confirm the items." },
  user_confirmed: { who: "citizen", text: "Choose a recycler for the collection." },
  rejected: { who: "citizen", text: "The recycler declined. Choose another recycler." },
  matched: { who: "recycler", text: "Accept or decline the collection request." },
  accepted: { who: "recycler", text: "Schedule a pickup time." },
  pickup_scheduled: { who: "recycler", text: "Collect the items and mark them picked up." },
  picked_up: { who: "recycler", text: "Mark the items as received at the facility." },
  received_by_recycler: { who: "recycler", text: "Start processing the items." },
  processing: { who: "recycler", text: "Mark the items as recycled when done." },
  recycled: { who: "recycler", text: "Complete the collection." },
  completed: { who: null, text: "Collection completed. Thank you for recycling responsibly.", done: "ok" },
  cancelled: { who: null, text: "This request was cancelled.", done: "closed" },
};

const FOOD: Record<DonationStatus, Step> = {
  draft: { who: "donor", text: "Publish the donation so NGOs can see it." },
  available: { who: "ngos", text: "Verified NGOs nearby can request this donation." },
  requested: { who: "donor", text: "Accept one of the NGO requests." },
  accepted: { who: "ngo", text: "Assign someone to collect the food (the NGO team or a volunteer)." },
  pickup_assigned: { who: "collector", text: "Collect the food and mark it picked up." },
  picked_up: { who: "collector", text: "Deliver the food and mark it delivered." },
  delivered: { who: "ngo", text: "Confirm the donation is complete." },
  completed: { who: null, text: "Donation completed. Both sides can now leave a review.", done: "ok" },
  cancelled: { who: null, text: "This donation was cancelled.", done: "closed" },
  expired: { who: null, text: "The pickup deadline passed before collection.", done: "closed" },
  rejected: { who: null, text: "This donation was removed.", done: "closed" },
};

function Banner({ step, yourTurn }: { step: Step; yourTurn: boolean }) {
  const Icon = step.done === "ok" ? CheckCircle2 : step.done === "closed" ? XCircle : yourTurn ? Hand : Clock;
  return (
    <div className={cn("flex items-start gap-3 rounded-xl border p-3.5",
      step.done === "ok" ? "border-forest-200 bg-forest-50" : step.done === "closed" ? "bg-muted/60"
        : yourTurn ? "border-amber-300 bg-amber-50" : "bg-muted/40")}>
      <Icon className={cn("mt-0.5 size-5 shrink-0", step.done === "ok" ? "text-forest-700" : yourTurn ? "text-amber-700" : "text-muted-foreground")} aria-hidden="true" />
      <div className="text-sm">
        <p className="font-semibold">
          {step.done ? (step.done === "ok" ? "All done" : "Closed")
            : yourTurn ? "Your turn" : `Waiting for ${PARTY_LABEL[step.who as Party]}`}
        </p>
        <p className="text-muted-foreground">{step.text}</p>
      </div>
    </div>
  );
}

/** Who has to act next on an e-waste request, from the viewer's point of view. */
export function EwasteNextStep({ status, viewer }: { status: EwasteStatus; viewer: "citizen" | "recycler" | "admin" }) {
  const step = EWASTE[status];
  return <Banner step={step} yourTurn={step.who !== null && step.who === viewer} />;
}

/** Who has to act next on a food donation, from the viewer's point of view. */
export function FoodNextStep({ status, viewer }: { status: DonationStatus; viewer: string }) {
  const step = FOOD[status];
  const yourTurn = step.who !== null && (step.who === viewer || (step.who === "ngos" && viewer === "ngo"));
  return <Banner step={step} yourTurn={yourTurn} />;
}
