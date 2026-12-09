# Lixel OpenAPI

Everything needed for secondary development against a Lixel device's OpenAPI, which runs over
MQTT with protobuf messages. Use it from **Python** or from **C++**.

> English README. 中文版见 [README.zh-CN.md](README.zh-CN.md)。

```
Lixel_OpenAPI/
├── python/     Python: example scripts and a reusable client library
├── xpanel/     OpenAPI-XPanel GUI (Linux only)
├── cpp/        C++:    client library and 18 examples
├── proto/      Shared: the protobuf definition both of them use
├── certs/      Shared: CA certificates of the devices, for TLS verification
└── docs/       Shared: developer guide and protocol reference
```

## Choose your language

| | **[Python](python/README.md)** | **[C++](cpp/README.md)** |
|---|---|---|
| What you get | 18 example scripts, a reusable client library | A client library and the same 18 examples as command line programs |
| Platforms | Linux | Linux |
| Status | Released: 2.0.1 | Released: 2.0.1 (what has been verified is listed in its README) |
| Start here | [python/README.md](python/README.md) | [cpp/README.md](cpp/README.md) |

Both talk to the device with the same MQTT topics and the same protobuf definition
([`proto/openapi/aiot_msgs.proto`](proto/openapi/aiot_msgs.proto)), so what the protocol
reference describes applies to both.

The graphical control panel **OpenAPI-XPanel** is in [`xpanel/`](xpanel/README.md). It runs on
Ubuntu 20.04 / 22.04 / 24.04 (x86_64) and uses the Python client library as a package dependency.
The system libraries it needs (`libxcb-cursor0` and other Qt runtime libraries) are listed in
[`xpanel/README.md`](xpanel/README.md).

## Documentation (shared)

- [`docs/lixel_openapi_developer_guide_en.md`](docs/lixel_openapi_developer_guide_en.md) — developer guide (English)
- [`docs/lixel_openapi_developer_guide_zh.md`](docs/lixel_openapi_developer_guide_zh.md) — developer guide (Chinese)
- [`docs/lixel_openapi_protocol_reference_en.md`](docs/lixel_openapi_protocol_reference_en.md) — protocol reference (English)
- [`docs/lixel_openapi_protocol_reference_zh.md`](docs/lixel_openapi_protocol_reference_zh.md) — protocol reference (Chinese)

## What changes in 2.0.1

The `device_config` request can set and query the power-on auto start of the Lixel K2, Lixel L2Pro
and Lixel L3: `system_config.auto_startup` sets it, `command_type` = `CT_GET_SYSTEM_CONFIG` reads it
(section 3.4 of the protocol reference: [English](docs/lixel_openapi_protocol_reference_en.md),
[中文](docs/lixel_openapi_protocol_reference_zh.md)). The Python and C++ `device_config` examples do
both with `--auto-startup 1|0|get`. The change only adds fields: a request that does not use them is
encoded as before, so programs written for 2.0.0 need no change. It passes the unit test with the
device wire bytes and the end-to-end tests against a fake device (see [cpp/README.md](cpp/README.md)).

## What changes in 2.0.0

A device that has been given an OpenAPI authorization accepts requests with no OpenAPI Key; leave
`openapi_key` empty (the default) and the clients send none. A device that is not authorized, or
whose authorization is used up, rejects a request without a valid key with `EC_ProtoError`. A
device that is still on the earlier key-based scheme works as in 1.x. A valid key works on every
kind of device, so the same program can talk to all of them: set the key only for a device that
needs it. Programs written for 1.x need no change. The wire format is unchanged
(`Header.openapi_key` keeps field number 6).

A device that supports it can be asked for its authorization state and its remaining recording minutes
with `openapi_license` (section 4.2 of the developer guide).

The authorization is granted by XGRIDS; this SDK cannot grant it. See section 2.2 of the developer
guide ([English](docs/lixel_openapi_developer_guide_en.md), [中文](docs/lixel_openapi_developer_guide_zh.md)).

From 2.0.0 the Python client and OpenAPI-XPanel support Linux only: the Windows build scripts are
removed, OpenAPI-XPanel moved to `xpanel/`, and its Qt binding is PySide6 only.

The C++ client can verify the device certificate against a CA without checking the host name
(`TransportOptions::verify_hostname`, in the examples `--no-verify-hostname`). The K2 and the L3
present a certificate that names no IP address; connect to them with
`--ca-file certs/lixel_mqtts_ca.crt --no-verify-hostname` (see
[TLS certificate checks](cpp/README.md#tls-certificate-checks)). The C++ examples refuse TLS
options that would be ignored, for example `--ca-file` without `--tls`, and exit with status 2.

On a real device, version 2.0.0 of the C++ client has been verified against one L3 without an
OpenAPI authorization: the TLS handshake, the read-only request examples with and without an
OpenAPI Key, and the `heartbeat`, `device_status`, `system_error` and `lio_pose` subscriptions (see
[cpp/README.md](cpp/README.md)). A device with an active authorization and the examples
that change the device have not been tested yet.

## Upgrading from 1.0.x

The Python files moved into `python/` so that the two languages sit side by side, and the
graphical control panel moved out of `python/` into `xpanel/`. The client code is the same; only
the scripts that locate `proto/` or the repository root changed. Install the client library with
`pip install -e python`. Where the old paths went:

| 1.0.x | now |
|-------|-----|
| `example/main.py` | `xpanel/main.py` |
| `example/usage/` | `python/example/usage/` |
| `src/generate_proto.py` | `python/src/generate_proto.py` |
| `build-venv.sh` | `xpanel/build-venv.sh` |
| `build.sh` | `xpanel/build.sh` |
| `requirements.txt` | `python/requirements.txt` |
| `requirements-linux.txt` | `xpanel/requirements.txt` |
| the Windows build scripts and Windows requirements file | removed (2.0.0 supports Linux only) |

## License

Copyright © XGRIDS. All rights reserved. <https://www.xgrids.com/>
