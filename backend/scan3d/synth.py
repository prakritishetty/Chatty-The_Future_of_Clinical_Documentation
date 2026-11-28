"""Synthetic lower arch on the marker board, rendered by exact ray casting. Ground truth for the accuracy benchmark."""
from dataclasses import dataclass, field

import numpy as np

from .board import BoardSpec, texture
from .camera import Camera, look_at, pixel_rays

KIND_NONE, KIND_BOARD, KIND_BACKGROUND, KIND_TOOTH = 0, 1, 2, 3


@dataclass
class Ellipsoid:
    center: np.ndarray
    axes: np.ndarray
    yaw: float
    tooth: int
    R: np.ndarray = field(init=False)
    A: np.ndarray = field(init=False)

    def __post_init__(self):
        c, s = np.cos(self.yaw), np.sin(self.yaw)
        self.R = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
        self.A = self.R @ np.diag(1.0 / self.axes**2) @ self.R.T

    def top(self) -> np.ndarray:
        return self.center + np.array([0.0, 0.0, -self.axes[2]])


@dataclass
class Scene:
    spec: BoardSpec
    parts: list[Ellipsoid]
    center: np.ndarray
    landmarks: dict
    texture_amp: float = 0.10
    texture_freq: float = 2.2
    board_ppm: float = 24.0
    board_tex: np.ndarray = field(init=False, repr=False)

    def __post_init__(self):
        self.board_tex = texture(self.spec, self.board_ppm).astype(np.float32) / 255.0


# Lower arch, midline to back: mesiodistal width, buccolingual width, crown height (mm).
_HALF_ARCH = [
    ("central incisor", 5.4, 6.0, 8.5, 0),
    ("lateral incisor", 5.9, 6.3, 8.5, 0),
    ("canine", 6.9, 7.5, 9.5, 0),
    ("first premolar", 7.0, 7.7, 7.5, 2),
    ("second premolar", 7.1, 8.0, 7.0, 2),
    ("first molar", 11.0, 10.5, 6.5, 4),
    ("second molar", 10.5, 10.0, 6.0, 4),
]


def lower_arch(spec: BoardSpec | None = None, texture_amp: float = 0.10, texture_freq: float = 2.2) -> Scene:
    spec = spec or BoardSpec()
    cx, cy = spec.width_mm / 2, spec.height_mm / 2 + 8.0
    half_w, depth = 21.0, 26.0
    theta = np.linspace(0, np.pi * 0.72, 4000)
    curve = np.stack([half_w * np.sin(theta), -depth * np.cos(theta)], axis=1)
    arc = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(curve, axis=0), axis=1))])
    parts: list[Ellipsoid] = []
    landmarks: dict[str, np.ndarray] = {}
    gap = 0.15
    for side, quadrant in ((1, 3), (-1, 4)):
        s = 0.0
        for idx, (_, mesiodistal, buccolingual, height, cusps) in enumerate(_HALF_ARCH):
            s_mid = s + mesiodistal / 2
            s += mesiodistal + gap
            k = int(np.searchsorted(arc, s_mid))
            k = min(k, len(theta) - 1)
            th = theta[k]
            x = cx + side * half_w * np.sin(th)
            y = cy - depth * np.cos(th)
            yaw = np.arctan2(depth * np.sin(th), side * half_w * np.cos(th))
            tooth = quadrant * 10 + idx + 1
            body = Ellipsoid(np.array([x, y, 0.0]), np.array([mesiodistal / 2, buccolingual / 2, height]), yaw, tooth)
            parts.append(body)
            if cusps:
                offsets = [(-0.24, 0.0), (0.24, 0.0)] if cusps == 2 else [(-0.24, -0.2), (0.24, -0.2), (-0.24, 0.2), (0.24, 0.2)]
                for j, (ox, oy) in enumerate(offsets):
                    if cusps == 2:
                        local = np.array([0.0, ox * buccolingual, -(height - 0.9)])
                    else:
                        local = np.array([ox * mesiodistal, oy * buccolingual * 1.1, -(height - 0.9)])
                    cusp = Ellipsoid(
                        body.center + body.R @ local,
                        np.array([mesiodistal * 0.22, buccolingual * 0.22, 1.2]),
                        yaw,
                        tooth,
                    )
                    parts.append(cusp)
                    if idx == 5 and j == 0:
                        landmarks[f"{tooth}_cusp"] = cusp.top()
    center = np.array([cx, cy - 5.0, 0.0])
    return Scene(spec, parts, center, landmarks, texture_amp=texture_amp, texture_freq=texture_freq)


