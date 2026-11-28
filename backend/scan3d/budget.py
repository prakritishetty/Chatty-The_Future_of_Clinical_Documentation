import math


def stereo_depth_sigma_mm(z_mm: float, f_px: float, baseline_mm: float, sigma_px: float) -> float:
    """Classic two-view triangulation noise: sigma_Z = Z^2 * sigma_d / (f * B)."""
    return z_mm**2 * sigma_px / (f_px * max(baseline_mm, 1e-6))


def error_budget(
    f_px: float,
    z_mm: float,
    baseline_mm: float,
    n_views: int,
    sigma_px: float = 0.2,
    pose_rms_px: float = 0.3,
    corners: int = 40,
    board_mm: float = 84.0,
    print_tol_mm: float = 0.1,
    span_mm: float = 45.0,
) -> dict:
    """First-order error budget (1 sigma, micrometres). Terms are independent, so they add in quadrature."""
    gsd = z_mm / f_px
    pair = stereo_depth_sigma_mm(z_mm, f_px, baseline_mm, sigma_px)
    fused = pair / math.sqrt(max(1, n_views - 1))
    pose = gsd * pose_rms_px / math.sqrt(max(corners, 1)) * (1 + span_mm / board_mm)
    scale = print_tol_mm / board_mm * span_mm
    total = math.sqrt(fused**2 + pose**2 + scale**2)
    um = lambda v: round(float(v) * 1000, 1)  # noqa: E731
    return {
        "gsd_um_per_px": um(gsd),
        "stereo_pair_um": um(pair),
        "fused_depth_um": um(fused),
        "pose_um": um(pose),
        "scale_um_over_span": um(scale),
        "total_um": um(total),
        "inputs": {
            "f_px": round(f_px, 1),
            "z_mm": round(z_mm, 1),
            "baseline_mm": round(baseline_mm, 1),
            "n_views": n_views,
            "sigma_px": sigma_px,
            "print_tol_mm": print_tol_mm,
            "span_mm": span_mm,
        },
    }


def required_f_px(target_um: float, z_mm: float, baseline_mm: float, n_views: int, sigma_px: float = 0.2) -> float:
    """Focal length (pixels) needed for the fused depth noise alone to reach target_um."""
    return (z_mm**2 * sigma_px) / (baseline_mm * (target_um / 1000) * math.sqrt(max(1, n_views - 1)))


def as_table(budget: dict) -> list[tuple[str, float]]:
    return [
        ("Pixel footprint (um/px)", budget["gsd_um_per_px"]),
        ("Depth noise, one view pair (um)", budget["stereo_pair_um"]),
        ("Depth noise after fusing views (um)", budget["fused_depth_um"]),
        ("Camera pose from marker (um)", budget["pose_um"]),
        ("Marker print tolerance over the arch (um)", budget["scale_um_over_span"]),
        ("Total, root-sum-square (um)", budget["total_um"]),
    ]
