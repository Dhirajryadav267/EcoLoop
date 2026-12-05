import { Loader2, Sparkles } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/services/api";

export interface ListingSuggestion {
  source: "ai" | "rules";
  title: string | null;
  description: string | null;
  category: string | null;
  diet: string | null;
  quantity: number | null;
  quantity_unit: string | null;
  missing: string[];
  questions: string[];
  notice: string | null;
  disclaimer: string;
}

/** "Describe it in your own words" → suggestions the donor reviews. */
export function ListingAssistant({ onApply }: { onApply: (s: ListingSuggestion) => string[] }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ s: ListingSuggestion; filled: string[] } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const run = async () => {
    if (text.trim().length < 10) return setError("Write a little more, e.g. what the food is and how much there is.");
    setBusy(true);
    setError(null);
    try {
      const { data } = await api.post<ListingSuggestion>("/ai/food-listing", { text: text.trim() });
      setResult({ s: data, filled: onApply(data) });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-lg border border-forest-100 bg-forest-50/50 p-4">
      <label htmlFor="assist-text" className="flex items-center gap-1.5 text-sm font-medium text-forest-900">
        <Sparkles className="size-4" aria-hidden="true" /> Describe it in your own words (optional)
      </label>
      <textarea
        id="assist-text"
        rows={3}
        maxLength={2000}
        value={text}
        onChange={(e) => setText(e.target.value)}
        className="mt-2 w-full rounded-md border border-input bg-card px-3 py-2 text-sm"
        placeholder="e.g. Leftover veg biryani from our lunch buffet, about 40 plates, packed in steel containers."
      />
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <Button type="button" size="sm" variant="outline" onClick={run} disabled={busy}>
          {busy ? <Loader2 className="animate-spin" aria-hidden="true" /> : <Sparkles aria-hidden="true" />} Fill the form from this
        </Button>
        {error && <span className="text-sm text-destructive" role="alert">{error}</span>}
      </div>
      {result && (
        <div className="mt-3 space-y-1 text-sm" role="status">
          <p>
            {result.filled.length ? `Filled: ${result.filled.join(", ")}.` : "Nothing new to fill in."}{" "}
            <span className="text-muted-foreground">{result.s.disclaimer}</span>
          </p>
          {result.s.notice && <p className="text-muted-foreground">{result.s.notice}</p>}
          {result.s.questions.length > 0 && (
            <ul className="list-inside list-disc text-muted-foreground">
              {result.s.questions.map((q) => <li key={q}>{q}</li>)}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
