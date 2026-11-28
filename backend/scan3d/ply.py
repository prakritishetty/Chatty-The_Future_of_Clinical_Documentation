import warnings

import numpy as np


def to_viewer(points: np.ndarray, center: np.ndarray | None = None) -> np.ndarray:
    """Jaw frame (y down the page, teeth at -z) to a y-up, teeth-up frame centred on the arch, in mm."""
    c = points.mean(axis=0) if center is None else center
    out = np.empty_like(points, dtype=np.float32)
    out[:, 0] = points[:, 0] - c[0]
    out[:, 1] = -(points[:, 1] - c[1])
    out[:, 2] = -points[:, 2]
    return out


def heightfield_mesh(points: np.ndarray, colors: np.ndarray, cell: float = 0.2, max_step_mm: float = 3.0):
    """Occlusal-view surface: one vertex per grid cell (highest point), two triangles per filled 2x2 block."""
    if len(points) < 3:
        return points.astype(np.float32), colors, np.zeros((0, 3), np.int32)
    mn = points[:, :2].min(axis=0)
    idx = np.floor((points[:, :2] - mn) / cell).astype(np.int64)
    w, h = idx.max(axis=0) + 1
    flat = idx[:, 1] * w + idx[:, 0]
    top = np.full(w * h, np.inf)
    np.minimum.at(top, flat, points[:, 2])
    col = np.zeros((w * h, 3))
    cnt = np.zeros(w * h)
    np.add.at(col, flat, colors.astype(np.float64))
    np.add.at(cnt, flat, 1)
    grid = top.reshape(h, w)
    for _ in range(2):
        holes = ~np.isfinite(grid)
        padded = np.pad(np.where(np.isfinite(grid), grid, np.nan), 1, constant_values=np.nan)
        neigh = np.stack([padded[1 + dy:h + 1 + dy, 1 + dx:w + 1 + dx] for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx])
        n_valid = np.isfinite(neigh).sum(axis=0)
        fill = holes & (n_valid >= 5)
        with np.errstate(invalid="ignore"), warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            grid[fill] = np.nanmean(neigh, axis=0)[fill]
    valid = np.isfinite(grid)
    vid = -np.ones((h, w), np.int64)
    vid[valid] = np.arange(valid.sum())
    ys, xs = np.nonzero(valid)
    verts = np.stack([mn[0] + (xs + 0.5) * cell, mn[1] + (ys + 0.5) * cell, grid[valid]], axis=1)
    cgrid = (col / np.maximum(cnt, 1)[:, None]).reshape(h, w, 3)
    vcol = cgrid[valid]
    missing = cnt.reshape(h, w)[valid] == 0
    if missing.any():
        vcol[missing] = np.median(vcol[~missing], axis=0) if (~missing).any() else 200
    a, b = vid[:-1, :-1], vid[:-1, 1:]
    c, d = vid[1:, :-1], vid[1:, 1:]
    za, zb, zc, zd = grid[:-1, :-1], grid[:-1, 1:], grid[1:, :-1], grid[1:, 1:]
    with np.errstate(invalid="ignore"):
        span = np.nanmax(np.stack([za, zb, zc, zd]), axis=0) - np.nanmin(np.stack([za, zb, zc, zd]), axis=0)
    ok = (a >= 0) & (b >= 0) & (c >= 0) & (d >= 0) & (span <= max_step_mm)
    faces = np.concatenate([
        np.stack([a[ok], c[ok], b[ok]], axis=1),
        np.stack([b[ok], c[ok], d[ok]], axis=1),
    ]).astype(np.int32)
    return verts.astype(np.float32), vcol.astype(np.uint8), faces


def write_ply(vertices: np.ndarray, colors: np.ndarray, faces: np.ndarray | None = None) -> bytes:
    n = len(vertices)
    nf = 0 if faces is None else len(faces)
    header = [
        "ply",
        "format binary_little_endian 1.0",
        "comment Chatty scan, millimetres",
        f"element vertex {n}",
        "property float x",
        "property float y",
        "property float z",
        "property uchar red",
        "property uchar green",
        "property uchar blue",
    ]
    if nf:
        header += [f"element face {nf}", "property list uchar int vertex_indices"]
    header.append("end_header")
    vdtype = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("r", "u1"), ("g", "u1"), ("b", "u1")])
    vert = np.empty(n, vdtype)
    vert["x"], vert["y"], vert["z"] = vertices[:, 0], vertices[:, 1], vertices[:, 2]
    vert["r"], vert["g"], vert["b"] = colors[:, 0], colors[:, 1], colors[:, 2]
    body = vert.tobytes()
    if nf:
        fdtype = np.dtype([("n", "u1"), ("i", "<i4", (3,))])
        face = np.empty(nf, fdtype)
        face["n"] = 3
        face["i"] = faces
        body += face.tobytes()
    return ("\n".join(header) + "\n").encode() + body


def model_ply(points: np.ndarray, colors: np.ndarray, center: np.ndarray | None = None, mesh: bool = True) -> bytes:
    teeth_and_base = points
    if mesh:
        verts, vcol, faces = heightfield_mesh(teeth_and_base, colors)
        return write_ply(to_viewer(verts.astype(np.float64), center), vcol, faces)
    return write_ply(to_viewer(teeth_and_base, center), colors)
