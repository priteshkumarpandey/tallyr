import io

import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageFilter

LEVELS = ("clean", "light", "heavy")
# rotation in degrees, blur radius, noise sigma, speckle rate, JPEG quality
_SETTINGS = {
    "light": (0.6, 0.5, 6.0, 0.0, 85),
    "heavy": (1.5, 1.1, 18.0, 0.002, 35),
}


def rasterize(pdf: bytes, dpi: int = 150) -> Image.Image:
    page = pdfium.PdfDocument(pdf)[0]
    image: Image.Image = page.render(scale=dpi / 72).to_pil()
    return image.convert("RGB")


def degrade(image: Image.Image, level: str, seed: int) -> Image.Image:
    if level == "clean":
        return image
    angle, blur, sigma, speckle, quality = _SETTINGS[level]
    rng = np.random.default_rng(seed)
    out = image.rotate(
        float(rng.uniform(-angle, angle)),
        resample=Image.Resampling.BICUBIC,
        fillcolor=(255, 255, 255),
    ).filter(ImageFilter.GaussianBlur(blur))
    pixels = np.asarray(out, dtype=np.float64)
    pixels = pixels + rng.normal(0, sigma, pixels.shape[:2])[..., None]
    pixels[rng.random(pixels.shape[:2]) < speckle] = 0
    noisy = Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8))
    buffer = io.BytesIO()
    noisy.save(buffer, "JPEG", quality=quality)
    return Image.open(io.BytesIO(buffer.getvalue())).convert("RGB")
