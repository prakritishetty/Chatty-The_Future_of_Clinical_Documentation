"""Tooth shade from a phone photo: gray-card normalisation -> CIELAB -> nearest calibrated shade by CIEDE2000."""
import io
import math

import numpy as np
from PIL import Image, ImageOps

_RGB_TO_XYZ = np.array([
    [0.4124564, 0.3575761, 0.1804375],
    [0.2126729, 0.7151522, 0.0721750],
    [0.0193339, 0.1191920, 0.9503041],
])
_WHITE_D65 = np.array([0.95047, 1.0, 1.08883])

PERCEPTIBILITY_DE00 = 0.8
ACCEPTABILITY_DE00 = 1.8


def srgb_to_linear(rgb: np.ndarray) -> np.ndarray:
    c = rgb / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _f(t: np.ndarray) -> np.ndarray:
    d = 6 / 29
    return np.where(t > d**3, np.cbrt(t), t / (3 * d * d) + 4 / 29)


def linear_rgb_to_lab(lin: np.ndarray) -> np.ndarray:
    xyz = lin @ _RGB_TO_XYZ.T
    fx, fy, fz = (_f(xyz[..., i] / _WHITE_D65[i]) for i in range(3))
    return np.stack([116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)], axis=-1)


def lab_to_y(L: float) -> float:
    fy = (L + 16) / 116
    return fy**3 if fy > 6 / 29 else 3 * (6 / 29) ** 2 * (fy - 4 / 29)


def ciede2000(lab1, lab2, kL: float = 1.0, kC: float = 1.0, kH: float = 1.0) -> float:
    """Sharma, Wu & Dalal (2005) formulation."""
    L1, a1, b1 = lab1
    L2, a2, b2 = lab2
    C1, C2 = math.hypot(a1, b1), math.hypot(a2, b2)
    Cbar = (C1 + C2) / 2
    G = 0.5 * (1 - math.sqrt(Cbar**7 / (Cbar**7 + 25**7)))
    a1p, a2p = (1 + G) * a1, (1 + G) * a2
    C1p, C2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360 if C1p else 0.0
    h2p = math.degrees(math.atan2(b2, a2p)) % 360 if C2p else 0.0
    dLp = L2 - L1
    dCp = C2p - C1p
    if C1p * C2p == 0:
        dhp = 0.0
    elif abs(h2p - h1p) <= 180:
        dhp = h2p - h1p
    elif h2p - h1p > 180:
        dhp = h2p - h1p - 360
    else:
        dhp = h2p - h1p + 360
    dHp = 2 * math.sqrt(C1p * C2p) * math.sin(math.radians(dhp / 2))
    Lbp = (L1 + L2) / 2
    Cbp = (C1p + C2p) / 2
    if C1p * C2p == 0:
        hbp = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hbp = (h1p + h2p) / 2
    elif h1p + h2p < 360:
        hbp = (h1p + h2p + 360) / 2
    else:
        hbp = (h1p + h2p - 360) / 2
    T = (
        1
        - 0.17 * math.cos(math.radians(hbp - 30))
        + 0.24 * math.cos(math.radians(2 * hbp))
        + 0.32 * math.cos(math.radians(3 * hbp + 6))
        - 0.20 * math.cos(math.radians(4 * hbp - 63))
    )
    dtheta = 30 * math.exp(-(((hbp - 275) / 25) ** 2))
    Rc = 2 * math.sqrt(Cbp**7 / (Cbp**7 + 25**7))
    Sl = 1 + 0.015 * (Lbp - 50) ** 2 / math.sqrt(20 + (Lbp - 50) ** 2)
    Sc = 1 + 0.045 * Cbp
    Sh = 1 + 0.015 * Cbp * T
    Rt = -math.sin(math.radians(2 * dtheta)) * Rc
    return math.sqrt(
        (dLp / (kL * Sl)) ** 2 + (dCp / (kC * Sc)) ** 2 + (dHp / (kH * Sh)) ** 2 + Rt * (dCp / (kC * Sc)) * (dHp / (kH * Sh))
    )


def _crop(img: np.ndarray, box) -> np.ndarray:
    h, w = img.shape[:2]
    x0, y0, x1, y1 = box
    x0, x1 = sorted((int(round(x0 * w)), int(round(x1 * w))))
    y0, y1 = sorted((int(round(y0 * h)), int(round(y1 * h))))
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(w, max(x1, x0 + 1)), min(h, max(y1, y0 + 1))
    return img[y0:y1, x0:x1].reshape(-1, 3)


def load_rgb(data: bytes) -> np.ndarray:
    with Image.open(io.BytesIO(data)) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((2400, 2400))
        return np.asarray(img, dtype=np.float64)


def measure(rgb: np.ndarray, tooth_box, gray_box, gray_L: float = 50.0) -> dict:
    """Boxes are [x0, y0, x1, y1] in 0..1 image coordinates."""
    gray = _crop(rgb, gray_box)
    tooth = _crop(rgb, tooth_box)
    if len(gray) < 25 or len(tooth) < 25:
        raise ValueError("Select a larger area on the tooth and on the gray card")
    gray_ok = gray[(gray < 250).all(axis=1) & (gray > 5).all(axis=1)]
    if len(gray_ok) < 25:
        raise ValueError("The gray card is over- or under-exposed; retake without flash glare")
    gray_lin = srgb_to_linear(gray_ok).mean(axis=0)
    gains = lab_to_y(gray_L) / np.maximum(gray_lin, 1e-6)

    clipped = (tooth >= 250).any(axis=1)
    usable = tooth[~clipped]
    if len(usable) < 25:
        raise ValueError("The tooth area is washed out by glare; retake with cross-polarised light or less flash")
    lum = usable.mean(axis=1)
    usable = usable[lum <= np.percentile(lum, 95)]
    lab = linear_rgb_to_lab(np.clip(srgb_to_linear(usable) * gains, 0, 1))
    L, a, b = np.median(lab, axis=0)
    gray_spread = float(np.std(gray_ok.mean(axis=1)) / max(gray_ok.mean(), 1e-6))
    return {
        "lab": {"L": round(float(L), 2), "a": round(float(a), 2), "b": round(float(b), 2)},
        "quality": {
            "tooth_pixels": int(len(usable)),
            "glare_fraction": round(float(clipped.mean()), 3),
            "gray_unevenness": round(gray_spread, 3),
            "warnings": [
                w for w, bad in (
                    ("Uneven light on the gray card", gray_spread > 0.08),
                    ("A lot of glare on the tooth", clipped.mean() > 0.2),
                ) if bad
            ],
        },
    }


def rank_shades(lab: dict, refs: list[dict]) -> list[dict]:
    target = (lab["L"], lab["a"], lab["b"])
    ranked = sorted(
        ({"shade": r["shade"], "de00": round(ciede2000(target, (r["L"], r["a"], r["b"])), 2)} for r in refs),
        key=lambda m: m["de00"],
    )
    for m in ranked:
        m["verdict"] = (
            "indistinguishable" if m["de00"] <= PERCEPTIBILITY_DE00
            else "acceptable" if m["de00"] <= ACCEPTABILITY_DE00
            else "visible difference"
        )
    return ranked[:5]
