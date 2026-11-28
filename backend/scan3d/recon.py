"""Marker-anchored multi-view stereo.

Every frame gets an absolute pose from the ChArUco board (no drift, metric scale), then each reference frame is
swept through planes of constant height above the board; normalised cross-correlation picks the height per pixel,
a parabola refines it below the plane step, and points that other views do not confirm are dropped.
"""
import math
from collections.abc import Callable
from dataclasses import dataclass, field

import cv2
import numpy as np
from scipy.spatial import cKDTree

from .board import BoardSpec, detect
from .budget import error_budget
from .camera import Camera, intrinsics, plane_homography, pixel_rays, project

Progress = Callable[[float], None]


@dataclass
class Frame:
    gray: np.ndarray
    rgb: np.ndarray | None = None
    cam: Camera | None = None
    rms_px: float = 0.0
    corners: int = 0


@dataclass
class ReconOptions:
    z_min: float = -12.0
    z_max: float = 0.6
    z_step: float = 0.1
    window: int = 5
    max_refs: int = 12
    neighbors: int = 4
    ncc_min: float = 0.5
    texture_min: float = 0.8
    bandpass: tuple[float, float] | None = (0.8, 3.0)
    edge_jump_mm: float = 1.0
    support_tol_mm: float = 0.2
    min_support: int = 2
    voxel_mm: float = 0.1
    rim_squares: float = 1.0
    calibrate: bool = True


@dataclass
class ReconResult:
    points: np.ndarray
    colors: np.ndarray
    stats: dict
    frames: list[Frame] = field(default_factory=list, repr=False)


def _box(img: np.ndarray, k: int) -> np.ndarray:
    return cv2.blur(img, (k, k), borderType=cv2.BORDER_REFLECT)


def _win(img: np.ndarray, k: int) -> np.ndarray:
    """Centre-weighted window: a curved tooth is closer to flat near the centre, so this cuts the window bias."""
    return cv2.GaussianBlur(img, (k, k), k / 4, borderType=cv2.BORDER_REFLECT)


def calibrate(detections: list[tuple[np.ndarray, np.ndarray]], size: tuple[int, int]):
    obj = [d[0].astype(np.float32) for d in detections]
    img = [d[1].astype(np.float32) for d in detections]
    K0 = intrinsics(0.8 * max(size), size[0], size[1])
    flags = cv2.CALIB_USE_INTRINSIC_GUESS | cv2.CALIB_FIX_K3 | cv2.CALIB_ZERO_TANGENT_DIST
    rms, K, dist, _, _ = cv2.calibrateCamera(obj, img, size, K0, None, flags=flags)
    return K, dist.reshape(-1), float(rms)


def solve_pose(obj: np.ndarray, img: np.ndarray, K: np.ndarray, dist: np.ndarray):
    ok, rvec, tvec = cv2.solvePnP(obj, img, K, dist, flags=cv2.SOLVEPNP_IPPE)
    if not ok:
        return None
    rvec, tvec = cv2.solvePnPRefineLM(obj, img, K, dist, rvec, tvec)
    proj, _ = cv2.projectPoints(obj, rvec, tvec, K, dist)
    rms = float(np.sqrt(np.mean(np.sum((proj.reshape(-1, 2) - img) ** 2, axis=1))))
    R, _ = cv2.Rodrigues(rvec)
    return R, tvec.reshape(3), rms


def pose_frames(frames: list[Frame], spec: BoardSpec, K: np.ndarray | None, do_calibrate: bool) -> dict:
    h, w = frames[0].gray.shape
    detections = [detect(f.gray, spec) for f in frames]
    usable = [d for d in detections if d is not None and len(d[0]) >= 8]
    calib_rms = None
    dist = np.zeros(5)
    if K is None:
        if do_calibrate and len(usable) >= 6:
            K, dist, calib_rms = calibrate(usable, (w, h))
        else:
            K = intrinsics(0.75 * w, w, h)
    if np.abs(dist).max() > 1e-4:
        for f in frames:
            f.gray = cv2.undistort(f.gray, K, dist)
            if f.rgb is not None:
                f.rgb = cv2.undistort(f.rgb, K, dist)
        detections = [detect(f.gray, spec) for f in frames]
        dist = np.zeros(5)
    for f, d in zip(frames, detections):
        if d is None or len(d[0]) < 8:
            continue
        pose = solve_pose(d[0], d[1], K, dist)
        if pose and pose[2] < 1.5:
            f.cam = Camera(K, pose[0], pose[1], w, h)
            f.rms_px, f.corners = pose[2], len(d[0])
    return {"K": K, "calib_rms_px": calib_rms}


