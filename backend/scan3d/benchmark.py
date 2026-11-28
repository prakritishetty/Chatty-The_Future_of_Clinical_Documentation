"""Synthetic accuracy benchmark: render a known arch, reconstruct it blind, score against the truth."""
import time
from collections.abc import Callable

import numpy as np

from .board import BoardSpec
from .metrics import evaluate, visible_gt
from .recon import ReconOptions, reconstruct_frames
from .synth import capture_path, chair_light, lower_arch, render

PRESETS = {
    "ci": {"width": 640, "height": 480, "f_px": 560.0, "frames": 10, "refs": 6, "supersample": 2},
    "quick": {"width": 640, "height": 480, "f_px": 560.0, "frames": 12, "refs": 8, "supersample": 2},
    "standard": {"width": 1280, "height": 960, "f_px": 1100.0, "frames": 18, "refs": 10, "supersample": 2},
}


def run(
    preset: str = "quick",
    texture_amp: float = 0.10,
    specular: float = 0.0,
    noise_sigma: float = 1.0,
    board_error_pct: float = 0.0,
    calibrate: bool = True,
    flash: bool = False,
    seed: int = 0,
    progress: Callable[[float], None] | None = None,
) -> dict:
    cfg = PRESETS[preset]
    started = time.perf_counter()
    spec = BoardSpec()
    scene = lower_arch(spec, texture_amp=texture_amp)
    rng = np.random.default_rng(seed)
    cams = capture_path(scene, cfg["frames"], cfg["f_px"], cfg["width"], cfg["height"], rng=rng)
    light = None if flash else chair_light(scene)
    grays, rgbs = [], []
    for i, cam in enumerate(cams):
        g, c = render(
            scene, cam, supersample=cfg["supersample"], noise_sigma=noise_sigma, specular=specular, rng=rng,
            light_pos=light,
        )
        grays.append(g)
        rgbs.append(c)
        if progress:
            progress(0.25 * (i + 1) / len(cams))
    believed = spec.scaled(1 + board_error_pct / 100)
    opts = ReconOptions(max_refs=cfg["refs"], calibrate=calibrate)
    result = reconstruct_frames(
        grays, rgbs, believed, K=None if calibrate else cams[0].K, opts=opts,
        progress=(lambda p: progress(0.25 + 0.65 * p)) if progress else None,
    )
    tips = list(scene.landmarks.values())
    width = float(np.linalg.norm(tips[0] - tips[1])) if len(tips) >= 2 else 45.0
    gt_vis = visible_gt(scene, cams[:: max(1, len(cams) // 6)])
    metrics = evaluate(result.points, scene, gt_vis, width)
    posed = [(f, c) for f, c in zip(result.frames, cams) if f.cam is not None]
    pose_err = [float(np.linalg.norm(f.cam.center - c.center)) for f, c in posed]
    metrics["camera_position_error_median_um"] = round(float(np.median(pose_err)) * 1000, 1) if pose_err else None
    metrics["gt_arch_width_mm"] = round(width, 2)
    if progress:
        progress(1.0)
    return {
        "preset": preset,
        "conditions": {
            "resolution": f"{cfg['width']}x{cfg['height']}",
            "f_px": cfg["f_px"],
            "frames": cfg["frames"],
            "texture_amp": texture_amp,
            "specular": specular,
            "noise_sigma": noise_sigma,
            "board_error_pct": board_error_pct,
            "self_calibration": calibrate,
            "light": "phone flash" if flash else "fixed chair light",
        },
        "metrics": metrics,
        "stats": result.stats,
        "seconds": round(time.perf_counter() - started, 1),
        "points": result.points,
        "colors": result.colors,
        "center": scene.center,
    }


MATRIX = [
    ("baseline (chair light)", {}),
    ("phone flash (light moves with camera)", {"flash": True}),
    ("low texture (clean enamel)", {"texture_amp": 0.04}),
    ("glare (no polariser)", {"specular": 0.5}),
    ("noisy sensor", {"noise_sigma": 4.0}),
    ("marker printed 1% too big", {"board_error_pct": 1.0}),
    ("known lens (no self-calibration)", {"calibrate": False}),
]


def robustness_matrix(preset: str = "quick", seeds=(0, 1)) -> list[dict]:
    rows = []
    for name, overrides in MATRIX:
        runs = [run(preset=preset, seed=s, **overrides) for s in seeds]
        keys = ("trueness_median_um", "trueness_p95_um", "scale_error_pct", "completeness_200um_pct")
        row = {"condition": name, "runs": len(runs)}
        for k in keys:
            vals = [r["metrics"].get(k) for r in runs if r["metrics"].get(k) is not None]
            row[k] = round(float(np.mean(vals)), 2) if vals else None
            row[k + "_spread"] = round(float(np.ptp(vals)), 2) if len(vals) > 1 else 0.0
        rows.append(row)
    return rows
