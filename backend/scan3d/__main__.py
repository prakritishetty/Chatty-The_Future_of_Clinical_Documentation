import argparse
import json
from pathlib import Path

from .benchmark import robustness_matrix, run
from .board import BoardSpec, printable_png
from .ply import model_ply
from .recon import reconstruct_video


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m scan3d", description="Phone-video dental scanning")
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("benchmark", help="synthetic accuracy benchmark")
    b.add_argument("--preset", default="quick", choices=["quick", "standard"])
    b.add_argument("--out", help="write the reconstructed model (.ply)")
    m = sub.add_parser("matrix", help="robustness matrix across capture conditions")
    m.add_argument("--preset", default="quick", choices=["quick", "standard"])
    v = sub.add_parser("video", help="reconstruct a real phone video")
    v.add_argument("path")
    v.add_argument("--square-mm", type=float, default=7.0)
    v.add_argument("--out", default="scan.ply")
    k = sub.add_parser("marker", help="printable marker board")
    k.add_argument("--square-mm", type=float, default=7.0)
    k.add_argument("--out", default="marker.png")
    args = parser.parse_args()

    if args.cmd == "benchmark":
        res = run(preset=args.preset, progress=None)
        print(json.dumps({k: res[k] for k in ("conditions", "metrics", "stats", "seconds")}, indent=2))
        if args.out:
            Path(args.out).write_bytes(model_ply(res["points"], res["colors"], res["center"]))
    elif args.cmd == "matrix":
        for row in robustness_matrix(args.preset):
            print(json.dumps(row))
    elif args.cmd == "video":
        res = reconstruct_video(args.path, BoardSpec(square_mm=args.square_mm))
        Path(args.out).write_bytes(model_ply(res.points, res.colors))
        print(json.dumps(res.stats, indent=2))
    elif args.cmd == "marker":
        Path(args.out).write_bytes(printable_png(BoardSpec(square_mm=args.square_mm)))
        print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
