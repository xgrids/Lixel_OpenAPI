#!/usr/bin/env python3
"""
Example: subscribe to system error reports (system_error)

- Report topic : lixel/application/report/system_error  (SystemErrorReport)

The device proactively reports system error codes and descriptions.
"""

from _common import build_arg_parser, dump, non_negative_seconds, run_subscribe


def main() -> int:
    parser = build_arg_parser("subscribe to system errors")
    parser.add_argument("--seconds", type=non_negative_seconds, default=15.0, help="subscription duration")
    args = parser.parse_args()

    return run_subscribe(
        args,
        "lixel/application/report/system_error", "SystemErrorReport",
        lambda topic, data: dump("SystemErrorReport", data),
        banner=f"Subscribing to system errors for {args.seconds}s ...",
    )


if __name__ == "__main__":
    raise SystemExit(main())