def _hash3(ix, iy, iz):
    h = (ix * 73856093) ^ (iy * 19349663) ^ (iz * 83492791)
    h = (h ^ (h >> 13)) * 1274126177
    h = h ^ (h >> 16)
    return (h & 0xFFFF).astype(np.float32) / 65535.0


def value_noise(P: np.ndarray, freq: float) -> np.ndarray:
    Q = P * freq
    i = np.floor(Q).astype(np.int64)
    f = Q - i
    w = f * f * (3 - 2 * f)
    out = np.zeros(len(P), np.float32)
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                weight = (
                    (w[:, 0] if dx else 1 - w[:, 0])
                    * (w[:, 1] if dy else 1 - w[:, 1])
                    * (w[:, 2] if dz else 1 - w[:, 2])
                )
                out += weight * _hash3(i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz)
    return out


def fbm(P: np.ndarray, freq: float, octaves: int = 3) -> np.ndarray:
    total, amp, norm = np.zeros(len(P), np.float32), 1.0, 0.0
    for o in range(octaves):
        total += amp * value_noise(P, freq * 2**o)
        norm += amp
        amp *= 0.5
    return total / norm


def trace(scene: Scene, K: np.ndarray, R: np.ndarray, t: np.ndarray, width: int, height: int) -> dict:
    C = -R.T @ t
    d = pixel_rays(K, R, width, height)
    t_hit = np.full((height, width), np.inf)
    kind = np.zeros((height, width), np.int8)
    part = np.full((height, width), -1, np.int32)
    with np.errstate(divide="ignore", invalid="ignore"):
        tp = -C[2] / d[..., 2]
    ok = np.isfinite(tp) & (tp > 0)
    t_hit[ok] = tp[ok]
    kind[ok] = KIND_BOARD
    fx, fy, cx, cy = K[0, 0], K[1, 1], K[0, 2], K[1, 2]
    for i, e in enumerate(scene.parts):
        r = float(e.axes.max())
        cc = R @ e.center + t
        if cc[2] - r <= 1e-3:
            x0, x1, y0, y1 = 0, width, 0, height
        else:
            uc, vc = fx * cc[0] / cc[2] + cx, fy * cc[1] / cc[2] + cy
            rad = fx * r / (cc[2] - r) * 1.5 + 3
            x0, x1 = max(0, int(uc - rad)), min(width, int(uc + rad) + 1)
            y0, y1 = max(0, int(vc - rad)), min(height, int(vc + rad) + 1)
            if x0 >= x1 or y0 >= y1:
                continue
        D = d[y0:y1, x0:x1]
        o = ((C - e.center) @ e.R) / e.axes
        dl = (D @ e.R) / e.axes
        a = (dl * dl).sum(-1)
        b = 2 * (dl @ o)
        c = o @ o - 1
        disc = b * b - 4 * a * c
        hit = disc >= 0
        t1 = (-b - np.sqrt(np.where(hit, disc, 0))) / (2 * a)
        z_hit = C[2] + t1 * D[..., 2]
        view_t = t_hit[y0:y1, x0:x1]
        closer = hit & (t1 > 1e-6) & (z_hit <= 0) & (t1 < view_t)
        view_t[closer] = t1[closer]
        kind[y0:y1, x0:x1][closer] = KIND_TOOTH
        part[y0:y1, x0:x1][closer] = i
    finite = np.isfinite(t_hit)
    P = np.where(finite[..., None], C + np.where(finite, t_hit, 0)[..., None] * d, np.nan)
    on_plane = kind == KIND_BOARD
    inside = (P[..., 0] >= 0) & (P[..., 0] <= scene.spec.width_mm) & (P[..., 1] >= 0) & (P[..., 1] <= scene.spec.height_mm)
    kind[on_plane & ~inside] = KIND_BACKGROUND
    return {"points": P, "kind": kind, "part": part, "dirs": d, "center": C}


