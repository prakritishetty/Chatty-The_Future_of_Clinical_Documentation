import io
from dataclasses import asdict, dataclass
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image


@dataclass(frozen=True)
class BoardSpec:
    """ChArUco board that defines the jaw frame: x right, y down the printed page, z into the page (teeth at z < 0)."""

    squares_x: int = 12
    squares_y: int = 11
    square_mm: float = 7.0
    marker_ratio: float = 0.75
    dictionary: str = "DICT_5X5_250"

    @property
    def marker_mm(self) -> float:
        return self.square_mm * self.marker_ratio

    @property
    def width_mm(self) -> float:
        return self.squares_x * self.square_mm

    @property
    def height_mm(self) -> float:
        return self.squares_y * self.square_mm

    def as_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict | None) -> "BoardSpec":
        data = data or {}
        fields = {k: data[k] for k in ("squares_x", "squares_y", "square_mm", "marker_ratio", "dictionary") if k in data}
        return cls(**fields)

    def scaled(self, factor: float) -> "BoardSpec":
        return BoardSpec(self.squares_x, self.squares_y, self.square_mm * factor, self.marker_ratio, self.dictionary)


@lru_cache(maxsize=8)
def _board(spec: BoardSpec):
    dictionary = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, spec.dictionary))
    board = cv2.aruco.CharucoBoard((spec.squares_x, spec.squares_y), spec.square_mm, spec.marker_mm, dictionary)
    return board, cv2.aruco.CharucoDetector(board)


def texture(spec: BoardSpec, px_per_mm: float) -> np.ndarray:
    board, _ = _board(spec)
    size = (int(round(spec.width_mm * px_per_mm)), int(round(spec.height_mm * px_per_mm)))
    return board.generateImage(size, marginSize=0, borderBits=1)


def detect(gray: np.ndarray, spec: BoardSpec, min_corners: int = 6):
    """Returns (object points Nx3 in mm, image points Nx2) or None."""
    board, detector = _board(spec)
    corners, ids, _, _ = detector.detectBoard(gray)
    if ids is None or len(ids) < min_corners:
        return None
    obj, img = board.matchImagePoints(corners, ids)
    return obj.reshape(-1, 3).astype(np.float64), img.reshape(-1, 2).astype(np.float64)


def printable_png(spec: BoardSpec, dpi: int = 600) -> bytes:
    ppm = dpi / 25.4
    board_img = texture(spec, ppm)
    bh, bw = board_img.shape
    margin = int(round(8 * ppm))
    footer = int(round(22 * ppm))
    canvas = np.full((bh + 2 * margin + footer, bw + 2 * margin), 255, np.uint8)
    canvas[margin:margin + bh, margin:margin + bw] = board_img
    bar_len, bar_h = int(round(20 * ppm)), int(round(1.2 * ppm))
    y = margin + bh + int(round(5 * ppm))
    canvas[y:y + bar_h, margin:margin + bar_len] = 0
    scale = ppm / 12
    lines = [
        f"Chatty scan marker {spec.squares_x}x{spec.squares_y}, squares {spec.square_mm:g} mm. Print at 100% (no fit-to-page).",
        "Check: the black bar above must measure exactly 20.0 mm. If not, enter the real square size in the app.",
    ]
    for i, line in enumerate(lines):
        cv2.putText(canvas, line, (margin, y + bar_h + int((7 + 6 * i) * ppm)), cv2.FONT_HERSHEY_SIMPLEX,
                    scale, 0, max(1, int(scale * 2)), cv2.LINE_AA)
    out = io.BytesIO()
    Image.fromarray(canvas).save(out, "PNG", dpi=(dpi, dpi))
    return out.getvalue()
