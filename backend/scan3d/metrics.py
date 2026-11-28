import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from .synth import KIND_TOOTH, Scene, signed_distance, trace

TOOTH_Z = -0.3


def fit_similarity(points: np.ndarray, scene: Scene, max_points: int = 6000, seed: int = 0):
    """Scale, rotation and shift that best put the points onto the true surface (robust point-to-surface fit).

    Point-to-point ICP lets points slide along the surface and under-reports scale; fitting against the analytic
    surface does not.
    """
    rng = np.random.default_rng(seed)
    P = points if len(points) <= max_points else points[rng.choice(len(points), max_points, replace=False)]
    c = P.mean(axis=0)

    def apply(x, Q):
        R = Rotation.from_rotvec(x[1:4]).as_matrix()
        return np.exp(x[0]) * (Q - c) @ R.T + c + x[4:7]

    sol = least_squares(
        lambda x: signed_distance(scene, apply(x, P)), np.zeros(7), loss="soft_l1", f_scale=0.1,
        x_scale=np.array([0.01, 0.01, 0.01, 0.01, 0.1, 0.1, 0.1]),
    )
    return float(np.exp(sol.x[0])), (lambda Q: apply(sol.x, Q))


def visible_gt(scene: Scene, cams, limit: int = 60000, seed: int = 0) -> np.ndarray:
    pts = []
    for cam in cams:
        tr = trace(scene, cam.K, cam.R, cam.t, cam.width, cam.height)
        pts.append(tr["points"][tr["kind"] == KIND_TOOTH])
    P = np.concatenate(pts)
    if len(P) > limit:
        P = P[np.random.default_rng(seed).choice(len(P), limit, replace=False)]
    return P


def _um(x) -> float:
    return round(float(x) * 1000, 1)


def evaluate(points: np.ndarray, scene: Scene, gt_visible: np.ndarray, gt_width_mm: float) -> dict:
    teeth = points[points[:, 2] < TOOTH_Z]
    if len(teeth) < 50:
        return {"tooth_points": int(len(teeth)), "error": "too few tooth points to score"}
    err = np.abs(signed_distance(scene, teeth))
    s, align = fit_similarity(teeth, scene)
    aligned_err = np.abs(signed_distance(scene, align(teeth)))
    covered, _ = cKDTree(teeth).query(gt_visible)
    return {
        "tooth_points": int(len(teeth)),
        "trueness_mean_um": _um(err.mean()),
        "trueness_median_um": _um(np.median(err)),
        "trueness_rms_um": _um(np.sqrt((err**2).mean())),
        "trueness_p90_um": _um(np.percentile(err, 90)),
        "trueness_p95_um": _um(np.percentile(err, 95)),
        "within_50um_pct": round(float((err < 0.05).mean() * 100), 1),
        "within_100um_pct": round(float((err < 0.1).mean() * 100), 1),
        "shape_after_alignment_median_um": _um(np.median(aligned_err)),
        "scale_error_pct": round((1 / s - 1) * 100, 3),
        "arch_width_error_um": _um((1 / s - 1) * gt_width_mm),
        "completeness_200um_pct": round(float((covered < 0.2).mean() * 100), 1),
    }