def _roi(frame: Frame, spec: BoardSpec, opts: ReconOptions) -> tuple[int, int, int, int] | None:
    cam = frame.cam
    inset = opts.rim_squares * spec.square_mm
    xs, ys = (inset, spec.width_mm - inset), (inset, spec.height_mm - inset)
    zs = (opts.z_min, opts.z_max)
    corners = np.array([[x, y, z] for x in xs for y in ys for z in zs])
    uv, depth = project(cam.K, cam.R, cam.t, corners)
    if (depth <= 0).any():
        return 0, 0, cam.width, cam.height
    pad = opts.window
    x0, y0 = np.floor(uv.min(axis=0)).astype(int) - pad
    x1, y1 = np.ceil(uv.max(axis=0)).astype(int) + pad
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(cam.width, x1), min(cam.height, y1)
    if x1 - x0 < 4 * pad or y1 - y0 < 4 * pad:
        return None
    return int(x0), int(y0), int(x1), int(y1)


def _prefilter(img: np.ndarray, bandpass: tuple[float, float] | None) -> np.ndarray:
    """Band-pass (difference of Gaussians): keeps surface texture, drops the smooth shading a moving flash creates."""
    f = img.astype(np.float32)
    if not bandpass:
        return f
    lo, hi = bandpass
    return cv2.GaussianBlur(f, (0, 0), lo) - cv2.GaussianBlur(f, (0, 0), hi)


def _drop_edges(z: np.ndarray, valid: np.ndarray, jump_mm: float, k: int) -> np.ndarray:
    """Windows that straddle a tooth edge and the board below return in-between heights; drop them."""
    kernel = np.ones((k, k), np.uint8)
    hi = cv2.dilate(np.where(valid, z, -1e9).astype(np.float32), kernel)
    lo = cv2.erode(np.where(valid, z, 1e9).astype(np.float32), kernel)
    return valid & ((hi - lo) <= jump_mm)


def plane_sweep(ref: Frame, nbrs: list[Frame], roi: tuple[int, int, int, int], opts: ReconOptions) -> np.ndarray:
    """Height map (jaw-frame z, NaN where unreliable) for the reference frame."""
    H, W = ref.gray.shape
    x0, y0, x1, y1 = roi
    w, h = x1 - x0, y1 - y0
    k = opts.window
    T = np.array([[1, 0, x0], [0, 1, y0], [0, 0, 1]], dtype=np.float64)
    I = _prefilter(ref.gray, opts.bandpass)[y0:y1, x0:x1]
    mu_r = _win(I, k)
    var_r = _win(I * I, k) - mu_r**2
    zs = np.arange(opts.z_min, opts.z_max + 1e-9, opts.z_step)
    nb_imgs = [_prefilter(n.gray, opts.bandpass) for n in nbrs]
    nb_masks = [np.ones_like(n.gray, dtype=np.float32) for n in nbrs]
    top = max(1, len(nbrs) - 1)

    best = np.full((h, w), -np.inf, np.float32)
    best_i = np.zeros((h, w), np.int32)
    s_minus = np.full((h, w), -1.0, np.float32)
    s_plus = np.full((h, w), -1.0, np.float32)
    prev = np.full((h, w), -1.0, np.float32)
    pending = np.zeros((h, w), bool)
    board_score = np.full((h, w), -1.0, np.float32)
    board_zi = int(np.argmin(np.abs(zs)))
    scores = np.empty((len(nbrs), h, w), np.float32)
    for zi, z in enumerate(zs):
        g_inv = np.linalg.inv(plane_homography(ref.cam.K, ref.cam.R, ref.cam.t, z)) @ T
        for ni, nb in enumerate(nbrs):
            Hm = plane_homography(nb.cam.K, nb.cam.R, nb.cam.t, z) @ g_inv
            warped = cv2.warpPerspective(
                nb_imgs[ni], Hm, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                borderMode=cv2.BORDER_CONSTANT, borderValue=0.0,
            )
            inside = cv2.warpPerspective(
                nb_masks[ni], Hm, (w, h), flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP,
                borderMode=cv2.BORDER_CONSTANT, borderValue=0.0,
            )
            outside = _box(inside, k) < 0.999
            mu_n = _win(warped, k)
            var_n = _win(warped * warped, k) - mu_n**2
            cov = _win(I * warped, k) - mu_r * mu_n
            ncc = cov / np.sqrt(np.maximum(var_r * var_n, 1e-6))
            ncc[outside] = -1.0
            scores[ni] = ncc
        if len(nbrs) > 1:
            cur = np.sort(scores, axis=0)[-top:].mean(axis=0)
        else:
            cur = scores[0].copy()
        if zi == board_zi:
            board_score = cur.copy()
        s_plus[pending] = cur[pending]
        better = cur > best
        best[better] = cur[better]
        best_i[better] = zi
        s_minus[better] = prev[better]
        pending = better
        prev = cur

    denom = s_minus - 2 * best + s_plus
    with np.errstate(divide="ignore", invalid="ignore"):
        delta = np.where(denom < -1e-6, 0.5 * (s_minus - s_plus) / denom, 0.0)
    z_map = zs[best_i] + np.clip(delta, -0.5, 0.5) * opts.z_step
    # The marker is a known plane and periodic: if z=0 explains the pixel almost as well as the best height,
    # it is board, not tooth. This removes false matches between repeating squares.
    on_board = (board_score > 0.6) & (board_score >= best - 0.05)
    z_map = np.where(on_board, 0.0, z_map)
    valid = (
        (best >= opts.ncc_min)
        & (var_r >= opts.texture_min**2)
        & (((best_i > 0) & (best_i < len(zs) - 1)) | on_board)
    )
    if opts.edge_jump_mm:
        valid = _drop_edges(z_map, valid, opts.edge_jump_mm, 5)
    out = np.full((H, W), np.nan, np.float32)
    out[y0:y1, x0:x1] = np.where(valid, z_map, np.nan)
    return out