def _board_albedo(scene: Scene, P: np.ndarray) -> np.ndarray:
    tex = scene.board_tex
    u = np.clip(P[:, 0] * scene.board_ppm - 0.5, 0, tex.shape[1] - 1.001)
    v = np.clip(P[:, 1] * scene.board_ppm - 0.5, 0, tex.shape[0] - 1.001)
    u0, v0 = u.astype(np.int64), v.astype(np.int64)
    fu, fv = u - u0, v - v0
    val = (
        tex[v0, u0] * (1 - fu) * (1 - fv)
        + tex[v0, u0 + 1] * fu * (1 - fv)
        + tex[v0 + 1, u0] * (1 - fu) * fv
        + tex[v0 + 1, u0 + 1] * fu * fv
    )
    return 0.08 + 0.84 * val


def shade(
    scene: Scene, tr: dict, specular: float = 0.0, ambient: float = 0.25, light_pos: np.ndarray | None = None
) -> np.ndarray:
    """Linear RGB in 0..1, shape (H, W, 3). light_pos=None puts the light on the phone (flash); otherwise it is fixed
    in the room, like the dental chair's operating light."""
    P, kind, part = tr["points"], tr["kind"], tr["part"]
    h, w = kind.shape
    rgb = np.zeros((h, w, 3), np.float32)
    normals = np.zeros((h, w, 3))
    normals[...] = (0.0, 0.0, -1.0)
    teeth = kind == KIND_TOOTH
    if teeth.any():
        idx = np.nonzero(teeth)
        pts = P[idx]
        n = np.zeros_like(pts)
        part_ids = part[idx]
        for pid in np.unique(part_ids):
            m = part_ids == pid
            e = scene.parts[pid]
            n[m] = (pts[m] - e.center) @ e.A
        normals[idx] = n / np.linalg.norm(n, axis=1, keepdims=True)
    source = tr["center"] if light_pos is None else light_pos
    L = source - np.nan_to_num(P)
    L /= np.linalg.norm(L, axis=-1, keepdims=True) + 1e-12
    V = tr["center"] - np.nan_to_num(P)
    V /= np.linalg.norm(V, axis=-1, keepdims=True) + 1e-12
    lam = np.clip((normals * L).sum(-1), 0, 1).astype(np.float32)
    half = L + V
    half /= np.linalg.norm(half, axis=-1, keepdims=True) + 1e-12
    spec_term = np.clip((normals * half).sum(-1), 0, 1).astype(np.float32) ** 60
    light = ambient + (1 - ambient) * lam
    board = kind == KIND_BOARD
    if board.any():
        alb = _board_albedo(scene, P[board])
        rgb[board] = (alb * light[board])[:, None] * np.array([1.0, 1.0, 1.0], np.float32)
    bg = kind == KIND_BACKGROUND
    if bg.any():
        alb = 0.32 + 0.08 * fbm(P[bg], 0.4)
        rgb[bg] = (alb * light[bg])[:, None] * np.array([0.85, 0.45, 0.45], np.float32)
    if teeth.any():
        noise = fbm(P[teeth], scene.texture_freq)
        alb = 0.82 * (1 + scene.texture_amp * (2 * noise - 1))
        rgb[teeth] = (alb * light[teeth])[:, None] * np.array([1.0, 0.96, 0.86], np.float32)
        if specular > 0:
            rgb[teeth] += (specular * spec_term[teeth])[:, None]
    return np.clip(rgb, 0, 1)


