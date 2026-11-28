import numpy as np

import shade

# Sharma, Wu & Dalal (2005) published test pairs.
SHARMA = [
    ((50.0, 2.6772, -79.7751), (50.0, 0.0, -82.7485), 2.0425),
    ((50.0, 3.1571, -77.2803), (50.0, 0.0, -82.7485), 2.8615),
    ((50.0, 2.8361, -74.0200), (50.0, 0.0, -82.7485), 3.4412),
    ((50.0, -1.3802, -84.2814), (50.0, 0.0, -82.7485), 1.0000),
]


def lab_to_linear(L, a, b):
    fy = (L + 16) / 116
    fx, fz = fy + a / 500, fy - b / 200
    inv = lambda f: f**3 if f > 6 / 29 else 3 * (6 / 29) ** 2 * (f - 4 / 29)  # noqa: E731
    xyz = np.array([inv(fx), inv(fy), inv(fz)]) * shade._WHITE_D65
    return np.linalg.solve(shade._RGB_TO_XYZ, xyz)


def to_srgb8(lin):
    lin = np.clip(lin, 0, 1)
    s = np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * lin ** (1 / 2.4) - 0.055)
    return np.round(s * 255)


def test_ciede2000_matches_published_pairs():
    for lab1, lab2, expected in SHARMA:
        assert abs(shade.ciede2000(lab1, lab2) - expected) < 1e-3
        assert abs(shade.ciede2000(lab2, lab1) - expected) < 1e-3


def test_gray_card_removes_color_cast_and_exposure():
    tooth = (72.0, 1.5, 16.0)
    cast = np.array([1.15, 1.0, 0.8]) * 0.9
    img = np.zeros((100, 200, 3))
    img[:, :100] = to_srgb8(lab_to_linear(50.0, 0.0, 0.0) * cast)
    img[:, 100:] = to_srgb8(lab_to_linear(*tooth) * cast)
    out = shade.measure(img, (0.6, 0.2, 0.9, 0.8), (0.1, 0.2, 0.4, 0.8))
    got = (out["lab"]["L"], out["lab"]["a"], out["lab"]["b"])
    assert shade.ciede2000(got, tooth) < 0.8


def test_rank_shades_orders_by_difference():
    refs = [{"shade": "A1", "L": 78, "a": 0.5, "b": 12}, {"shade": "A2", "L": 74, "a": 1.4, "b": 16}, {"shade": "A3", "L": 70, "a": 2.5, "b": 20}]
    ranked = shade.rank_shades({"L": 73.5, "a": 1.5, "b": 16.5}, refs)
    assert [m["shade"] for m in ranked] == ["A2", "A3", "A1"]
    assert ranked[0]["verdict"] in ("indistinguishable", "acceptable")
