import { ImagePlus, Loader2, X } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/services/api";

const TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_BYTES = 5 * 1024 * 1024;

interface Ticket {
  file_id: string;
  upload_url: string;
}

/**
 * Uploads straight from the browser to storage using a short-lived signed URL
 * (never through the API, which keeps large files off serverless functions),
 * then asks the API to verify the stored file.
 */
export function PhotoUpload({
  purpose,
  value,
  previewUrl,
  onChange,
}: {
  purpose: "food_photo" | "ewaste_photo";
  value: string | null;
  previewUrl: string | null;
  onChange: (fileId: string | null, url: string | null) => void;
}) {
  const inputId = useId();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const pick = async (file: File | undefined) => {
    if (!file) return;
    setError(null);
    if (!TYPES.includes(file.type)) return setError("Use a JPEG, PNG or WebP photo.");
    if (file.size > MAX_BYTES) return setError("The photo must be under 5 MB.");
    setBusy(true);
    try {
      const { data: ticket } = await api.post<Ticket>("/uploads", { purpose, content_type: file.type, size_bytes: file.size });
      const put = await fetch(ticket.upload_url, {
        method: "PUT",
        headers: { "Content-Type": file.type, "x-upsert": "false" },
        body: file,
      });
      if (!put.ok) throw new Error(`Upload failed (${put.status}).`);
      const { data } = await api.post<{ file_id: string; url: string | null }>(`/uploads/${ticket.file_id}/complete`);
      onChange(data.file_id, data.url ?? URL.createObjectURL(file));
    } catch (err) {
      setError(err instanceof Error && !("isAxiosError" in err) ? err.message : errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-2">
      {value && previewUrl ? (
        <div className="relative inline-block">
          <img src={previewUrl} alt="Uploaded food" className="h-40 w-56 rounded-lg border object-cover" />
          <button
            type="button"
            onClick={() => onChange(null, null)}
            className="absolute right-1.5 top-1.5 rounded-full bg-black/60 p-1 text-white hover:bg-black/80"
            aria-label="Remove photo"
          >
            <X className="size-4" />
          </button>
        </div>
      ) : (
        <label
          htmlFor={inputId}
          className="flex h-32 w-full cursor-pointer flex-col items-center justify-center gap-1 rounded-lg border border-dashed bg-muted/40 text-sm text-muted-foreground hover:bg-muted has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring sm:w-72"
        >
          {busy ? <Loader2 className="size-6 animate-spin" aria-hidden="true" /> : <ImagePlus className="size-6" aria-hidden="true" />}
          {busy ? "Uploading…" : "Add a photo (JPEG, PNG or WebP, up to 5 MB)"}
          <input
            id={inputId}
            type="file"
            accept={TYPES.join(",")}
            className="sr-only"
            disabled={busy}
            onChange={(e) => {
              void pick(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
        </label>
      )}
      {error && (
        <p className="text-sm text-destructive" role="alert">
          {error}{" "}
          <Button type="button" variant="link" size="sm" className="h-auto p-0" onClick={() => setError(null)}>
            Dismiss
          </Button>
        </p>
      )}
    </div>
  );
}