def pick_neighbors(i: int, frames: list[Frame], k: int) -> list[Frame]:
    ci, ai = frames[i].cam.center, frames[i].cam.axis
    cands = []
    for j, f in enumerate(frames):
        if j == i:
            continue
        angle = math.degrees(math.acos(float(np.clip(ai @ f.cam.axis, -1, 1))))
        baseline = float(np.linalg.norm(ci - f.cam.center))
        if 3 <= angle <= 35 and baseline >= 4:
            cands.append((abs(angle - 12), j))
    return [frames[j] for _, j in sorted(cands)[:k]]


def _points_from_map(frame: Frame, z_map: np.ndarray):
    vv, uu = np.nonzero(np.isfinite(z_map))
    if len(vv) == 0:
        return np.zeros((0, 3)), np.zeros((0, 3), np.uint8), (vv, uu)
    cam = frame.cam
    d = pixel_rays(cam.K, cam.R, cam.width, cam.height)[vv, uu]
    C = cam.center
    z = z_map[vv, uu].astype(np.float64)
    s = (z - C[2]) / d[:, 2]
    P = C + s[:, None] * d
    rgb = frame.rgb if frame.rgb is not None else np.repeat(frame.gray[..., None], 3, axis=2)
    return P, rgb[vv, uu], (vv, uu)


def _support(P: np.ndarray, others: list[tuple[Frame, np.ndarray]], tol: float) -> np.ndarray:
    count = np.zeros(len(P), np.int32)
    for frame, z_map in others:
        cam = frame.cam
        uv, depth = project(cam.K, cam.R, cam.t, P)
        u = np.round(uv[:, 0]).astype(np.int64)
        v = np.round(uv[:, 1]).astype(np.int64)
        inside = (depth > 0) & (u >= 0) & (u < cam.width) & (v >= 0) & (v < cam.height)
        zj = np.full(len(P), np.nan)
        zj[inside] = z_map[v[inside], u[inside]]
        count += (np.abs(zj - P[:, 2]) < tol).astype(np.int32)
    return count


def voxel_merge(P: np.ndarray, colors: np.ndarray, voxel: float) -> tuple[np.ndarray, np.ndarray]:
    if len(P) == 0:
        return P, colors
    keys = np.floor(P / voxel).astype(np.int64)
    _, inverse, counts = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
    inverse = inverse.reshape(-1)
    sums = np.zeros((len(counts), 3))
    np.add.at(sums, inverse, P)
    csum = np.zeros((len(counts), 3))
    np.add.at(csum, inverse, colors.astype(np.float64))
    return sums / counts[:, None], (csum / counts[:, None]).astype(np.uint8)


def remove_outliers(P: np.ndarray, colors: np.ndarray, k: int = 8, sigma: float = 2.5):
    if len(P) < k + 2:
        return P, colors
    dist, _ = cKDTree(P).query(P, k=k + 1)
    mean_d = dist[:, 1:].mean(axis=1)
    keep = mean_d < mean_d.mean() + sigma * mean_d.std()
    return P[keep], colors[keep]


