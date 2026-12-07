"""OpenCV preprocessing for runway imagery (PRD v2 research doc, section 4.1).

Steps:
1. Magic-byte check: only JPEG, PNG and WebP are accepted.
2. Decode with Pillow, apply EXIF orientation, convert to BGR uint8 for OpenCV.
3. Size checks: reject tiny images, downscale very large ones (keeps aspect).
4. Optional CLAHE on the L channel (off by default: evaluate against raw RGB).
5. ``letterbox`` helper for fixed-size model input (ONNX path; Ultralytics
   letterboxes internally when given the oriented image).

All coordinates downstream refer to the oriented image returned here, scaled
back to its pre-downscale size by ``PreprocessedImage.scale``.
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass, field

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

Image.MAX_IMAGE_PIXELS = 100_000_000  # decompression-bomb guard (~100 MP)

MIN_SIDE_PX = 64
DEFAULT_MAX_SIDE_PX = 4096


class ImageValidationError(ValueError):
    """Raised for unsupported, corrupt or out-of-bounds images."""


def sniff_format(data: bytes) -> str | None:
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


@dataclass
class PreprocessConfig:
    max_side_px: int = DEFAULT_MAX_SIDE_PX
    apply_clahe: bool = False
    clahe_clip_limit: float = 2.0
    clahe_tile_grid: int = 8


@dataclass
class PreprocessedImage:
    image_bgr: np.ndarray  # possibly downscaled, oriented, BGR uint8
    original_width: int  # oriented size before any downscale
    original_height: int
    scale: float  # image_bgr size = original size * scale
    original_format: str
    exif_orientation_applied: bool
    sha256: str
    steps: list[str] = field(default_factory=list)

    @property
    def width(self) -> int:
        return int(self.image_bgr.shape[1])

    @property
    def height(self) -> int:
        return int(self.image_bgr.shape[0])

    def summary(self) -> dict:
        return {
            "steps": self.steps,
            "processed_size": [self.width, self.height],
            "scale_to_original": round(1.0 / self.scale, 6),
        }


def apply_clahe(image_bgr: np.ndarray, clip_limit: float = 2.0, tile_grid: int = 8) -> np.ndarray:
    """Contrast-limited histogram equalization on luminance only (colors kept)."""
    lab = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(tile_grid, tile_grid))
    return cv2.cvtColor(cv2.merge((clahe.apply(l_chan), a_chan, b_chan)), cv2.COLOR_LAB2BGR)


def preprocess_image(data: bytes, config: PreprocessConfig | None = None) -> PreprocessedImage:
    config = config or PreprocessConfig()
    if not data:
        raise ImageValidationError("Empty image payload")
    fmt = sniff_format(data)
    if fmt is None:
        raise ImageValidationError("Unsupported image type: only JPEG, PNG and WebP are accepted")

    try:
        with Image.open(io.BytesIO(data)) as pil:
            pil.load()
            orientation = pil.getexif().get(0x0112, 1)
            oriented = ImageOps.exif_transpose(pil)
            rgb = oriented.convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ImageValidationError(f"Image could not be decoded: {exc}") from exc

    image = cv2.cvtColor(np.asarray(rgb), cv2.COLOR_RGB2BGR)
    h, w = image.shape[:2]
    if min(h, w) < MIN_SIDE_PX:
        raise ImageValidationError(f"Image too small ({w}x{h}); minimum side is {MIN_SIDE_PX}px")

    steps = ["decode", "exif_orientation" if orientation not in (None, 1) else "exif_orientation_none"]
    scale = 1.0
    if max(h, w) > config.max_side_px:
        scale = config.max_side_px / float(max(h, w))
        image = cv2.resize(image, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)
        steps.append(f"downscale_max_side_{config.max_side_px}")
    if config.apply_clahe:
        image = apply_clahe(image, config.clahe_clip_limit, config.clahe_tile_grid)
        steps.append("clahe_luminance")

    return PreprocessedImage(
        image_bgr=np.ascontiguousarray(image),
        original_width=w,
        original_height=h,
        scale=scale,
        original_format=fmt,
        exif_orientation_applied=orientation not in (None, 1),
        sha256=hashlib.sha256(data).hexdigest(),
        steps=steps,
    )


def letterbox(
    image_bgr: np.ndarray, size: int = 640, color: tuple[int, int, int] = (114, 114, 114)
) -> tuple[np.ndarray, float, tuple[int, int]]:
    """Resize keeping aspect ratio and pad to ``size`` x ``size``.

    Returns (padded image, ratio, (pad_x, pad_y)). Map a box back with
    ``(x - pad_x) / ratio``.
    """
    h, w = image_bgr.shape[:2]
    ratio = min(size / h, size / w)
    nw, nh = round(w * ratio), round(h * ratio)
    resized = cv2.resize(image_bgr, (nw, nh), interpolation=cv2.INTER_LINEAR)
    pad_x, pad_y = (size - nw) // 2, (size - nh) // 2
    out = cv2.copyMakeBorder(
        resized, pad_y, size - nh - pad_y, pad_x, size - nw - pad_x, cv2.BORDER_CONSTANT, value=color
    )
    return out, ratio, (pad_x, pad_y)
