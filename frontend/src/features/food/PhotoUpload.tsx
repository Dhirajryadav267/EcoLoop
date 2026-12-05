import { Camera, ImagePlus, Loader2, X } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/services/api";
import { compressImage } from "@/utils/compressImage";

const TYPES = ["image/jpeg", "image/png", "image/webp"];
/** Limit for what is stored (after compression). */
const MAX_BYTES = 5 * 1024 * 1024;
/** Limit for what the user picks; phone cameras produce large files that we shrink first. */
const MAX_PICK_BYTES = 30 * 1024 * 1024;

interface Ticket {
  file_id: string;
  upload_url: string;
}

/**
 * Uploads straight from the browser to storage using a short-lived signed URL
 * (never through the API, which keeps large files off serverless functions),
 * then asks the API to verify the stored file. Photos are resized and
 * re-encoded in the browser first to save storage and data.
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
  const cameraId = useId();
  const [busy, setBusy] = useState<false | "compressing" | "uploading">(false);
  const [error, setError] = useState<string | null>(null);

  const pick = async (picked: File | undefined) => {
    if (!picked) return;
    setError(null);
    if (!picked.type.startsWith("image/")) return setError("Choose a photo (JPEG, PNG or WebP).");
    if (picked.size > MAX_PICK_BYTES) return setError("That photo is too large. Choose one under 30 MB.");
    setBusy("compressing");
    try {
      const { file } = await compressImage(picked);
      if (!TYPES.includes(file.type)) throw new Error("This photo format isn't supported here. Use a JPEG, PNG or WebP photo.");
      if (file.size > MAX_BYTES) throw new Error("The photo is still over 5 MB after compression. Try a smaller one.");
      setBusy("uploading");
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
          <img src={previewUrl} alt="Uploaded photo" className="h-40 w-56 rounded-lg border object-cover" />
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
        <div className="flex w-full flex-col gap-2 sm:w-auto sm:flex-row">
          <label
            htmlFor={cameraId}
            className="flex h-28 flex-1 cursor-pointer flex-col items-center justify-center gap-1 rounded-lg border border-dashed bg-muted/40 px-4 text-sm text-muted-foreground hover:bg-muted has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring has-[:disabled]:cursor-wait sm:w-44"
          >
            <Camera className="size-6" aria-hidden="true" />
            Take a photo
            <input
              id={cameraId}
              type="file"
              accept="image/*"
              capture="environment"
              className="sr-only"
              disabled={!!busy}
              onChange={(e) => {
                void pick(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
          </label>
          <label
            htmlFor={inputId}
            className="flex h-28 flex-1 cursor-pointer flex-col items-center justify-center gap-1 rounded-lg border border-dashed bg-muted/40 px-4 text-sm text-muted-foreground hover:bg-muted has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring has-[:disabled]:cursor-wait sm:w-44"
          >
            <ImagePlus className="size-6" aria-hidden="true" />
            Choose from gallery
            <input
              id={inputId}
              type="file"
              accept="image/*"
              className="sr-only"
              disabled={!!busy}
              onChange={(e) => {
                void pick(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
          </label>
        </div>
      )}
      {busy && (
        <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status">
          <Loader2 className="size-4 animate-spin" aria-hidden="true" />
          {busy === "compressing" ? "Optimising photo…" : "Uploading…"}
        </p>
      )}
      {!busy && !value && <p className="text-xs text-muted-foreground">Photos are resized and compressed before upload.</p>}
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
