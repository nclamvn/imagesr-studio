const MAX_SIDE = 256;
const MIN_SIDE = 80;
const WIDE_STEP = 4;

// On soft edges, short-step contrast is small compared with wide-step contrast.
// Measure the central area so sharp picture borders and background edges matter less.
export function hasSevereBlur(luma, width, height) {
  if (Math.min(width, height) < MIN_SIDE) return false;
  const left = Math.round(width * .25);
  const right = width - left;
  const top = Math.round(height * .22);
  const bottom = Math.round(height * .70);
  let narrowX = 0;
  let narrowY = 0;
  let wideX = 0;
  let wideY = 0;
  for (let y = top; y < bottom; y++) {
    for (let x = left; x < right; x++) {
      const i = y * width + x;
      narrowX += (luma[i - 1] - luma[i + 1]) ** 2;
      narrowY += (luma[i - width] - luma[i + width]) ** 2;
      wideX += (luma[i - WIDE_STEP] - luma[i + WIDE_STEP]) ** 2;
      wideY += (luma[i - WIDE_STEP * width] - luma[i + WIDE_STEP * width]) ** 2;
    }
  }
  const wide = wideX + wideY;
  const area = (right - left) * (bottom - top);
  if (wide < 8 ** 2 * area) return false;
  if (Math.sqrt((narrowX + narrowY) / wide) <= .33) return true;

  // Strong directional blur can be hidden in the combined score.
  if (Math.min(wideX, wideY) < .25 * wide) return false;
  const ratioX = Math.sqrt(narrowX / wideX);
  const ratioY = Math.sqrt(narrowY / wideY);
  const softerAxis = Math.min(ratioX, ratioY);
  return softerAxis <= .32 && softerAxis <= .82 * Math.max(ratioX, ratioY);
}

export function portraitBlurAdvice(image) {
  const factor = Math.min(1, MAX_SIDE / Math.max(image.naturalWidth, image.naturalHeight));
  const width = Math.round(image.naturalWidth * factor);
  const height = Math.round(image.naturalHeight * factor);
  if (Math.min(width, height) < MIN_SIDE) return false;
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d", { alpha: false, willReadFrequently: true });
  if (!context) return false;
  context.fillStyle = "white";
  context.fillRect(0, 0, width, height);
  context.imageSmoothingQuality = "high";
  context.drawImage(image, 0, 0, width, height);
  const pixels = context.getImageData(0, 0, width, height).data;
  const luma = new Float32Array(width * height);
  for (let i = 0, p = 0; i < luma.length; i++, p += 4) {
    luma[i] = .299 * pixels[p] + .587 * pixels[p + 1] + .114 * pixels[p + 2];
  }
  return hasSevereBlur(luma, width, height);
}
