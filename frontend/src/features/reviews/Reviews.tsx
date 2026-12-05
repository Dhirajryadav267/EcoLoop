import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, MessageSquareQuote, Star, X } from "lucide-react";
import { useEffect, useId, useState, type FormEvent } from "react";

import { FormAlert } from "@/components/forms";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { relative } from "@/features/food/labels";
import { api, errorMessage } from "@/services/api";
import { cn } from "@/utils/cn";

export interface RatingBrief {
  average: number | null;
  count: number;
}

export interface Review {
  id: string;
  rating: number;
  comment: string | null;
  reviewer_role: "donor" | "ngo" | "citizen" | "recycler";
  reviewer_name: string;
  context?: "food" | "ewaste";
  item_title?: string | null;
  created_at: string;
  mine: boolean;
}

export interface RatingSummary {
  subject: "user" | "organization";
  name: string;
  rating: RatingBrief;
  distribution: Record<string, number>;
  reviews: Review[];
}

export type ReviewContext = "food" | "ewaste";
export interface ReviewSubject {
  kind: "user" | "organization";
  id: string;
  /** For people: rate them as a food donor or as an e-waste requester. */
  context?: ReviewContext;
}

const ROLE_LABEL: Record<Review["reviewer_role"], string> = { donor: "Donor", ngo: "NGO", citizen: "Citizen", recycler: "Recycler" };

export function summaryUrl(s: ReviewSubject): string {
  return s.kind === "user" ? `/reviews/users/${s.id}${s.context ? `?context=${s.context}` : ""}` : `/reviews/organizations/${s.id}`;
}

interface DonationReviewState {
  your_role: Review["reviewer_role"] | null;
  can_review: boolean;
  reason: string | null;
  closes_at: string | null;
  subject_name: string | null;
  reviews: Review[];
}

/** Five stars, filled to the rating (supports halves visually by rounding). */
export function Stars({ value, size = "sm", className }: { value: number; size?: "sm" | "md" | "lg"; className?: string }) {
  const px = size === "lg" ? "size-6" : size === "md" ? "size-4" : "size-3.5";
  const rounded = Math.round(value);
  return (
    <span className={cn("inline-flex items-center gap-0.5", className)} aria-hidden="true">
      {[1, 2, 3, 4, 5].map((i) => (
        <Star key={i} className={cn(px, i <= rounded ? "fill-amber-400 text-amber-400" : "fill-transparent text-muted-foreground/40")} />
      ))}
    </span>
  );
}

function ratingLabel(r: RatingBrief): string {
  if (!r.count || r.average == null) return "No reviews yet";
  return `Rated ${r.average.toFixed(1)} out of 5 from ${r.count} review${r.count === 1 ? "" : "s"}`;
}

/** Compact rating ("★ 4.6 (12)"). With a subject, it opens the full reviews. */
export function RatingBadge({ rating, subject, className }: {
  rating: RatingBrief | null | undefined;
  subject?: ReviewSubject;
  className?: string;
}) {
  const [open, setOpen] = useState(false);
  const r = rating ?? { average: null, count: 0 };
  const content = r.count && r.average != null ? (
    <>
      <Star className="size-3.5 fill-amber-400 text-amber-400" aria-hidden="true" />
      <span className="font-semibold text-foreground">{r.average.toFixed(1)}</span>
      <span className="text-muted-foreground">({r.count})</span>
    </>
  ) : <span className="text-muted-foreground">New · no reviews yet</span>;
  const cls = cn("inline-flex items-center gap-1 text-xs", className);
  if (!subject) return <span className={cls} aria-label={ratingLabel(r)} role="img">{content}</span>;
  return (
    <>
      <button type="button" className={cn(cls, "rounded hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring")}
        onClick={() => setOpen(true)} aria-label={`${ratingLabel(r)}. Show reviews`}>
        {content}
      </button>
      {open && <ReviewsDialog subject={subject} onClose={() => setOpen(false)} />}
    </>
  );
}

export function ReviewItem({ r, showDonation, label }: { r: Review; showDonation?: boolean; label?: string }) {
  return (
    <li className="py-3">
      {label && <p className="mb-1 text-[11px] font-medium uppercase tracking-wider text-muted-foreground">{label}</p>}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="flex items-center gap-2">
          <Stars value={r.rating} />
          <span className="text-sm font-medium">{r.reviewer_name}</span>
          <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">{ROLE_LABEL[r.reviewer_role]}</span>
          {r.mine && <span className="rounded-full bg-forest-100 px-2 py-0.5 text-[11px] text-forest-800">You</span>}
        </span>
        <span className="text-xs text-muted-foreground">{relative(r.created_at)}</span>
      </div>
      {r.comment && <p className="mt-1.5 text-sm leading-relaxed">{r.comment}</p>}
      {showDonation && r.item_title && <p className="mt-1 text-xs text-muted-foreground">For “{r.item_title}”</p>}
    </li>
  );
}

