import numpy as np
import pytest

from scan3d import benchmark
from scan3d.board import detect
from scan3d.budget import error_budget, stereo_depth_sigma_mm
from scan3d.camera import Camera, intrinsics, look_at, plane_homography, project
from scan3d.recon import solve_pose
from scan3d.synth import chair_light, lower_arch, render


def test_plane_homography_equals_projection():
    K = intrinsics(800, 640, 480)
    R, t = look_at([40.0, 30.0, -90.0], [42.0, 35.0, 0.0])
    rng = np.random.default_rng(0)
    X = np.column_stack([rng.uniform(20, 60, 50), rng.uniform(20, 50, 50), np.full(50, -3.0)])
    uv, _ = project(K, R, t, X)
    h = (plane_homography(K, R, t, -3.0) @ np.column_stack([X[:, :2], np.ones(50)]).T).T
    assert np.abs(h[:, :2] / h[:, 2:] - uv).max() < 1e-9


def test_marker_gives_an_accurate_camera_pose():
    scene = lower_arch()
    K = intrinsics(560, 640, 480)
    R, t = look_at(scene.center + [25.0, 10.0, -90.0], scene.center)
    gray, _ = render(scene, Camera(K, R, t, 640, 480), light_pos=chair_light(scene))
    obj, img = detect(gray, scene.spec)
    R2, t2, rms = solve_pose(obj, img, K, np.zeros(5))
    assert rms < 0.5
    assert np.linalg.norm(-R2.T @ t2 - (-R.T @ t)) < 0.3


def test_error_budget_follows_triangulation_law():
    assert stereo_depth_sigma_mm(200, 1000, 20, 0.2) == pytest.approx(4 * stereo_depth_sigma_mm(100, 1000, 20, 0.2))
    low = error_budget(f_px=1000, z_mm=100, baseline_mm=20, n_views=4)
    high = error_budget(f_px=2000, z_mm=100, baseline_mm=20, n_views=4)
    assert high["fused_depth_um"] == pytest.approx(low["fused_depth_um"] / 2, rel=0.02)


@pytest.mark.slow
def test_blind_reconstruction_of_synthetic_arch():
    m = benchmark.run(preset="ci", seed=3)["metrics"]
    assert m["trueness_median_um"] < 150
    assert abs(m["scale_error_pct"]) < 0.3
    assert m["completeness_200um_pct"] > 15


@pytest.mark.slow
def test_misprinted_marker_shows_up_as_proportional_scale_error():
    m = benchmark.run(preset="ci", seed=4, board_error_pct=1.0)["metrics"]
    assert 0.7 < m["scale_error_pct"] < 1.3