def render(
    scene: Scene,
    cam: Camera,
    supersample: int = 2,
    noise_sigma: float = 1.0,
    specular: float = 0.0,
    rng: np.random.Generator | None = None,
    ambient: float = 0.25,
    light_pos: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Returns (gray uint8, rgb uint8). Supersampling gives clean anti-aliased marker edges."""
    rng = rng or np.random.default_rng(0)
    ss = supersample
    K = cam.K.copy()
    K[0, 0] *= ss
    K[1, 1] *= ss
    K[0, 2] = ss * K[0, 2] + (ss - 1) / 2
    K[1, 2] = ss * K[1, 2] + (ss - 1) / 2
    tr = trace(scene, K, cam.R, cam.t, cam.width * ss, cam.height * ss)
    lin = shade(scene, tr, specular=specular, ambient=ambient, light_pos=light_pos)
    lin = lin.reshape(cam.height, ss, cam.width, ss, 3).mean(axis=(1, 3))
    srgb = np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * np.power(lin, 1 / 2.4) - 0.055) * 255
    srgb = srgb + rng.normal(0, noise_sigma, srgb.shape)
    rgb = np.clip(np.round(srgb), 0, 255).astype(np.uint8)
    gray = np.clip(np.round(rgb.astype(np.float32) @ np.array([0.299, 0.587, 0.114])), 0, 255).astype(np.uint8)
    return gray, rgb


def chair_light(scene: Scene) -> np.ndarray:
    """A fixed overhead operating light, 40 cm above the mouth and slightly in front."""
    return scene.center + np.array([0.0, -60.0, -400.0])


def capture_path(
    scene: Scene,
    n_frames: int,
    f_px: float,
    width: int,
    height: int,
    distance_mm: float = 95.0,
    rng: np.random.Generator | None = None,
    jitter_mm: float = 1.5,
) -> list[Camera]:
    """Two rings of viewpoints above the arch, like a slow hand-held sweep."""
    from .camera import intrinsics

    rng = rng or np.random.default_rng(1)
    K = intrinsics(f_px, width, height)
    cams = []
    rings = [(0.33, n_frames - n_frames // 2), (0.58, n_frames // 2)]
    for tilt, count in rings:
        for k in range(count):
            ang = 2 * np.pi * (k + 0.5 * (tilt > 0.5)) / count
            radius = distance_mm * np.sin(tilt)
            C = scene.center + np.array([radius * np.cos(ang), radius * np.sin(ang), -distance_mm * np.cos(tilt)])
            C = C + rng.normal(0, jitter_mm, 3)
            target = scene.center + np.array([0.0, 0.0, -4.0]) + rng.normal(0, jitter_mm, 3)
            R, t = look_at(C, target)
            cams.append(Camera(K, R, t, width, height))
    return cams


def gt_surface_samples(scene: Scene, per_part: int = 4000) -> np.ndarray:
    """Points on the visible union of tooth parts (above the board, outside every other part)."""
    n = np.arange(per_part) + 0.5
    phi = np.arccos(1 - 2 * n / per_part)
    theta = np.pi * (1 + 5**0.5) * n
    unit = np.stack([np.cos(theta) * np.sin(phi), np.sin(theta) * np.sin(phi), np.cos(phi)], axis=1)
    out = []
    for i, e in enumerate(scene.parts):
        pts = e.center + (unit * e.axes) @ e.R.T
        pts = pts[pts[:, 2] <= 0]
        keep = np.ones(len(pts), bool)
        for j, other in enumerate(scene.parts):
            if j != i:
                q = pts - other.center
                keep &= np.einsum("ij,jk,ik->i", q, other.A, q) > 1.0 - 1e-6
        out.append(pts[keep])
    return np.concatenate(out)


def signed_distance(scene: Scene, P: np.ndarray) -> np.ndarray:
    """First-order distance to the union of tooth parts (exact to within ~1 um for points near the surface)."""
    best = np.full(len(P), np.inf)
    for e in scene.parts:
        q = P - e.center
        f = np.einsum("ij,jk,ik->i", q, e.A, q) - 1
        grad = 2 * np.linalg.norm(q @ e.A, axis=1)
        best = np.minimum(best, f / np.maximum(grad, 1e-9))
    return best