export function ReviewsDialog({ subject, onClose }: { subject: ReviewSubject; onClose: () => void }) {
  const titleId = useId();
  const { data, isPending, error } = useQuery({
    queryKey: ["reviews", subject.kind, subject.id, subject.context ?? "all"],
    queryFn: async () => (await api.get<RatingSummary>(summaryUrl(subject))).data,
  });
  useEffect(() => {
    const esc = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", esc);
    return () => document.removeEventListener("keydown", esc);
  }, [onClose]);
  const total = data?.rating.count ?? 0;
  return (
    <div className="fixed inset-0 z-[60] flex items-end justify-center bg-black/50 sm:items-center sm:p-4" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-labelledby={titleId} onClick={(e) => e.stopPropagation()}
        className="max-h-[88vh] w-full overflow-y-auto rounded-t-2xl bg-card p-5 shadow-2xl sm:max-w-lg sm:rounded-2xl">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-xs font-medium uppercase tracking-wider text-muted-foreground">Reviews</p>
            <h2 id={titleId} className="font-display text-xl font-semibold text-forest-950">{data?.name ?? "…"}</h2>
          </div>
          <button type="button" onClick={onClose} aria-label="Close reviews" className="rounded-md p-1.5 hover:bg-muted"><X className="size-5" /></button>
        </div>
        {isPending && <p className="flex items-center gap-2 py-8 text-sm text-muted-foreground" role="status"><Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…</p>}
        {error && <div className="mt-4"><FormAlert>{errorMessage(error)}</FormAlert></div>}
        {data && (
          <>
            <div className="mt-4 grid gap-4 rounded-xl bg-muted/50 p-4 sm:grid-cols-[auto_1fr] sm:items-center">
              <div className="text-center sm:pr-4">
                <p className="font-display text-4xl font-semibold text-forest-950">{data.rating.average?.toFixed(1) ?? "–"}</p>
                <Stars value={data.rating.average ?? 0} size="md" />
                <p className="mt-1 text-xs text-muted-foreground">{total} review{total === 1 ? "" : "s"}</p>
              </div>
              <ul className="space-y-1" aria-label="Rating breakdown">
                {[5, 4, 3, 2, 1].map((s) => {
                  const n = data.distribution[String(s)] ?? 0;
                  return (
                    <li key={s} className="grid grid-cols-[2.5rem_1fr_2rem] items-center gap-2 text-xs">
                      <span className="text-muted-foreground">{s} star</span>
                      <span className="h-2 overflow-hidden rounded-full bg-background"><span className="block h-full rounded-full bg-amber-400" style={{ width: total ? `${(n / total) * 100}%` : 0 }} /></span>
                      <span className="text-right tabular-nums text-muted-foreground">{n}</span>
                    </li>
                  );
                })}
              </ul>
            </div>
            {data.reviews.length === 0 ? (
              <p className="py-6 text-center text-sm text-muted-foreground">No reviews yet. Reviews appear after completed donations and collections.</p>
            ) : (
              <ul className="mt-2 divide-y">{data.reviews.map((r) => <ReviewItem key={r.id} r={r} showDonation />)}</ul>
            )}
          </>
        )}
      </div>
    </div>
  );
}

const STAR_WORDS = ["", "Poor", "Fair", "Good", "Very good", "Excellent"];

function StarInput({ value, onChange }: { value: number; onChange: (v: number) => void }) {
  const [hover, setHover] = useState(0);
  const shown = hover || value;
  return (
    <div>
      <div role="radiogroup" aria-label="Rating" className="flex items-center gap-1" onMouseLeave={() => setHover(0)}>
        {[1, 2, 3, 4, 5].map((i) => (
          <button key={i} type="button" role="radio" aria-checked={value === i} aria-label={`${i} star${i > 1 ? "s" : ""}`}
            onMouseEnter={() => setHover(i)} onClick={() => onChange(i)}
            className="rounded p-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
            <Star className={cn("size-8 transition-colors", i <= shown ? "fill-amber-400 text-amber-400" : "text-muted-foreground/40")} />
          </button>
        ))}
        <span className="ml-2 text-sm font-medium text-muted-foreground" aria-live="polite">{STAR_WORDS[shown]}</span>
      </div>
    </div>
  );
}

/** Reviews on one donation, plus the form for the donor or the collecting NGO. */
export function DonationReviews({ donationId }: { donationId: string }) {
  return <WorkReviews context="food" id={donationId} />;
}

/** Reviews on one e-waste collection, plus the form for the citizen or the recycler. */
export function EwasteReviews({ requestId }: { requestId: string }) {
  return <WorkReviews context="ewaste" id={requestId} />;
}

