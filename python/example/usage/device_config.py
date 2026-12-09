#!/usr/bin/env python3
"""
Example: device parameter configuration (device_config)

- Request topic : lixel/application/request/device_config  (DeviceConfigRequest)
- Response topic : lixel/application/response/device_config (DeviceConfigResponse)
- Report topic : lixel/application/report/device_config   (DeviceConfigRequest)

Demonstrates configuring the device time and time zone. Optional fields that are
not set are not sent.

Power-on auto start (Lixel K2, L2Pro and L3): --auto-startup 1 turns it on, 0 restores
the default and get queries it. With --auto-startup only that request is sent, not the time.
"""
import time

from _common import build_arg_parser, dump, make_client


def main() -> int:
    parser = build_arg_parser("device parameter configuration")
    parser.add_argument("--tz", default="Asia/Shanghai", help="time zone")
    parser.add_argument("--auto-startup", choices=["get", "0", "1"], default=None,
                        help="power-on auto start: 1 on, 0 default, get query "
                             "(sent without the time)")
    args = parser.parse_args()

    if args.auto_startup is None:
        payload = {
            "time_config": {
                "time_secs": int(time.time()),
                "time_zone": args.tz,
            },
            # To switch the main storage, add:
            # "main_storage_config": {"storage_type": 0},  # 0 built-in 1 TF 2 USB
        }
    elif args.auto_startup == "get":
        payload = {"command_type": "CT_GET_SYSTEM_CONFIG"}
    else:
        payload = {"system_config": {"auto_startup": int(args.auto_startup)}}

    with make_client(args) as client:
        rsp = client.request(
            req_topic="lixel/application/request/device_config",
            req_message="DeviceConfigRequest",
            payload=payload,
            rsp_topic="lixel/application/response/device_config",
            rsp_message="DeviceConfigResponse",
        )
        dump("DeviceConfigResponse", rsp)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