def dense(frames: list[Frame], spec: BoardSpec, opts: ReconOptions, progress: Progress | None = None):
    posed = [f for f in frames if f.cam is not None]
    if len(posed) < 3:
        raise ValueError("The marker was found in fewer than 3 frames. Keep the whole marker in view and move slowly.")
    ref_ids = sorted(set(np.linspace(0, len(posed) - 1, min(opts.max_refs, len(posed))).round().astype(int)))
    maps: dict[int, np.ndarray] = {}
    baselines = []
    for n, i in enumerate(ref_ids):
        nbrs = pick_neighbors(i, posed, opts.neighbors)
        roi = _roi(posed[i], spec, opts)
        if len(nbrs) >= 2 and roi:
            maps[i] = plane_sweep(posed[i], nbrs, roi, opts)
            baselines += [float(np.linalg.norm(posed[i].cam.center - nb.cam.center)) for nb in nbrs]
        if progress:
            progress((n + 1) / len(ref_ids))
    all_p, all_c = [], []
    for i, z_map in maps.items():
        P, colors, _ = _points_from_map(posed[i], z_map)
        if len(P) == 0:
            continue
        others = [(posed[j], m) for j, m in maps.items() if j != i]
        keep = _support(P, others, opts.support_tol_mm) >= opts.min_support
        all_p.append(P[keep])
        all_c.append(colors[keep])
    if not all_p:
        raise ValueError("No surface could be matched. The teeth need texture and the marker must stay sharp.")
    P, C = voxel_merge(np.concatenate(all_p), np.concatenate(all_c), opts.voxel_mm)
    P, C = remove_outliers(P, C)
    return P, C, posed, ref_ids, baselines


def _stats(frames: list[Frame], posed: list[Frame], ref_ids, baselines, P, spec: BoardSpec, calib: dict) -> dict:
    K = calib["K"]
    board_center = np.array([spec.width_mm / 2, spec.height_mm / 2, 0.0])
    depths = [float(np.linalg.norm(f.cam.center - board_center)) for f in posed]
    z_mm = float(np.median(depths))
    base = float(np.median(baselines)) if baselines else 10.0
    rms = float(np.median([f.rms_px for f in posed]))
    corners = int(np.median([f.corners for f in posed]))
    budget = error_budget(
        f_px=float(K[0, 0]), z_mm=z_mm, baseline_mm=base, n_views=4, pose_rms_px=max(rms, 0.05),
        corners=corners, board_mm=max(spec.width_mm, spec.height_mm),
    )
    return {
        "frames_total": len(frames),
        "frames_posed": len(posed),
        "reference_frames": len(ref_ids),
        "points": int(len(P)),
        "tooth_points": int((P[:, 2] < -0.3).sum()) if len(P) else 0,
        "f_px": round(float(K[0, 0]), 1),
        "calibration_rms_px": None if calib["calib_rms_px"] is None else round(calib["calib_rms_px"], 3),
        "marker_rms_px": round(rms, 3),
        "median_distance_mm": round(z_mm, 1),
        "median_baseline_mm": round(base, 1),
        "predicted": budget,
    }


def reconstruct_frames(
    grays: list[np.ndarray],
    rgbs: list[np.ndarray] | None,
    spec: BoardSpec,
    K: np.ndarray | None = None,
    opts: ReconOptions | None = None,
    progress: Progress | None = None,
) -> ReconResult:
    opts = opts or ReconOptions()
    frames = [Frame(g.copy(), None if rgbs is None else rgbs[i].copy()) for i, g in enumerate(grays)]
    calib = pose_frames(frames, spec, K, opts.calibrate)
    P, C, posed, ref_ids, baselines = dense(frames, spec, opts, progress)
    return ReconResult(P, C, _stats(frames, posed, ref_ids, baselines, P, spec, calib), frames)


def read_video_frames(path: str, max_frames: int = 36, max_width: int = 1280) -> list[Frame]:
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise ValueError("Could not read the video file")
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    step = max(1, total // (max_frames * 2)) if total > 0 else 3
    picked, idx = [], 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % step == 0:
            h, w = frame.shape[:2]
            scale = min(1.0, max_width / w)
            if scale < 1:
                frame = cv2.resize(frame, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            picked.append((sharpness, idx, gray, cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
        idx += 1
    cap.release()
    if not picked:
        raise ValueError("The video has no readable frames")
    picked.sort(key=lambda p: -p[0])
    keep = sorted(picked[:max_frames], key=lambda p: p[1])
    return [Frame(g, c) for _, _, g, c in keep]


def reconstruct_video(path: str, spec: BoardSpec, opts: ReconOptions | None = None, progress: Progress | None = None) -> ReconResult:
    opts = opts or ReconOptions()
    frames = read_video_frames(path)
    if progress:
        progress(0.1)
    calib = pose_frames(frames, spec, None, opts.calibrate)
    P, C, posed, ref_ids, baselines = dense(
        frames, spec, opts, (lambda p: progress(0.1 + 0.85 * p)) if progress else None
    )
    return ReconResult(P, C, _stats(frames, posed, ref_ids, baselines, P, spec, calib), frames)
