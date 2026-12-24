#!/usr/bin/env python3
"""
Example: subscribe to device status reports (device_status)

- Report topic : lixel/application/report/device_status  (DeviceStatusReport)

The device reports mapping status, system resources, RTK status, etc. at 1Hz.
"""

from _common import build_arg_parser, dump, non_negative_seconds, run_subscribe


def main() -> int:
    parser = build_arg_parser("subscribe to device status")
    parser.add_argument("--seconds", type=non_negative_seconds, default=10.0, help="subscription duration")
    args = parser.parse_args()

    return run_subscribe(
        args,
        "lixel/application/report/device_status", "DeviceStatusReport",
        lambda topic, data: dump("DeviceStatusReport", data),
        banner=f"Subscribing to device status for {args.seconds}s ...",
    )


if __name__ == "__main__":
    raise SystemExit(main())
