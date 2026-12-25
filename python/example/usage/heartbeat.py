#!/usr/bin/env python3
"""
Example: subscribe to device heartbeat (heartbeat)

- Report topic : lixel/application/report/heartbeat  (JSON text, not protobuf)

The heartbeat payload is a JSON string and can be used for device discovery. Example:
    {"DeviceSN":"A256A60000","Timestamp":1697703246.5,"ProtocolVersion":"3.0.0",
     "Features":["openapi_license"],"OpenapiLicenseState":"active",
     "OpenapiLicenseText":"Authorized"}
Features, OpenapiLicenseState and OpenapiLicenseText are sent by firmware that supports OpenAPI
authorization; OpenapiLicenseState is none, active or expired and is left out while the device
cannot read it. A heartbeat without Features comes from legacy 1.x firmware outside the V2.x support scope.
"""

from _common import build_arg_parser, dump, non_negative_seconds, run_subscribe


def main() -> int:
    parser = build_arg_parser("subscribe to device heartbeat")
    parser.add_argument("--seconds", type=non_negative_seconds, default=15.0, help="subscription duration")
    args = parser.parse_args()

    # Passing an empty string for message means a JSON/text payload; the callback receives a string
    return run_subscribe(
        args,
        "lixel/application/report/heartbeat", "",
        lambda topic, data: dump("heartbeat", data),
        banner=f"Subscribing to heartbeat for {args.seconds}s ... (Ctrl+C to exit)",
    )


if __name__ == "__main__":
    raise SystemExit(main())
