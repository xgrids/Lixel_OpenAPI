#!/usr/bin/env python3
"""
Example: get Ntrip profile (get_ntrip_profile)

- Request topic : lixel/application/request/get_ntrip_profile  (GetNtripProfileRequest)
- Response topic : lixel/application/response/get_ntrip_profile (GetNtripProfileResponse)
"""
from _common import build_arg_parser, run_request


def main() -> int:
    args = build_arg_parser("get Ntrip profile").parse_args()
    return run_request(
        args,
        req_topic="lixel/application/request/get_ntrip_profile",
        req_message="GetNtripProfileRequest",
        payload={},
        rsp_topic="lixel/application/response/get_ntrip_profile",
        rsp_message="GetNtripProfileResponse",
    )


if __name__ == "__main__":
    raise SystemExit(main())
