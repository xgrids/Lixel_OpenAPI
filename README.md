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
| Status | Released: 2.1.0 | Released: 2.1.0 (what has been verified is listed in its README) |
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

## Supported devices and connection scope

From 2.0.0 onward, this SDK supports only **Lixel L3, Lixel K2 and Lixel L2Pro**. V2.x documentation covers wired connections only. Other models and Wi-Fi/Bluetooth provisioning are outside the V2.x support scope; refer to the matching 1.x documentation for legacy integrations.

## What changes in 2.1.0
**OpenAPI-XPanel has a 3D view.** The new "3D View" tab shows the live point cloud (`lixel/application/report/lio_pcl`), an accumulated map, the trajectory and the device pose (`lixel/application/report/lio_pose`).

The tab only subscribes. Start and stop scanning in the "Publish" panel on the "Control" tab. It requires desktop OpenGL 2.0 or newer; when that is unavailable, the tab displays the reason and the rest of XPanel remains usable. See [xpanel/README.md](xpanel/README.md).

**protobuf: upb by default.** The Python client no longer forces protobuf's pure-Python implementation. It uses the bundled upb implementation by default.

To fall back, set `PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION=python` before the process starts. Protobuf reads the variable on first import, and the packaged XPanel executable uses the same setting.

`OpenAPI-XPanel --self-test` reports `protobuf=upb` or `protobuf=python`. See section 3.1 of the developer guide ([English](docs/lixel_openapi_developer_guide_en.md), [中文](docs/lixel_openapi_developer_guide_zh.md)).

**The Python examples use the same exit-status convention as the C++ examples.**

| Exit status | Meaning |
|-------------|---------|
| `0` | Success |
| `1` | Connection failed, no response, or connection lost |
| `2` | Invalid option or value; nothing is sent |
| `3` | The device returned an error code; the response is still printed |
| `130` | Interrupted with Ctrl-C |

`modeling.py` has additional codes documented in its file header and [python/example/usage/README.md](python/example/usage/README.md).

Compared with 2.0.x:

- A device error now exits with `3` instead of `0`.
- A connection failure prints one concise line and exits with `1` instead of ending with a traceback.
- Unknown action or enum names are rejected with `2` before transmission.
- `--timeout` limits both connection and request waits.

**The statements about RTSP and HTTP access in the protocol reference are corrected** ([English](docs/lixel_openapi_protocol_reference_en.md), [中文](docs/lixel_openapi_protocol_reference_zh.md)):

- **RTSP:** simultaneous streams depend on the model. Lixel L2Pro allows one; Lixel K2 allows up to three with one client per camera; Lixel L3 allows up to three connections in total. A client is registered when it sends `DESCRIBE`.
- **HTTP:** project URLs use `/udisk/` for a USB-drive project and `/sdcard/` for an L3 TF-card project. The reference also explains which host address the client should use.

**The public client-library APIs remain source-compatible with 2.0.x.** The Python `example.core` interface is unchanged. C++ headers, sources, examples and tests are unchanged from 2.0.1 apart from the version number.

Runtime behavior is not identical: protobuf uses upb by default, and the Python example scripts use the exit statuses above. Client-library callers need no source change unless they explicitly require pure-Python protobuf. Automation that invokes example scripts must review the exit-status migration notes.

## What changes in 2.0.1

The `device_config` request can set and query the power-on auto start of the Lixel K2, Lixel L2Pro
and Lixel L3: `system_config.auto_startup` sets it, `command_type` = `CT_GET_SYSTEM_CONFIG` reads it
(section 3.4 of the protocol reference: [English](docs/lixel_openapi_protocol_reference_en.md),
[中文](docs/lixel_openapi_protocol_reference_zh.md)). The Python and C++ `device_config` examples do
both with `--auto-startup 1|0|get`. The change only adds fields: a request that does not use them is
encoded as before, so programs written for 2.0.0 need no change. It passes the unit test with the
device wire bytes and the end-to-end tests against a fake device (see [cpp/README.md](cpp/README.md)).

## What changes in 2.0.0

A supported device with an active OpenAPI authorization accepts requests without an OpenAPI Key. New 2.x integrations leave `openapi_key` empty.

The field remains only for existing 1.x migrations. Do not use a legacy key as a fallback for a missing or exhausted authorization; contact XGRIDS to activate or renew it. The wire format is unchanged (`Header.openapi_key` keeps field number 6).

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

Version 2.0.0 of the C++ client was tested on one L3 without an OpenAPI license for TLS and read-only requests, including legacy-key compatibility for migrating a 1.x program. That key-based path is not the recommended flow for a new V2.x integration. See [cpp/README.md](cpp/README.md) for the `heartbeat`, `device_status`, `system_error` and `lio_pose` subscription results. A licensed device and examples that change device state were not tested in that run.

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
