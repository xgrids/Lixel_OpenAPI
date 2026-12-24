#!/usr/bin/env python3
"""
Example: subscribe to real-time pose reports (lio_pose)

- Report topic : lixel/application/report/lio_pose  (LioPoseReport)

During scanning, reports the real-time LIO pose (position + attitude quaternion)
and the accumulated distance.
"""

from _common import build_arg_parser, dump, non_negative_seconds, run_subscribe


def main() -> int:
    parser = build_arg_parser("subscribe to real-time pose")
    parser.add_argument("--seconds", type=non_negative_seconds, default=10.0, help="subscription duration")
    args = parser.parse_args()

    return run_subscribe(
        args,
        "lixel/application/report/lio_pose", "LioPoseReport",
        lambda topic, data: dump("LioPoseReport", data),
        banner=f"Subscribing to real-time pose for {args.seconds}s ... (device must be scanning)",
    )


if __name__ == "__main__":
    raise SystemExit(main())
