# Lixel OpenAPI Developer Guide

This manual targets developers building on the Lixel device OpenAPI (based on
MQTT + Protobuf). It covers the protocol architecture, connection and
authentication, message codec, the full interface catalog, and the reusable
client wrapper, GUI control panel, and example scripts shipped with this project.

- Protocol: MQTT / MQTTS
- Payload: Protobuf binary (except the heartbeat, which is JSON text)
- Proto package: `openapi.aiot_msgs`
- Proto source: `proto/openapi/aiot_msgs.proto`

> A Chinese version of this manual is available at `docs/lixel_openapi_developer_guide_zh.md`.

---

## Table of Contents

1. [Architecture](#1-architecture)
2. [Connection & Authentication](#2-connection--authentication)
3. [Message Model & Codec](#3-message-model--codec)
4. [Interface Catalog](#4-interface-catalog)
5. [core Client Wrapper](#5-core-client-wrapper)
6. [GUI Control Panel](#6-gui-control-panel)
7. [Example Scripts](#7-example-scripts)
8. [Localization (i18n)](#8-localization-i18n)
9. [FAQ](#9-faq)

---

## 1. Architecture

The device and client communicate through an MQTT broker (running on the
device). All business messages are serialized with Protobuf and carried as the
MQTT payload. Topics use a three-segment naming scheme:

```
lixel/<domain>/<type>/<name>
```

- `domain`: business domain, mainly `application` in this protocol
- `type`: message direction
  - `request`  client → device (request)
  - `response` device → client (reply to a request)
  - `report`   device → client (active push)
- `name`: specific feature, e.g. `device_info`, `modeling`

There are two typical interaction patterns:

- **Request-response**: the client publishes to `.../request/xxx` and subscribes
  to `.../response/xxx` to await the reply.
- **Subscribe-report**: the client subscribes to `.../report/xxx` and passively
  receives data pushed by the device.

```
┌────────────┐   publish request    ┌──────────────┐
│            │ ───────────────────► │              │
│  Client    │                      │   Device     │
│ (this app) │ ◄─────────────────── │ (MQTT Broker)│
│            │   response / report  │              │
└────────────┘                      └──────────────┘
```

---

## 2. Connection & Authentication

### 2.1 Connection Parameters

Each product model supports only one of the connection modes (not both):

| Protocol | Port | Username | Password | Product model |
|----------|------|----------|----------|---------------|
| MQTT | 1883 | - | - | K1/L2PRO |
| MQTTS | 8883 | *(provided by the vendor)* | *(provided by the vendor)* | Other products (except K1/L2PRO) |

> K1/L2PRO support MQTT only; other products support MQTTS only. Each product
> supports exactly one protocol.

> MQTTS uses TLS. The Python client and OpenAPI-XPanel do not verify the device certificate
> (`CERT_NONE` + `tls_insecure`). The C++ client verifies it by default; see
> [TLS certificate checks](../cpp/README.md#tls-certificate-checks) for the options and for the
> CA certificate of the K2 and L3 ([`certs/lixel_mqtts_ca.crt`](../certs/lixel_mqtts_ca.crt)).
> When MQTTS is selected in the GUI, enter the username/password provided by the vendor manually.

### 2.2 OpenAPI Key (optional)

**Since version 2.0.0, a device that holds an active OpenAPI authorization (`active`) needs
no OpenAPI Key.** Leave `openapi_key` empty (the default) and the client sends no key. The
authorization is granted by XGRIDS; this SDK cannot grant it.

A device that is still on the earlier key-based scheme (the scheme of versions 1.x) keeps
working as before: it needs a valid `openapi_key` in the `Header` of every request, which is
provided by XGRIDS. A valid key is also accepted by every other kind of device, so the same
program can talk to all of them; set the key only for a device that needs it.

| Device | Without a key (or with a wrong key) | With a valid key |
|--------|-------------------------------------|------------------|
| Authorized (`active`) | works | works (not metered) |
| Authorization used up (`expired`) | `EC_ProtoError`, `desc` = `openapi license exhausted` | works |
| Supports authorization but not authorized (`none`) | `EC_ProtoError`, `desc` = `openapi auth error` | works |
| Earlier key-based scheme (the heartbeat has no `Features`) | `EC_ProtoError`, `desc` = `openapi auth error` | works |

A wrong key is treated like no key. For the 12 request/response interfaces that check the key, in
every `EC_ProtoError` case above the device replies with that error instead of staying silent, so
it is not a timeout. `openapi_license` (4.2) is not one of them: it does not check the key, and a
device whose heartbeat `Features` has no `"openapi_license"` has no such topic, does not respond,
and the request times out.

**Which kind of device is it?** Read the heartbeat (`lixel/application/report/heartbeat`).
`Features` containing `"openapi_license"` means the firmware supports OpenAPI authorization;
`OpenapiLicenseState` is then `none`, `active` or `expired` (the field is left out while the
device cannot read its authorization state). A heartbeat without `Features`, or with a
`Features` array that does not contain `"openapi_license"`, comes from a device on the earlier
key-based scheme. `ProtocolVersion` is still `"3.0.0"` and cannot tell the two apart. See
protocol reference 3.1.

- GUI: the "OpenAPI Key (optional)" field of the top connection bar. Leave it empty for a
  device that holds an active OpenAPI authorization. When you "Load template" for publishing,
  a key that was entered is written into `header.openapi_key`; with no key nothing is written.
- Code: set `ClientOptions.openapi_key` only when a key is needed; `request()` / `publish()`
  then fill it into `header.openapi_key` automatically.

```python
from example.core import ClientOptions, OpenApiClient

# A device that holds an active OpenAPI authorization: no key.
with OpenApiClient(ClientOptions(host="192.168.55.1")) as client:
    ...

# A device on the earlier key-based scheme, or one whose authorization is missing or used up:
# set the key.
opts = ClientOptions(host="192.168.55.1", openapi_key="<provided by XGRIDS>")
with OpenApiClient(opts) as client:
    ...  # header.openapi_key is filled automatically
```

**Interfaces that need no key.** On a device with an `active` authorization, all 12
request/response interfaces of section 4 other than `openapi_license` need no key. `openapi_license` (4.2)
needs no key in any authorization state and is not metered.

**Metering.** Only a recording started without a key is metered: a `modeling` request with
`AC_START` that carries no key uses up recording minutes of the authorization, and a
recording started with a valid key uses none. Each full 60 seconds uses 1 minute, and the part
of less than 60 seconds left when the recording ends uses 1 more minute (a 150-second recording
uses 3 minutes). When the minutes run out, the device stops that recording through the normal
stop procedure, so the data already recorded is saved as usual, and the authorization state of
the device becomes `expired`. From then on a request without a key is answered with
`openapi license exhausted`, while a request with a valid key still works. This SDK cannot
grant or install an authorization; read the authorization state from the heartbeat, and query the
authorization code and the remaining minutes with `openapi_license` (4.2).

**Upgrading from 1.x.** Programs written for 1.x need no change: a request with a valid key
is handled exactly as in 1.x and is not metered. To go without a key, the device must already
hold an OpenAPI authorization; then stop passing a key (remove `openapi_key=` / `--key`).

### 2.3 Common Header Fields

The first field of every request/response/report message is usually a `Header`:

| Field | Type | Description |
|-------|------|-------------|
| `seq` | uint32 | Frame sequence number |
| `stamp` | sint64 | Frame timestamp |
| `scaler` | sint64 | Scale factor (used by point cloud, etc.) |
| `device_id` | string | Device ID (generated by the device) |
| `session_id` | string | Session ID (generated by the request/report side) |
| `openapi_key` | string | API key (optional; not needed for a device with an active OpenAPI authorization) |

---

## 3. Message Model & Codec

### 3.1 Proto Compilation

Use the bundled script to compile `proto/openapi/aiot_msgs.proto` into the
Python module `python/src/proto_gen/openapi/aiot_msgs_pb2.py`:

```bash
python python/src/generate_proto.py
```

> Generation uses the current environment's `grpc_tools.protoc`, keeping the
> gencode version consistent with the runtime protobuf version. This project no
> longer forces the pure Python implementation: at runtime protobuf's bundled upb
> (C implementation) is used by default, which decodes faster. If the upb
> extension is unusable in some environment, set
> `PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION=python` to fall back to pure Python. Set it
> **before** the program starts, because protobuf reads it when it is first imported
> (for example `PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION=python python xpanel/main.py`, or
> `export` it in the shell first). It also works for the packaged `OpenAPI-XPanel`
> executable. `OpenAPI-XPanel --self-test` prints the implementation in use as
> `protobuf=upb` or `protobuf=python`.

### 3.2 JSON ↔ Protobuf

The project's core provides `ProtoCodec`, based on
`google.protobuf.json_format`, to convert between dict/JSON and protobuf binary:

```python
from example.core import ProtoCodec

codec = ProtoCodec()

# Encode: dict → protobuf binary
data = codec.encode("DeviceControlRequest", {"action": "AC_SYSTEM_REBOOT"})

# Decode: protobuf binary → dict
result = codec.decode("DeviceControlResponse", data)

# Generate a default template (with all fields)
template = codec.default_json("ModelingRequest")
```

Notes:

- Enum fields accept the enum name string (e.g. `"AC_START"`) or the integer value.
- `bytes` fields appear as base64 strings in the dict.
- Field names keep the proto snake_case (`preserving_proto_field_name=True`).

---

## 4. Interface Catalog

The following interfaces correspond exactly to `aiot_msgs.proto`. Direction
markers: `REQ`=request, `RSP`=response, `RPT`=report. All topics are prefixed
with `lixel/application/`.

### 4.1 Status Monitoring

| Interface | Direction | Topic (prefix omitted) | Message | Description |
|-----------|-----------|------------------------|---------|-------------|
| Device heartbeat | RPT | report/heartbeat | *(JSON)* | Heartbeat broadcast, for discovery |
| Device status | RPT | report/device_status | DeviceStatusReport | Mapping/system/RTK status at 1 Hz |
| Realtime pose | RPT | report/lio_pose | LioPoseReport | Realtime LIO pose while scanning |
| Realtime point cloud | RPT | report/lio_pcl | MqttCompressMsg | Compressed realtime point cloud |
| System error | RPT | report/system_error | SystemErrorReport | System error code report |

The heartbeat payload is JSON text, e.g.:

```json
{"DeviceSN":"A256A60000","Timestamp":1697703246.5,"ProtocolVersion":"3.0.0","Features":["openapi_license"],"OpenapiLicenseState":"active","OpenapiLicenseText":"Authorized"}
```

`Features`, `OpenapiLicenseState` and `OpenapiLicenseText` are added by firmware that supports
OpenAPI authorization; see section 2.2 and protocol reference 3.1.

The realtime point cloud `MqttCompressMsg` needs a second decompress/decode:

1. Deserialize `MqttCompressMsg` to get `compression` (Lz4/Zstd) and `compressed_data`
2. Decompress `compressed_data` according to the compression type. Lz4 data is a raw
   LZ4 block (not the LZ4 frame format) and needs the original size, which is
   `compressed_size` (the size before compression)
3. Deserialize the result as `LioPclReport` to obtain the point array

### 4.2 Device Management

| Interface | Direction | Topic (prefix omitted) | Message |
|-----------|-----------|------------------------|---------|
| Query device info | REQ / RSP | request/device_info · response/device_info | DeviceInfoRequest / DeviceInfoResponse |
| Device config | REQ / RSP | request·response/device_config | DeviceConfigRequest / DeviceConfigResponse (a proto comment mentions `report/device_config`, but no `DeviceConfigReport` message is defined and the device has no such topic; do not subscribe to it) |
| Device control | REQ / RSP | request/device_control · response/device_control | DeviceControlRequest / DeviceControlResponse |
| Query OpenAPI authorization | REQ / RSP | request/openapi_license · response/openapi_license | OpenapiLicenseRequest / OpenapiLicenseResponse |

Device control supported `ActionCmd`: `AC_USB_MASS`, `AC_USB_ETHER`,
`AC_DISK_FORMAT`, `AC_POWER_OFF`, `AC_SYSTEM_REBOOT`.

**Power-on auto start (`device_config`).** The Lixel K2, Lixel L2Pro and Lixel L3 can start up by themselves at power-on. Set it with `system_config.auto_startup` (`1` on, `0` default) and read it with `command_type` = `CT_GET_SYSTEM_CONFIG`; the query returns `system_config.auto_startup` (`1`: the device will start by itself at the next power-on). A response without `system_config`, or an error response, means the device does not support it. The `device_config` examples do both:

```bash
python device_config.py --auto-startup 1      # set
python device_config.py --auto-startup get    # query
```

Fields, results and error cases: protocol reference 3.4.

**Query OpenAPI authorization (`openapi_license`).** This SDK uses `AC_GET_CONFIG` only: set
`action` of the request to `AC_GET_CONFIG`, and the device returns the authorization state and
the remaining recording minutes in `info` of the response.

- No key is needed. The query works in all three states (`none`, `active`, `expired`) and also
  when the device is not activated. It is not metered and uses no recording minutes.
- Only a device whose heartbeat `Features` contains `"openapi_license"` has this topic; read the
  heartbeat before you send the query (see 2.2). Any other device (earlier key-based scheme) does
  not respond and the request times out.
- This SDK cannot grant or install an authorization; this interface is read-only.

Fields of `info`:

| Field | Type | Description |
|-------|------|-------------|
| `licensed` | bool | `true` when the device has an authorization record (an expired one counts) |
| `device_sn` | string | Serial number of the device the authorization is bound to; empty for `none` |
| `code` | string | The authorization code bound to this device, returned as is; empty for `none` |
| `granted_min` | sint64 | Total granted recording minutes; `-1` means a permanent authorization; 0 for `none` |
| `used_min` | sint64 | Total used minutes; 0 for `none`. For a permanent authorization it is still the real total, not `-1` |
| `remaining_min` | sint64 | Remaining minutes; `-1` means a permanent authorization; 0 for `none` |
| `state` | string | `none`, `active` or `expired` |
| `state_text` | string | State text in English: `Not authorized`, `Authorized`, `Expired` |

For a limited authorization, `state` is `active` when `remaining_min` is 1 or more and `expired`
otherwise; a permanent authorization is always `active`. `none` means the device currently has no
usable authorization record. While a recording runs, `remaining_min` drops in real time (metering
rules: see 2.2).

Errors: `info` is present only when `error.code` is `EC_Success` (`success`). This SDK sends only
`AC_GET_CONFIG`; an `action` value the device does not support (for example 0 or `AC_START`) returns
`EC_RequestError` (`unsupported action`), and a request payload that cannot be parsed returns `EC_ProtoError` (`parse error`); neither response has `info`. For the full field
list and examples see protocol reference 3.8.

### 4.3 Scan Mapping

| Interface | Direction | Topic (prefix omitted) | Message |
|-----------|-----------|------------------------|---------|
| Scan control | REQ / RSP / RPT | request·response·report/modeling | ModelingRequest / ModelingResponse / ModelingReport |
| Current project file URLs | REQ / RSP | request/modeling_status · response/modeling_status | ModelingStatusRequest / ModelingStatusResponse |

Scan `action` supports `AC_START` / `AC_STOP`. Key `ModelingRequest` fields:
`project_name`, `record_mode` (RM_CALC/RM_RECORD/RM_RECORD_CALC),
`scan_mode` (SM_PCL/SM_LCC/SM_PORTRAIT),
`mount_type` (MT_HAND/MT_CAR/MT_UAV/MT_BACKPACK),
`assist_mode` (AM_GUIDED/AM_VISUAL).

### 4.4 Point Management

| Interface | Direction | Topic (prefix omitted) | Message |
|-----------|-----------|------------------------|---------|
| Control point operations | REQ / RSP / RPT | request·response·report/control_point | ControlPointRequest / ControlPointResponse / ControlPointReport |
| Measure point operations | REQ / RSP | request/measure_point · response/measure_point | MeasurePointRequest / MeasurePointResponse |

Control point `action` supports `AC_ADD` / `AC_REMOVE`. `AC_UPDATE` is defined in the proto, but the device does not handle it
and returns `EC_ProtoError` (`desc` is `invalid action`).
In standby the device does not reply to control point requests. `AC_ADD` ignores the `id` in the
request; the `id` in the response is chosen by the device and must be used to remove the point. On success the `error.desc` of
`AC_ADD` is the pose of the point (7 floating point numbers separated by spaces), not a text description.
measure point `action` supports `AC_ADD` / `AC_REMOVE` only.

> ⚠️ **The measure point feature is supported on some devices only.** Please
> verify that your target device provides this capability.

### 4.5 Project Management

| Interface | Direction | Topic (prefix omitted) | Message |
|-----------|-----------|------------------------|---------|
| Project list operations | REQ / RSP | request/project_list · response/project_list | ProjectListRequest / ProjectListResponse |

`action` supports `AC_LIST_ALL_PROJECTS` (list), `AC_MODIFY_PROJECT_LABELS`
(modify label, needs `id` + `tag_name`), `AC_DELETE_PROJECTS` (delete, needs
`id_list`).

### 4.6 RTK / Ntrip

| Interface | Direction | Topic (prefix omitted) | Message |
|-----------|-----------|------------------------|---------|
| Get Ntrip profile | REQ / RSP | request/get_ntrip_profile · response/get_ntrip_profile | GetNtripProfileRequest / GetNtripProfileResponse |
| Set Ntrip profile | REQ / RSP | request/set_ntrip_profile · response/set_ntrip_profile | SetNtripProfileRequest / SetNtripProfileResponse |
| Get RTK advanced config | REQ / RSP | request/get_rtk_advance · response/get_rtk_advance | GetRtkAdvanceRequest / GetRtkAdvanceResponse |
| Set RTK advanced config | REQ / RSP | request/set_rtk_advance · response/set_rtk_advance | SetRtkAdvanceRequest / SetRtkAdvanceResponse |

Set Ntrip `action` supports `AC_LOGIN` / `AC_LOGOUT`; CORS type
`CUSTOM/QIANXUN/ZHONGYI`; coordinate frame `UNKNOWN/ITRF2008/WGS84/CGCS2000`.
RTK satellite systems support `GPS/BDS/GLO/GAL/QZSS/IRNSS`.

> ⚠️ **Special note on `SetNtripProfileRequest`**: setting is only allowed when
> the RTK status is `HwConnected`. When the device WiFi is in AP mode (Ntrip data
> is then forwarded over WebSocket), sending this request makes the Response
> return error code `AppCode::EMBError::Unknown`; this error can be ignored and
> the device's Ntrip connection is not affected at all.

### 4.7 Error Code Convention

Request-response messages carry error info in the `Error error = 15` field
(`code` + `desc`). Common error codes: `EC_RequestSuccess`, `EC_RequestError`,
`EC_ProtoError`; Ntrip-related: `EC_NtripLoginSuccess`, `EC_NtripLogoutSuccess`,
`EC_NtripLogoutFailed`, `EC_NtripDisConnected`, `EC_NtripNetworkError`,
`EC_NtripAuthError`.

---

## 5. core Client Wrapper

`python/example/core` provides a reusable, Qt-free wrapper and is the recommended entry
point for secondary development. Install it from a checkout of this repository with
`pip install -e "python[dev]"` (needs pip 21.3 or newer; run `pip install --upgrade pip` first
on Ubuntu 20.04), then generate the protobuf module with
`python python/src/generate_proto.py` (see `python/README.md`).

### 5.1 Modules

| Module | Description |
|--------|-------------|
| `api_catalog.py` | Single source of truth for the interface catalog (`ApiInterface` / `Endpoint` / `Direction`) |
| `proto_codec.py` | `ProtoCodec`: JSON ↔ protobuf codec, default template |
| `openapi_client.py` | `OpenApiClient` / `ClientOptions`: MQTT connection, request-response, subscription |

### 5.2 ClientOptions

```python
from example.core import ClientOptions

opts = ClientOptions(
    host="192.168.55.1",
    port=1883,
    use_tls=False,          # set True for MQTTS
    username="",
    password="",
    openapi_key="",         # optional; if set, written into header.openapi_key automatically
    device_id="",
    connect_timeout=10.0,
    request_timeout=10.0,
)
```

### 5.3 Request-Response

```python
from example.core import OpenApiClient, ClientOptions

with OpenApiClient(ClientOptions(host="192.168.55.1")) as client:
    rsp = client.request(
        req_topic="lixel/application/request/device_info",
        req_message="DeviceInfoRequest",
        payload={},                       # dict or JSON string
        rsp_topic="lixel/application/response/device_info",
        rsp_message="DeviceInfoResponse",
    )
    print(rsp)                            # decoded dict
```

Inside `request()`: subscribe to the response topic → publish the request →
block until the first response → decode and return; raises `TimeoutError` on
timeout.

### 5.4 Subscribe to Reports

```python
def on_status(topic, data):   # data is already decoded into a dict
    print(topic, data)

client.subscribe(
    "lixel/application/report/device_status",
    "DeviceStatusReport",
    on_status,
)
```

For JSON payloads (heartbeat), pass an empty string for `message`, and the
callback receives a string.

### 5.5 API Overview

| Method | Description |
|--------|-------------|
| `connect()` / `disconnect()` | Connect / disconnect (supports `with` context) |
| `is_connected` | Connection status |
| `publish(topic, message, payload)` | Publish a message |
| `subscribe(topic, message, callback)` | Subscribe and register a callback |
| `unsubscribe(topic)` | Unsubscribe |
| `request(...)` | Synchronous request-response call |
| `codec` | Built-in `ProtoCodec` |

---

## 6. GUI Control Panel

`xpanel/main.py` (OpenAPI-XPanel, Linux only; setup and system requirements are in
`xpanel/README.md`) provides a graphical control panel with a "Publish" panel on
the left and a "Subscribe" panel on the right (same layout as the OpenAPI MQTT
Debugger).

```bash
python xpanel/main.py                 # English UI by default
python xpanel/main.py --lang zh       # Start in Chinese (also switchable in the menu)
```

UI structure:

- Menu bar:
  - Settings → Language: switch between English/Chinese live (**English by
    default**), no restart required
  - About: shows the program version injected at build time (`V0.0.0` when run from source)
- Top connection bar: Host / Port / Protocol (MQTT·MQTTS) / Username / Password /
  OpenAPI Key (optional) / Connect
  - Default host is `192.168.55.1`
  - Username/Password are shown only when MQTTS is selected; enter the
    credentials provided by the vendor (hidden and cleared when switching back
    to MQTT)
- Left "Publish" panel (same as the OpenAPI-XPanel):
  - Topic dropdown (editable, prefilled with all publishable request topics)
  - Message type dropdown (Request types only) + Load template (Request types only)
  - Description area: shows the feature description and notes of the selected
    topic, and reminds you which response topic to subscribe to on the right
  - JSON editor + Publish button
  - Selecting a Topic auto-syncs the message type; "Load template" generates a
    default JSON and injects the header
    (seq/stamp/device_id/session_id + openapi_key)
- Right "Subscribe" panel (same as the OpenAPI-XPanel):
  - Topic dropdown (editable) + Subscribe / Subscribe all
  - Wildcard subscription (default `lixel/#`)
  - Current subscription list + Unsub selected / Unsub all
  - Received messages (summary list, auto scroll) + View detail / Clear;
    double-click to see the full decoded content
- "3D View" tab (next to the "Control" tab that holds the two panels above): shows
  the live point cloud (`lixel/application/report/lio_pcl`), an accumulated map, the
  trajectory and the device pose (`lixel/application/report/lio_pose`). It only
  subscribes and never publishes; start and stop scanning with the "Publish" panel.
  The scene needs OpenGL 2.0 or newer; without it, the tab shows the reason and the
  "Control" tab and everything else keep working. Details are in `xpanel/README.md`.

> Publishing only sends a request and does not block the UI; **responses and
> reports are all viewed in the "Subscribe" panel on the right.** So before
> publishing a request, subscribe to the corresponding response topic first (or
> use the wildcard `lixel/#`). The panel auto-decodes by matching the message
> type to the topic; unknown types or JSON payloads (heartbeat) are shown as
> text, binary as a HEX summary, and long fields are truncated automatically.

---

## 7. Example Scripts

`python/example/usage/` provides a standalone, runnable script for each interface — the
most direct reference for secondary development. All are based on
`OpenApiClient` and do not depend on the GUI.

```bash
cd python/example/usage
python device_info.py --host 192.168.55.1 --port 1883
python modeling.py --project demo --watch 5
python heartbeat.py --seconds 15
```

Common arguments: `--host/--port/--tls/--username/--password/--key/--timeout`. `--key` is
optional: a device that holds an active OpenAPI authorization needs none. Any other device
rejects requests without a valid key with `EC_ProtoError` (`openapi auth error`, or
`openapi license exhausted` when the authorization is used up); for such a device add
`--key <your OpenAPI Key>`.
`modeling.py` waits until the device is really scanning before it starts counting `--watch`,
and waits for standby after stopping, so a run takes a minute or more (71 s was measured with `--watch 10` on a Lixel L2Pro).
See `python/example/usage/README.md` for the full list of scripts.

> `lio_pcl.py` demonstrates point cloud decompression and requires
> `pip install lz4 zstandard`; without them the script prints a hint and skips
> point cloud decoding.

---

## 8. Localization (i18n)

All user-visible English source text in the GUI is wrapped with Qt's `self.tr()`;
translations are stored in `xpanel/openapi_xpanel/i18n/openapi_zh.ts` (source language en_US,
target zh_CN).

```bash
# Extract translatable strings from source (update .ts)
bash xpanel/openapi_xpanel/i18n/build_i18n.sh update

# Compile .ts into .qm
bash xpanel/openapi_xpanel/i18n/build_i18n.sh release
```

Underneath it calls the system Qt tools `lupdate` / `lrelease`. The UI is
**English by default** and can be switched live from the "Settings → Language"
menu (no restart required); you can also specify it at startup with
`--lang <code>`:

```
xpanel/openapi_xpanel/i18n/openapi_<lang>.qm
```

To add a language: copy the `.ts` and translate → compile with `lrelease` →
register it in `LANGUAGES` in `xpanel/openapi_xpanel/gui/control_panel.py` → it appears in the menu.

---

## 9. FAQ

**Q: Connection timeout?**
Check the device host/port and whether the protocol matches (1883=MQTT,
8883=MQTTS); MQTTS needs a username/password. The core client's `connect()`
raises `TimeoutError` on timeout.

**Q: No response / request timeout?**
Confirm the request topic matches the message type and the device is in a state that
can respond. Note that some requests are not answered while the device is in standby
(for example `modeling_status` and `control_point`). A device that has no active OpenAPI
authorization answers a missing or wrong `openapi_key` with `EC_ProtoError`, so that is not a
timeout: `desc` = `openapi auth error` for a device on the earlier key-based scheme or one
that is not authorized, and `desc` = `openapi license exhausted` when the recording minutes of
its authorization are used up. See section 2.2. `openapi_license` is the exception: a device
whose heartbeat `Features` has no `"openapi_license"` has no such topic, so a request to it times
out (see 4.2). `request()` defaults to a
10 s timeout, adjustable via `--timeout` or `request_timeout`.

**Q: Protobuf version error?**
Run `python python/src/generate_proto.py` to regenerate, keeping the gencode consistent
with the runtime version; this project uses the pure-Python implementation by
default to avoid C-extension incompatibilities.

**Q: Point cloud decode fails?**
Install the decompression deps `pip install lz4 zstandard`, and make sure the
device is scanning so that point clouds are reported.
Lz4 data is a raw LZ4 block; decompress it with
`lz4.block.decompress(data, uncompressed_size=compressed_size)`. Using `lz4.frame`
fails with `ERROR_frameType_unknown`.

**Q: How to fill enum fields?**
Use the enum name string (recommended, e.g. `"AC_START"`) or the integer value.

---

*This manual is maintained together with the code; the interface catalog follows
`proto/openapi/aiot_msgs.proto`.*
