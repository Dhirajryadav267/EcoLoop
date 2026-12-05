import { afterEach, describe, expect, it, vi } from "vitest";

import { compressImage } from "@/utils/compressImage";

afterEach(() => vi.unstubAllGlobals());

describe("compressImage", () => {
  it("returns the original when the browser can't decode images", async () => {
    vi.stubGlobal("createImageBitmap", undefined);
    const file = new File([new Uint8Array(10)], "a.png", { type: "image/png" });
    expect(await compressImage(file)).toEqual({ file, compressed: false });
  });

  it("scales large photos down and re-encodes them", async () => {
    const close = vi.fn();
    vi.stubGlobal("createImageBitmap", vi.fn(async () => ({ width: 4000, height: 3000, close })));
    const drawImage = vi.fn();
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({ drawImage, fillRect: vi.fn(), fillStyle: "" } as never);
    vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation(function (this: HTMLCanvasElement, cb, type) {
      cb(new Blob([new Uint8Array(50)], { type: type ?? "image/png" }));
    });
    const big = new File([new Uint8Array(5000)], "IMG_1.HEIC", { type: "image/heic" });
    const { file, compressed } = await compressImage(big);
    expect(compressed).toBe(true);
    expect(file.type).toBe("image/webp");
    expect(file.name).toBe("IMG_1.webp");
    expect(drawImage).toHaveBeenCalledWith(expect.anything(), 0, 0, 1600, 1200);
    expect(close).toHaveBeenCalled();
  });
});
