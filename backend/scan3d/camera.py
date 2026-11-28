from dataclasses import dataclass

import numpy as np


@dataclass
class Camera:
    K: np.ndarray
    R: np.ndarray
    t: np.ndarray
    width: int
    height: int

    @property
    def center(self) -> np.ndarray:
        return -self.R.T @ self.t

    @property
    def axis(self) -> np.ndarray:
        return self.R[2]


def intrinsics(f_px: float, width: int, height: int) -> np.ndarray:
    return np.array([[f_px, 0, (width - 1) / 2], [0, f_px, (height - 1) / 2], [0, 0, 1]], dtype=np.float64)


def look_at(center, target, down=(0.0, 1.0, 0.0)) -> tuple[np.ndarray, np.ndarray]:
    """OpenCV convention: x right, y down, z forward. Returns R, t with X_cam = R @ X_world + t."""
    center = np.asarray(center, dtype=np.float64)
    z = np.asarray(target, dtype=np.float64) - center
    z /= np.linalg.norm(z)
    x = np.cross(np.asarray(down, dtype=np.float64), z)
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    R = np.stack([x, y, z])
    return R, -R @ center


def project(K: np.ndarray, R: np.ndarray, t: np.ndarray, X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    Xc = X @ R.T + t
    z = Xc[:, 2]
    uv = Xc[:, :2] / z[:, None]
    return uv * [K[0, 0], K[1, 1]] + [K[0, 2], K[1, 2]], z


def plane_homography(K: np.ndarray, R: np.ndarray, t: np.ndarray, z: float) -> np.ndarray:
    """Maps (x, y, 1) on the jaw-frame plane Z = z to homogeneous image coordinates."""
    return K @ np.column_stack([R[:, 0], R[:, 1], R[:, 2] * z + t])


def pixel_rays(K: np.ndarray, R: np.ndarray, width: int, height: int, x0: int = 0, y0: int = 0) -> np.ndarray:
    """Unit ray directions in the world frame for a pixel block, shape (height, width, 3)."""
    u = np.arange(x0, x0 + width, dtype=np.float64)
    v = np.arange(y0, y0 + height, dtype=np.float64)
    uu, vv = np.meshgrid(u, v)
    d = np.stack([(uu - K[0, 2]) / K[0, 0], (vv - K[1, 2]) / K[1, 1], np.ones_like(uu)], axis=-1) @ R
    return d / np.linalg.norm(d, axis=-1, keepdims=True)
