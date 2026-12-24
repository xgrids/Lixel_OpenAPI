#!/usr/bin/env python3
"""
Example: query the file URLs of the current project (modeling_status)

- Request topic : lixel/application/request/modeling_status  (ModelingStatusRequest)
- Response topic : lixel/application/response/modeling_status (ModelingStatusResponse)

Query the output URLs (pose, control points, measure points) of the current/most
recent project.
"""
from _common import build_arg_parser, run_request


def main() -> int:
    args = build_arg_parser("query the file URLs of the current project").parse_args()
    return run_request(
        args,
        req_topic="lixel/application/request/modeling_status",
        req_message="ModelingStatusRequest",
        payload={},
        rsp_topic="lixel/application/response/modeling_status",
        rsp_message="ModelingStatusResponse",
    )


if __name__ == "__main__":
    raise SystemExit(main())
