/**
 * Shrinks a photo in the browser before it is uploaded: the longest side is
 * capped, the image is re-encoded (WebP where supported, otherwise JPEG) and
 * metadata such as GPS location is dropped because only pixels are redrawn.
 * If the browser can't decode the file, or the result isn't smaller, the
 * original is returned unchanged.
 */
export const MAX_EDGE = 1600;
const QUALITY = 0.8;

export interface Compressed {
  file: File;
  compressed: boolean;
}

function toBlob(canvas: HTMLCanvasElement, type: string, quality: number): Promise<Blob | null> {
  return new Promise((resolve) => canvas.toBlob(resolve, type, quality));
}

export async function compressImage(file: File, maxEdge = MAX_EDGE): Promise<Compressed> {
  if (typeof createImageBitmap !== "function" || typeof document === "undefined") return { file, compressed: false };
  let bitmap: ImageBitmap;
  try {
    bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    return { file, compressed: false };
  }
  try {
    const scale = Math.min(1, maxEdge / Math.max(bitmap.width, bitmap.height));
    const width = Math.max(1, Math.round(bitmap.width * scale));
    const height = Math.max(1, Math.round(bitmap.height * scale));
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    if (!ctx) return { file, compressed: false };
    ctx.fillStyle = "#fff"; // transparent PNGs become white, not black, as JPEG
    ctx.fillRect(0, 0, width, height);
    ctx.drawImage(bitmap, 0, 0, width, height);

    // Safari can't encode WebP and silently returns PNG; fall back to JPEG then.
    let blob = await toBlob(canvas, "image/webp", QUALITY);
    if (!blob || blob.type !== "image/webp") blob = await toBlob(canvas, "image/jpeg", QUALITY);
    if (!blob || (blob.size >= file.size && scale === 1 && ["image/jpeg", "image/png", "image/webp"].includes(file.type))) {
      return { file, compressed: false };
    }
    const ext = blob.type === "image/webp" ? "webp" : "jpg";
    const name = (file.name.replace(/\.[^.]+$/, "") || "photo") + "." + ext;
    return { file: new File([blob], name, { type: blob.type, lastModified: Date.now() }), compressed: true };
  } finally {
    bitmap.close();
  }
}