function WorkReviews({ context, id: donationId }: { context: ReviewContext; id: string }) {
  const qc = useQueryClient();
  const base = context === "food" ? `/food/donations/${donationId}` : `/ewaste/requests/${donationId}`;
  const key = ["work-reviews", context, donationId];
  const { data } = useQuery({
    queryKey: key,
    queryFn: async () => (await api.get<DonationReviewState>(`${base}/reviews`)).data,
  });
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const submit = useMutation({
    mutationFn: async () => (await api.post<Review>(`${base}/reviews`, { rating, comment: comment.trim() || null })).data,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: key });
      void qc.invalidateQueries({ queryKey: context === "food" ? ["food", "donation", donationId] : ["ewaste", "request", donationId] });
      void qc.invalidateQueries({ queryKey: ["reviews"] });
      void qc.invalidateQueries({ queryKey: ["history"] });
    },
    onError: (err) => setFormError(errorMessage(err)),
  });

  if (!data || (!data.your_role && data.reviews.length === 0)) return null;
  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (!rating) return setFormError("Choose a star rating.");
    submit.mutate();
  };

  return (
    <Card id="reviews" className="scroll-mt-24">
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base"><MessageSquareQuote className="size-4" aria-hidden="true" /> Reviews</CardTitle>
        <CardDescription>
          {data.can_review
            ? `How was it working with ${data.subject_name ?? "them"}? Your review helps others on EcoLoop.`
            : data.your_role && data.reason ? data.reason
              : context === "food" ? "What the donor and the NGO said about this donation." : "What the requester and the recycler said about this collection."}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {data.can_review && (
          <form onSubmit={onSubmit} className="space-y-3 rounded-xl border bg-muted/30 p-4">
            <StarInput value={rating} onChange={setRating} />
            <div className="space-y-1.5">
              <label htmlFor={`review-${donationId}`} className="text-sm font-medium">Comment <span className="font-normal text-muted-foreground">(optional)</span></label>
              <textarea id={`review-${donationId}`} value={comment} onChange={(e) => setComment(e.target.value)} maxLength={1000} rows={3}
                placeholder="Punctual? Food as described? Easy to coordinate?"
                className="w-full rounded-md border bg-background px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring" />
              <p className="text-xs text-muted-foreground">
                Shown with {data.your_role === "ngo" ? "your NGO's name" : data.your_role === "recycler" ? "your organization's name" : "your first name"}. Reviews can't be edited later.
              </p>
            </div>
            {formError && <FormAlert>{formError}</FormAlert>}
            <Button type="submit" disabled={submit.isPending}>{submit.isPending && <Loader2 className="animate-spin" aria-hidden="true" />} Post review</Button>
          </form>
        )}
        {data.reviews.length > 0 ? (
          <ul className="divide-y">{data.reviews.map((r) => <ReviewItem key={r.id} r={r} />)}</ul>
        ) : !data.can_review ? null : <p className="text-sm text-muted-foreground">No reviews on this donation yet.</p>}
      </CardContent>
    </Card>
  );
}

/** "Your reputation" on the Account page: the donor's own rating and each NGO's. */
export function ReputationCard({ userId, isDonor, isCitizen, orgs }: {
  userId: string; isDonor: boolean; isCitizen: boolean; orgs: { id: string; name: string }[];
}) {
  const subjects: (ReviewSubject & { label: string })[] = [
    ...(isDonor ? [{ kind: "user" as const, id: userId, context: "food" as const, label: "As a food donor" }] : []),
    ...(isCitizen ? [{ kind: "user" as const, id: userId, context: "ewaste" as const, label: "As an e-waste requester" }] : []),
    ...orgs.map((o) => ({ kind: "organization" as const, id: o.id, label: o.name })),
  ];
  if (subjects.length === 0) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Your reputation</CardTitle>
        <CardDescription>Ratings from completed work: donors and NGOs rate each other after a donation, citizens and recyclers after a collection.</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3 sm:grid-cols-2">
        {subjects.map((s) => <ReputationTile key={s.kind + s.id + (s.context ?? "")} subject={s} />)}
      </CardContent>
    </Card>
  );
}

export function ReputationTile({ subject }: { subject: ReviewSubject & { label: string } }) {
  const [open, setOpen] = useState(false);
  const { data } = useQuery({
    queryKey: ["reviews", subject.kind, subject.id, subject.context ?? "all"],
    queryFn: async () => (await api.get<RatingSummary>(summaryUrl(subject))).data,
  });
  const r = data?.rating;
  return (
    <div className="rounded-xl border p-4">
      <p className="text-sm text-muted-foreground">{subject.label}</p>
      <div className="mt-1 flex items-end gap-2">
        <span className="font-display text-3xl font-semibold text-forest-950">{r?.average?.toFixed(1) ?? "–"}</span>
        <span className="pb-1"><Stars value={r?.average ?? 0} size="md" /></span>
      </div>
      <p className="text-xs text-muted-foreground">{r ? (r.count ? `${r.count} review${r.count === 1 ? "" : "s"}` : "No reviews yet") : "Loading…"}</p>
      {r && r.count > 0 && <Button variant="link" size="sm" className="h-auto px-0" onClick={() => setOpen(true)}>Read reviews</Button>}
      {open && <ReviewsDialog subject={subject} onClose={() => setOpen(false)} />}
    </div>
  );
}
