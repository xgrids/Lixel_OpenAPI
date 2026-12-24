# Lixel OpenAPI Protocol Reference

## 1. Overview

The **Lixel series** is a line of innovative handheld 3D scanning devices. **Lixel OpenAPI** is a set of communication protocol interfaces provided by the Lixel device software. By using this communication interface, users can conveniently control Lixel devices and obtain real-time data from them. Based on this interface, users can develop applications that integrate with Lixel devices. This document provides a detailed description of the communication methods and protocols of the Lixel OpenAPI.

## 2. Communication Methods

### 2.1 Local Communication

Lixel devices have a built-in MQTT broker and RTSP service. Real-time control and real-time point cloud data are transmitted via MQTT, while real-time video is transmitted via RTSP. Lixel devices support both wired and wireless networking with other devices: the wired method uses a USB cable for connection, and the wireless method uses Wi-Fi for networking.

> 💡 **MQTT connection parameters**
> - MQTT version: V3.1.1
> - MQTT address: `mqtt://192.168.55.1` (For wired networking, a fixed IP is used, while for wireless networking, the IP is obtained through the Bluetooth GATT service.)
> - MQTT port: 1883

```text
        Lixel device                              App
  +--------------------+                  +--------------------+
  |    MQTT Broker     | ---- MQTT -----> |  command / data    |
  |    RTSP-server     | ---- RTSP -----> |  real time video   |
  +--------------------+                  +--------------------+
```

#### 2.1.1 USB Connect

> 💡 Devices running Linux, Windows, or Android utilize RNDIS for network sharing with Lixel devices.
> iOS devices employ USB Tethering for network sharing with Lixel devices.

```text
  Lixel device (192.168.55.1)                     other device
      +---------+                                    +---------+
      |   USB   | <----- RNDIS / USB Tethering ----> |   USB   |
      +---------+                                    +---------+
```

#### 2.1.2 Wi-Fi Connect

> 💡 Lixel devices support wireless connections in three modes: **Normal Mode** (other devices act as the hotspot), **Quick Connect Mode** (the Lixel device acts as the hotspot), and **Bridge Mode** (using a router). All modes require Bluetooth for network configuration. The Lixel device accepts a Bluetooth connection to configure Wi-Fi, enabling the device to connect to the specified network.
>
> The Bluetooth naming rule of Lixel devices consists of 10 characters: it starts with the fixed prefix **"XGR-"**, followed by the last 6 digits of the SN code. For example: **"XGR-A12345"**.

```text
      Lixel device                                 other device
      +---------+                                      +---------+
      |   BT    | <----- Bluetooth (network config) -> |   BT    |
      |  WiFi   | <----- WiFi (data) ----------------> |  WiFi   |
      +---------+                                      +---------+
```

Bluetooth service definition:

```cpp
/* Android GATT Characteristic Types */
#define UUID_GATT 0x1801
#define GATT_CHARAC_WIFI_INFO_SET 0x2AB0
#define GATT_CHARAC_WIFI_STATUS_GET 0x2AB1

/* iOS GATT Characteristic Types */
#define IOS_UUID_GATT 0x7F00
#define IOS_GATT_CHARAC_WIFI_INFO_SET 0x7F01
#define IOS_GATT_CHARAC_WIFI_STATUS_GET 0x7F02

#pragma pack(1)
/***********************************************************
 * WiFi status information (device -> Android)
 * ssid_len : 0 means WiFi is disconnected
 * ssid     : WiFi access point name
 * ip_len   : 0 means WiFi has no assigned IP
 * ip       : WiFi IP address
 * auth_mode: Not used yet
 * wifi_mode: 0 - STA mode  1 - AP mode (Quick Connect mode) 255 - ignore WiFi mode
 **********************************************************/
typedef struct wifi_info_s {
    uint8 ssid_len;
    uint8 ssid[32];
    uint8 passwd_len;
    uint8 passwd[64];
    uint8 auth_mode;
    uint8 wifi_mode;        // 0: Normal mode 1: Quick Connect mode 255: Only configure country code
    uint8 country_code[2];  // Country code (ISO2)
} wifi_info_t;

typedef struct wifi_status_s {
    uint8 ssid_len;
    uint8 ssid[32];
    uint8 ip_len;
    uint8 ip[16];
    uint8 connect_state;    // 0 - Not connected 1 - Connected successfully 2 - Connecting 3 - Device scanning
    uint8 wifi_mode;        // 0: Normal mode 1: Quick Connect mode
    uint8 country_code[2];  // Country code (ISO2)
} wifi_status_t;
#pragma pack()
```

The BLE network-configuration flow between the Lixel device and the APP is as follows:

```text
        Lixel device                                    APP
  +----------------------+                     +----------------------+
  | BLE set to slave mode|                     | BLE set to master mode|
  +----------+-----------+                     +----------+-----------+
             |                                            |
             v                                            v
  +----------------------+                     +----------------------+
  | start broadcast BLE  |                     |      search BLE      |
  +----------+-----------+                     +----------+-----------+
             |                                            |
             v            <---- connecting... ---->       v
  +----------------------+                     +----------------------+
  |     wait connect     |                     |     BLE connect      |
  +----------+-----------+                     +----------+-----------+
             |                                            |
             |  <-------- BLE connect success --------    |
             v                                            v
  +----------------------+   BLE connect success  +----------------------+
  |   send wifi status   | ---------------------> |   get wifi status    |
  +----------+-----------+                     +----+------------+------+
             |                                      |            |
             |                        wifi connect  |            | wifi
             |                              failed   v           | connected
             |                     +----------------------+      |
             |   <---- wifi info --|    send wifi info     |     |
             v                     +----------+-----------+      |
  +----------------------+                     |                 |
  |    get wifi info     |                     v                 v
  +----------+-----------+                +----------------------+
             |                            |         end          |
             v                            +----------------------+
  +----------------------+
  |     connect wifi     |
  +----------+-----------+
             |
             v
  +----------------------+
  |         end          |
  +----------------------+
```

### 2.2 Communication Authentication (key optional)

`openapi_key` is optional. For each request the device decides in this order:

1. The header carries a valid `openapi_key`, and on a device that checks `device_id` the `device_id` matches: the request is executed as before 2.0.0. It is not metered and does not depend on the authorization state in step 3.
2. The header carries a valid `openapi_key`, but the `device_id` does not match: the device replies with `error.code` set to `EC_ProtoError` and `error.desc` set to `device auth error`.
3. The header carries no `openapi_key`, or a wrong one (a wrong key is treated like no key): the authorization state of the device decides.

| Authorization state of the device | Reply to a request without a valid key |
|-----------------------------------|----------------------------------------|
| `active` (authorized) | The request is executed. |
| `expired` (the recording minutes of the authorization are used up) | `error.code` = `EC_ProtoError` (0x32040001), `error.desc` = `openapi license exhausted`. |
| `none` (the firmware supports authorization, the device has none) | `error.code` = `EC_ProtoError`, `error.desc` = `openapi auth error`. |
| Earlier key-based scheme (the firmware does not support authorization) | `error.code` = `EC_ProtoError`, `error.desc` = `openapi auth error`, and no business data. The key is provided by XGRIDS. |

The 12 request/response interfaces listed in section 4 of the developer guide (not counting `openapi_license`, which does not check the key; see 3.8), `device_info` included, behave this way.

How to tell which row applies to a device: see the `Features` and `OpenapiLicenseState` fields of the heartbeat in section 3.1. A client that has a valid key may always send it, because every kind of device accepts it; a client without a key sends none.

The authorization is granted by XGRIDS; this SDK cannot grant or install it, and reads the authorization state from the heartbeat (section 3.1); the authorization code and the remaining minutes are queried with `openapi_license` (section 3.8). Only a recording started by a `modeling` request with `AC_START` that carries no key is metered; see section 2.2 of the developer guide for the rules.

```protobuf
message Header {
    uint32 seq = 1;   // Frame sequence number
    sint64 stamp = 2; // Frame timestamp
    sint64 scaler = 3; // Scaling factor (positive: magnification, negative: reduction, 0: disable scaling)
    string device_id = 4;            // Device ID (generated by the device)
    string session_id = 5;           // Session ID (generated by the requester/reporter)
    optional string openapi_key = 6; // API key, optional (not needed by a device with an active OpenAPI authorization; see docs)
}
```

## 3. Real-time Control Protocol (MQTT)

### 3.1 Heartbeat Report

> ⚠️ **Note:** The heartbeat message is the only message in OpenAPI whose payload is in JSON format. By subscribing to this message, the protocol version used by the device can be obtained, enabling protocol compatibility design.

| Field | Value |
|-------|-------|
| Function | Periodic Heartbeat Publishing (1Hz) |
| MQTT Property | QoS: 0; Publisher: Lixel Device; Subscriber: APP |
| Topic | `lixel/application/report/heartbeat` |

Payload (JSON):

```json
{
    "DeviceSN":"A256A60000",
    "Timestamp":1697703246.5,
    "ProtocolVersion":"3.0.0",
    "Features":["openapi_license"],
    "OpenapiLicenseState":"active",
    "OpenapiLicenseText":"Authorized"
}
```

Note:
- `DeviceSN`: Device Serial Number
- `Timestamp`: Current Device Time
- `ProtocolVersion`: Protocol Version Number. It stays `"3.0.0"` and cannot be used to tell whether the device supports OpenAPI authorization.

The fields below are added by firmware that supports OpenAPI authorization (see section 2.2):

| Field | Type | Values | Description |
|-------|------|--------|-------------|
| `Features` | string array | contains `"openapi_license"` | The firmware supports OpenAPI authorization. A heartbeat without this field, or whose array does not contain this value, comes from a device on the earlier key-based scheme. |
| `OpenapiLicenseState` | string | `none`, `active`, `expired` | Authorization state. Left out while the device cannot read its own authorization state. |
| `OpenapiLicenseText` | string | `Not authorized`, `Authorized`, `Expired` | State as English text that can be shown as is. Left out together with `OpenapiLicenseState`. |

### 3.2 Device Status Report

| Field | Value |
|-------|-------|
| Function | Periodically publish device status (1 Hz) |
| MQTT Property | QoS: 0; Publisher: Lixel Device; Subscriber: APP |
| Topic | `lixel/application/report/device_status` |
| Payload | `openapi.aiot_msgs.DeviceStatusReport` |

```protobuf
message DeviceStatusReport {
    message DeviceStatus {
        sint32 app_sessions = 1; // Number of APP sessions
    }
    Header header = 1;
    uint32 modeling_state = 2; // Unified status code
    string device_sn = 3;      // Device serial number
    string project_id = 4;     // Project name
    string time_zone = 5;      // Current time zone
    bool init_ready = 6;       // 0: Not initialized, 1: Initialized
    SystemStatus system_status = 7;
    RtkStatus rtk_status = 8;
    DeviceStatus device_status = 9;
}
```

Note — `modeling_state` enum: `EC_UnknownState`, `EC_ScanReady`, `EC_ScanStarting`, `EC_ScanModeling`, `EC_ScanStopping`, `EC_ScanStopped`, `EC_ScanMappingAbort`, `EC_ScanNotAllowedInUsbMass`, `EC_ScanProjectTransferring`.

Note — `init_ready` tells whether SLAM is ready for the current scan; it does not mean the device needs to be initialized. After an `AC_START` the device sets it to `true` once SLAM has started, and sets it back to `false` when the scan stops. A device in standby therefore always reports `false`. This is the normal value: the OpenAPI has no separate initialization step and needs none.

### 3.3 Device Information Retrieval

**Device Info Request** — QoS: 0; Publisher: APP; Subscriber: Lixel Device
Topic: `lixel/application/request/device_info`
Payload: `openapi.aiot_msgs.DeviceInfoRequest`

```protobuf
message DeviceInfoRequest {
    Header header = 1;
}
```

**Device Info Response** — QoS: 0; Publisher: Lixel Device; Subscriber: APP
Topic: `lixel/application/response/device_info`
Payload: `openapi.aiot_msgs.DeviceInfoResponse`

```protobuf
message DeviceInfoResponse {
    Header header = 1;
    DeviceInfo device_info = 2;
    CumulativeInfo cumulative_info = 3;
    Error error = 15;
}
```

Note — not every device fills every sub-message of `DeviceInfo`; for example, some devices do not return `storage_info`. A sub-message that is not filled is absent from the decoded JSON. Clients should treat it as "not provided", not as an error. The USB disk read/write state is available in `udisk_info.rw_enable`.

### 3.4 Device Configuration

**Device Config Request** — QoS: 0; Publisher: APP; Subscriber: Lixel Device
Topic: `lixel/application/request/device_config`
Payload: `openapi.aiot_msgs.DeviceConfigRequest`

```protobuf
message DeviceConfigRequest {
    enum CommandType {
        CT_CONFIG = 0;            // default (configure the device)
        CT_GET_SYSTEM_CONFIG = 3; // query the system configuration
    }
    message TimeConfig {
        sint64 time_secs = 1; // Timestamp (seconds precision)
        string time_zone = 2; // Time zone (e.g. "Asia/Shanghai")
    }
    message MainStorageConfig {
        sint32 storage_type = 1; // 0: internal storage, 1: TF card, 2: USB Disk
    }
    message SystemConfig {
        // Power-on auto start: the device starts up by itself when power is applied.
        // Set: 0: default, 1: enable. Takes effect at the next power-on; any other value is an error.
        // Query (CT_GET_SYSTEM_CONFIG): 0: the device will not start by itself at the next power-on,
        //   1: it will. A device that does not support it leaves the field out of the response or answers with an error.
        optional sint32 auto_startup = 4;
    }
    Header header = 1;
    optional TimeConfig time_config = 4;
    optional MainStorageConfig main_storage_config = 8;
    optional SystemConfig system_config = 10;
    CommandType command_type = 15;
}
```

**Device Config Response** — QoS: 0; Publisher: Lixel Device; Subscriber: APP
Topic: `lixel/application/response/device_config`
Payload: `openapi.aiot_msgs.DeviceConfigResponse`

```protobuf
message DeviceConfigResponse {
    Header header = 1;
    oneof config {
        // WHEN command_type: CT_GET_SYSTEM_CONFIG (currently only auto_startup is returned)
        DeviceConfigRequest.SystemConfig system_config = 4;
    }
    // Possible error codes: EC_RequestSuccess, EC_RequestError, EC_ProtoError
    Error error = 15;
}
```

**Power-on auto start.** The Lixel K2, Lixel L2Pro and Lixel L3 can start up by themselves at power-on (when power is applied). Set it with `system_config.auto_startup` of the request and read it back with a query.

| Request | What to send | Result |
|---------|--------------|--------|
| Set | `system_config.auto_startup` = `1` (on) or `0` (default) | `EC_Success`. It takes effect at the next power-on and stays until you set it again. |
| Query | `command_type` = `CT_GET_SYSTEM_CONFIG`, nothing else | `EC_Success`, and `system_config.auto_startup` in the response. |

- Query result: `1` means the device will start by itself at the next power-on, `0` means it will not. The query currently returns `auto_startup` only.
- `0` is the default. It is not a way to switch off a device that always starts by itself at power-on: such a device accepts `0` and still reports `1`.
- A value other than `0` or `1`, or a set request that the device cannot carry out, returns an error (`EC_RequestError` or `EC_ProtoError`, depending on the device). On a device that does not have this function a query returns either an error or a response without `system_config`: treat both as "not supported", not as `0`.

### 3.5 Device Control

**Device Control Request** — QoS: 0; Publisher: APP; Subscriber: Lixel Device
Topic: `lixel/application/request/device_control`
Payload: `openapi.aiot_msgs.DeviceControlRequest`

```protobuf
message DeviceControlRequest {
    Header header = 1;
    Application.ActionCmd action = 2;
}
```

**Device Control Response** — QoS: 0; Publisher: Lixel Device; Subscriber: APP
Topic: `lixel/application/response/device_control`
Payload: `openapi.aiot_msgs.DeviceControlResponse`

```protobuf
message DeviceControlResponse {
    Header header = 1;
    Application.ActionCmd action = 2;
    Error error = 15;
}
```

### 3.6 Scan Control

**Scan control request** — QoS: 0; Publisher: APP; Subscriber: Lixel Device
Topic: `lixel/application/request/modeling`
Payload: `openapi.aiot_msgs.ModelingRequest`

```protobuf
message ModelingRequest {
    Header header = 1;
    Application.ActionCmd action = 2; // Supports AC_START / AC_STOP
    string project_name = 3;          // Custom project name
    Modeling.RecordMode record_mode = 4;
    Modeling.ScanMode scan_mode = 5;
    Modeling.MountType mount_type = 6;
    string pre_project_id = 7; // Previous project ID (continued-scan feature in later versions)
    Modeling.AssistMode assist_mode = 8; // Scan assist mode
}
```

**Scan control response** — QoS: 0; Publisher: Lixel Device; Subscriber: APP
Topic: `lixel/application/response/modeling`
Payload: `openapi.aiot_msgs.ModelingResponse`

```protobuf
message ModelingResponse {
    Header header = 1;
    Application.ActionCmd action = 2;
    Error error = 15;
}
```

**Scan status report** — QoS: 0; Publisher: Lixel Device; Subscriber: APP
Topic: `lixel/application/report/modeling`
Payload: `openapi.aiot_msgs.ModelingReport`

```protobuf
message ModelingReport {
    message ScanStatus {
        float move_distance = 1; // Travel distance
        float move_speed = 2;    // Movement speed
        sint64 scan_time = 3;    // Scan time (unit: seconds)
    }
    Header header = 1;
    sint32 pgo_progress = 2; // Data processing progress after scan finished (0~100)
    ScanStatus scan_status = 3;
}
```

### 3.7 Anomaly Report

**Anomaly report** — QoS: 0; Publisher: Lixel Device; Subscriber: APP
Topic: `lixel/application/report/system_error`
Payload: `openapi.aiot_msgs.SystemErrorReport`

```protobuf
message SystemErrorReport {
    Header header = 1;
    Error error = 15;
}
```

### 3.8 Authorization Query

> ⚠ **Note:** Only a device whose heartbeat `Features` contains `"openapi_license"` has this topic (see 3.1). A device on the earlier key-based scheme does not respond; the request times out instead of returning an error response.

This SDK uses `AC_GET_CONFIG` only. The topic does not check `openapi_key` and is not bound by the authorization-state rules of 2.2: the query works in all three states (`none`, `active`, `expired`) and also when the device is not activated, with or without a key and whether or not the key is correct. The query is not metered. This SDK cannot grant or install an authorization.

**Authorization query request (Openapi License Request)** — QoS: 0; Publisher: APP; Subscriber: Lixel Device
Topic: `lixel/application/request/openapi_license`
Payload: `openapi.aiot_msgs.OpenapiLicenseRequest`

```protobuf
message OpenapiLicenseRequest {
    Header header = 1;
    Application.ActionCmd action = 2; // AC_GET_CONFIG
    string license = 3;               // not used by this SDK, leave empty
}
```

`action` must be `AC_GET_CONFIG`; this SDK does not use `license`, leave it empty.

**Authorization query response (Openapi License Response)** — QoS: 0; Publisher: Lixel Device; Subscriber: APP
Topic: `lixel/application/response/openapi_license`
Payload: `openapi.aiot_msgs.OpenapiLicenseResponse`

```protobuf
message OpenapiLicenseInfo {
    reserved 2, 3;
    bool licensed = 1;         // an authorization record exists (expired ones included)
    string device_sn = 4;      // serial number of the device the authorization is bound to
    string code = 5;           // authorization code bound to this device
    sint64 granted_min = 6;    // total granted minutes, -1 for a permanent authorization
    sint64 used_min = 7;       // total used minutes
    sint64 remaining_min = 8;  // remaining minutes, -1 for a permanent authorization
    string state = 9;          // none, active, expired
    string state_text = 10;    // state text in English
}
message OpenapiLicenseResponse {
    Header header = 1;                // session_id is the same as in the request
    Application.ActionCmd action = 2; // the action of the request
    OpenapiLicenseInfo info = 3;
    Error error = 15;
}
```

The `header` of the response is copied from the request (`session_id` is the same) and `action` echoes the request. `info` is present only when `action` is `AC_GET_CONFIG` and `error.code` is `EC_Success`.

Fields of `info`:

| Field | Type | Unit / values | Description |
|-------|------|---------------|-------------|
| `licensed` | bool | `true` / `false` | `true` when the device has an authorization record (an expired one counts) |
| `device_sn` | string | serial number | Serial number of the device the authorization is bound to; empty for `none` |
| `code` | string | authorization code | The authorization code bound to this device, returned as is; empty for `none` |
| `granted_min` | sint64 | minutes | Total granted recording minutes; `-1` means a permanent authorization; 0 for `none` |
| `used_min` | sint64 | minutes | Total used minutes; 0 for `none`. For a permanent authorization it is still the real total, not `-1` |
| `remaining_min` | sint64 | minutes | Remaining minutes; `-1` means a permanent authorization; 0 for `none`. Drops in real time while a recording runs |
| `state` | string | `none`, `active`, `expired` | Authorization state |
| `state_text` | string | see below | State text in English, can be shown as is |

`state` and `state_text`:

| `state` | `state_text` | Meaning | Minute fields |
|---------|--------------|---------|---------------|
| `none` | `Not authorized` | The device currently has no usable authorization record | `device_sn` and `code` are empty strings; `granted_min`, `used_min` and `remaining_min` are 0 |
| `active` | `Authorized` | A limited authorization with `remaining_min` of 1 or more, or a permanent authorization | `granted_min` and `remaining_min` are `-1` for a permanent authorization |
| `expired` | `Expired` | A limited authorization with `remaining_min` below 1 | `remaining_min` is 0 |

Errors:

| `error.code` | `error.desc` | Condition | `info` |
|--------------|--------------|-----------|--------|
| `EC_Success` (0x12040001) | `success` | `action` is `AC_GET_CONFIG` | present |
| `EC_RequestError` (0x32040002) | `unsupported action` | `action` is a value the device does not support, for example 0 or `AC_START`; this SDK sends only `AC_GET_CONFIG` | absent |
| `EC_ProtoError` (0x32040001) | `parse error` | The request payload cannot be parsed | absent |

JSON examples (actual decoded output of `ProtoCodec`; sint64 values are strings in JSON). A limited authorization:

```json
{
  "header": {"session_id": "s1", "seq": 0, "stamp": "0", "scaler": "0", "device_id": ""},
  "action": "AC_GET_CONFIG",
  "info": {
    "licensed": true,
    "device_sn": "FAKE-0001",
    "code": "TEST-CODE-0001",
    "granted_min": "600",
    "used_min": "125",
    "remaining_min": "475",
    "state": "active",
    "state_text": "Authorized"
  },
  "error": {"code": 302252033, "desc": "success"}
}
```

A permanent authorization:

```json
{
  "header": {"session_id": "s1", "seq": 0, "stamp": "0", "scaler": "0", "device_id": ""},
  "action": "AC_GET_CONFIG",
  "info": {
    "licensed": true,
    "device_sn": "FAKE-0001",
    "code": "TEST-CODE-0001",
    "granted_min": "-1",
    "used_min": "125",
    "remaining_min": "-1",
    "state": "active",
    "state_text": "Authorized"
  },
  "error": {"code": 302252033, "desc": "success"}
}
```

## 4. Real-time Data Transmission (MQTT)

### 4.1 Real-time Point Cloud Upload

**Real-time point cloud upload** — QoS: 0; Publisher: Lixel Device; Subscriber: APP
Topic: `lixel/application/report/lio_pcl`
Payload: `openapi.aiot_msgs.MqttCompressMsg`

```protobuf
message LioPclReport {
    message Point {
        sint64 x = 1;    // val = raw value * header.scaler
        sint64 y = 2;    // val = raw value * header.scaler
        sint64 z = 3;    // val = raw value * header.scaler
        uint32 rgbi = 4; // R + G + B + Intensity
    }
    Header header = 1;
    repeated Point points = 2; // Point cloud data
}
message MqttCompressMsg {
    enum CompressionType {
        CompressionLz4 = 0;
        CompressionZstd = 1;
    }
    Header header = 1;
    CompressionType compression = 2; // Compression type
    uint32 compressed_size = 3; // Data size before compression (serialized LioPclReport size)
    bytes compressed_data = 4; // Compressed data (compressed serialized LioPclReport)
}
```

> ⚠️ To reduce the size of transmitted data, point cloud data is compressed using LZ4.
> The format is a raw LZ4 block (not the LZ4 frame format); decompression needs the
> original size, which is `compressed_size` (the size before compression).

> Restoring coordinates: the device multiplies the real coordinate by `header.scaler`, truncates it to an integer and sends it as `sint64`. To restore it, divide the wire integer by `header.scaler`, that is `x_real = int(x) / int(header.scaler)`, and the same for `y` and `z`. The device was measured sending `scaler = 1000`. With the protobuf JSON mapping a decoded `sint64` is a string, so convert it to an integer before doing arithmetic.

### 4.2 Real-time Pose Upload

**Real-time pose upload** — QoS: 0; Publisher: Lixel Device; Subscriber: APP
Topic: `lixel/application/report/lio_pose`
Payload: `openapi.aiot_msgs.LioPoseReport`

```protobuf
message LioPoseReport {
    Header header = 1;
    PoseStamped pose = 2;
    float distance = 3;      // Distance (meters)
    float pose_accuracy = 4; // Not used yet
}
```

## 5. Real-time Video Streaming (RTSP)

The Lixel device has a built-in RTSP server. When the device successfully starts scanning, it pushes the camera video streams in real time, one stream per camera, and a client gets the stream of the address it connects to. How many streams can be pulled at the same time depends on the model (see the table after the parameters). The video stream address format is as follows:

> **`rtsp://<lixel_device_ipaddr>:8554/live/chn_<camera_name>`**
>
> Examples:
> - `rtsp://192.168.55.1:8554/live/chn_left`
> - `rtsp://192.168.55.1:8554/live/chn_right`

| Parameter | Description |
|-----------|-------------|
| `lixel_device_ipaddr` | IP address of the Lixel device: fixed at `192.168.55.1` for wired connection; use Bluetooth to obtain the Wi-Fi address for wireless connection; fixed at `192.168.56.1` in flash (Quick Connect) mode |
| `camera_name` | Camera name. Must be obtained by sending a device information request (`DeviceInfoRequest`) via MQTT: `DeviceInfoResponse.device_info.camera_info.camera_list`. On the Lixel K2 and the Lixel L2Pro the list has three fixed positions, left, center and right; a position whose camera does not exist or has no preview enabled is an empty string (for example `["left", "", "right"]`), and empty strings must be skipped when building the address. On the Lixel L3 the list holds the camera names of the model and no empty strings |

How many streams can be pulled at the same time depends on the model:

| Model | Streams at the same time | When a further connection comes in |
|-------|--------------------------|------------------------------------|
| Lixel L2Pro | 1 for the whole device, whichever camera it is | The connection made last is served. The earlier connection stays open, but it stops producing frames (the picture freezes). Several clients on the same camera all get frames, but when one of them disconnects, the others stop producing frames as well |
| Lixel K2 | Up to 3, one per camera; different cameras do not affect each other | A camera keeps one client: a new connection to the same camera replaces the old one, and the device closes the old connection |
| Lixel L3 | Up to 3 connections in total for the whole device, counted over all cameras | When a fourth connection comes in, the earliest one stops producing frames while its connection stays open; a camera that has no other connection then has no picture. Several clients may connect to the same camera, they do not replace each other; but when one of them disconnects, the other connections to that camera stop producing frames as well |

The device registers a client when it receives the RTSP `DESCRIBE` request, not when playback starts. A connection that only sends `DESCRIBE` (for example to test that the address works) therefore already counts: on a Lixel K2 it replaces the client of that camera, on a Lixel L2Pro and a Lixel L3 it takes one of the connection slots.

## 6. Cloud Control Function (MQTT)

**Not yet available.**

## 7. Project File Access Function (Samba)

The file access feature (Samba) is disabled by default. It must be enabled through the device control protocol (`action: AC_START_FS`) before it can be accessed.

| Parameter | Value | Remarks |
|-----------|-------|---------|
| Service Address | `smb://<device_ip>/share` | `device_ip` matches the MQTT connection address |
| Username | `admin` | Default, unmodifiable |
| Password | `admin123` | Default, unmodifiable |

### HTTP access

Besides Samba, the URLs returned in `ProjectInfo.*_url` (`ProjectListResponse`) and `ModelingStatusResponse.*_url` are HTTP addresses of the form `http://<host>/static/<project directory>/...`. In `ProjectInfo.*_url`, a project on an external USB drive has `/udisk/` in place of `/static/`, and on a Lixel L3 a project on the TF card has `/sdcard/`; `ModelingStatusResponse.*_url` always use `/static/`. The device fills in `<host>` itself: the IPv4 address of its wireless interface (`wlan0`), or `192.168.55.1` when that interface has no address. The client may not be able to reach that address: on a Lixel L2Pro the returned `<host>` was measured as `192.168.56.1` over the wired connection, which is not reachable; `192.168.55.1` is the address of the USB wired connection (see `lixel_device_ipaddr` in section 5), so a client that reaches the device another way, for example through its network port, or after the USB cable is unplugged, cannot use it. Clients should replace the host part of the URL with the address used for the MQTT connection and keep the rest of the URL.

## 8. Error Code Definition

```cpp
enum ErrorCode: uint32 {
        // General status codes
        EC_UnknownState = 0x12040000,       // NOLINT: Unknown state (0x12040000)
        EC_Success,                         // NOLINT: Success (0x12040000+1)
        EC_SuccessAndReboot,                // NOLINT: Success and reboot (0x12040000+2)
        EC_RequestSuccess = EC_Success,     // NOLINT: Request successful (0x12040000+1)

        // General error codes
        EC_UnknownError = 0x32040000,       // NOLINT: Unknown error (0x32040000)
        EC_ProtoError,                      // NOLINT: Protocol error (0x32040000+1)
        EC_RequestError,                    // NOLINT: Request error (0x32040000+2)

        // Upgrade status codes
        EC_UpgradeOnGoing = 0x12040000+200,     // NOLINT: Upgrade in progress (0x12040000+200)
        EC_UpgradeFileNotExist,                 // NOLINT: File does not exist (0x12040000+201)
        EC_UpgradeFileBroken,                   // NOLINT: File is corrupted (0x12040000+202)
        EC_UpgradeProtoError,                   // NOLINT: Protocol error (0x12040000+203)
        EC_UpgradeFailed,                       // NOLINT: Upgrade failed (0x12040000+204)
        EC_UpgradeSucceed,                      // NOLINT: Upgrade succeeded (0x12040000+205)
        EC_UpgradeLowBattery,                   // NOLINT: Battery level too low (0x12040000+206)
        EC_UpgradeInternalError,                // NOLINT: Internal error (0x12040000+207)

        // Activation status codes
        EC_Activated = 0x12040000+500,          // NOLINT: Activated (0x12040000+500)
        EC_Deactivated,                         // NOLINT: Not activated (0x12040000+501)

        // Ntrip status codes
        EC_NtripLoginSuccess = EC_Success,      // NOLINT: Ntrip login successful (0x12040000+1)
        EC_NtripLogoutSuccess = EC_Success,     // NOLINT: Ntrip logout successful (0x12040000+1)
        EC_NtripDisConnected = 0x12040000+401,  // NOLINT: Ntrip service disconnected (0x12040000+401)

        // Ntrip error codes
        EC_NtripLogoutFailed = EC_RequestError, // NOLINT: Ntrip logout failed (0x32040000+2)
        EC_NtripNetworkError,                   // NOLINT: Ntrip network error (0x32040000+3)
        EC_NtripAuthError,                      // NOLINT: Ntrip authentication failed (0x32040000+4)
        EC_NtripTimeoutError,                   // NOLINT: Ntrip execution timeout error (0x32040000+5)

        // Udisk error codes
        EC_UdiskNotMounted = 0x32040000+11,     // NOLINT: External storage not mounted (0x32040000+11)
        EC_UdiskStorageLow,                     // NOLINT: External storage space insufficient (0x32040000+12)
        EC_UdiskNoProject,                      // NOLINT: No project to transfer (0x32040000+13)
        EC_UdiskTransferError,                  // NOLINT: External storage transfer error (0x32040000+14)
        EC_UdiskLowBattery,                     // NOLINT: Insufficient battery for external storage transfer (0x32040000+15)

        // Device exception codes
        EC_ExBatteryLow = 0x32010000+0x1001,    // NOLINT: Low battery level (0x32010000+0x1001)
        EC_ExStorageLow,                        // NOLINT: Low storage capacity (0x32010000+0x1002)
        EC_ExImuAbnormal,                       // NOLINT: IMU abnormal (0x32010000+0x1003)
        EC_ExImuHalt,                           // NOLINT: IMU stopped working (0x32010000+0x1004)
        EC_ExEncoderAbnormal,                   // NOLINT: Encoder abnormal (0x32010000+0x1005)
        EC_ExEncoderHalt,                       // NOLINT: Encoder stopped working (0x32010000+0x1006)
        EC_ExCamera0Abnormal,                   // NOLINT: Camera 0 abnormal (0x32010000+0x1007)
        EC_ExCamera0Halt,                       // NOLINT: Camera 0 stopped working (0x32010000+0x1008)
        EC_ExCamera1Abnormal,                   // NOLINT: Camera 1 abnormal (0x32010000+0x1009)
        EC_ExCamera1Halt,                       // NOLINT: Camera 1 stopped working (0x32010000+0x100A)
        EC_ExCamera3Abnormal,                   // NOLINT: Camera 3 abnormal (0x32010000+0x100B)
        EC_ExCamera3Halt,                       // NOLINT: Camera 3 stopped working (0x32010000+0x100C)
        EC_ExCamera2Abnormal,                   // NOLINT: Camera 2 abnormal (0x32010000+0x100D)
        EC_ExCamera2Halt,                       // NOLINT: Camera 2 stopped working (0x32010000+0x100E)
        EC_ExBatteryEmpty,                      // NOLINT: Battery depleted (0x32010000+0x100F)
        EC_ExStorageEmpty,                      // NOLINT: Storage depleted (0x32010000+0x1010)
        EC_ExLidarAbnormal,                     // NOLINT: LiDAR abnormal (0x32010000+0x1011)
        EC_ExLidarHalt,                         // NOLINT: LiDAR stopped working (0x32010000+0x1012)
        EC_ExCpuTempHigh,                       // NOLINT: CPU temperature too high (0x32010000+0x1013)
        EC_ExSlipRingOverLife,                  // NOLINT: Slip ring service life expired (0x32010000+0x1014)
        EC_ExHardwareFault,                     // NOLINT: Hardware fault (0x32010000+0x1015)
        EC_ExMagneticAbnormal,                  // NOLINT: Magnetic sensor abnormal (0x32010000+0x1016)
        EC_ExMagneticHalt,                      // NOLINT: Magnetometer data stopped (0x32010000+0x1017)
        EC_ExSlamStopFailed,                    // NOLINT: Algorithm stop exception (0x32010000+0x1018)
        EC_ExBatteryTempHigh,                   // NOLINT: Battery temperature too high (0x32010000+0x1019)
        EC_ExUdiskLow,                          // NOLINT: External storage capacity low (0x32010000+0x101A)
        EC_ExUdiskEmpty,                        // NOLINT: External storage capacity depleted (0x32010000+0x101B)
        EC_ExUdiskRemove,                       // NOLINT: External storage removed (0x32010000+0x101C)

        // Scan status codes
        EC_ScanReady = 0x12040000+300,          // NOLINT: Standby (0x12040000+300)
        EC_ScanStarting,                        // NOLINT: Starting scan (0x12040000+301)
        EC_ScanModeling,                        // NOLINT: Scanning (0x12040000+302)
        EC_ScanStopping,                        // NOLINT: Stopping scan (0x12040000+303)
        EC_ScanStopped,                         // NOLINT: Scan finished (0x12040000+304)

        // Scan error codes
        EC_ScanMountError = 0x32040000+305,     // NOLINT: Mount error (0x32040000+305)
        EC_ScanStorageError,                    // NOLINT: Storage error (0x32040000+306)
        EC_ScanSlamError,                       // NOLINT: Mapping error (0x32040000+307)
        EC_ScanPreIDError,                      // NOLINT: Pre-project error (0x32040000+308)
        EC_ScanStorageEmpty,                    // NOLINT: Disk capacity empty (0x32040000+309)
        EC_ScanCameraError,                     // NOLINT: Camera error (0x32040000+310)
        EC_ScanRelocSuccess,                    // NOLINT: Relocation successful (0x32040000+311)
        EC_ScanRelocFailed,                     // NOLINT: Relocation failed (0x32040000+312)
        EC_ScanSlamAbort,                       // NOLINT: Algorithm aborted (0x32040000+313)
        EC_ScanStorageLow,                      // NOLINT: Insufficient disk space (0x32040000+314)
        EC_ScanMemoryLow,                       // NOLINT: Insufficient memory (0x32040000+315)
        EC_ScanLidarError,                      // NOLINT: LiDAR data abnormal (0x32040000+316)

        // Calibration error codes
        EC_CalibFailed = 0x32050000+1,          // NOLINT: Calibration failed (0x32050000+1)
        EC_CalibMagRtkError,                    // NOLINT: Magnetometer calibration RTK state error (0x32050000+2)
        EC_CalibMagLackDataError,               // NOLINT: Magnetometer calibration data acquisition abnormal (0x32050000+3)
        EC_CalibFileNotExists,                  // NOLINT: File does not exist
        EC_CalibFileNotPermitted,               // NOLINT: File operation not permitted

        // Scan warning codes
        EC_ScanMappingAbort=0x22040000+317,     // NOLINT: Mapping aborted, packet recording only (0x22040000+317)
        EC_ScanNotAllowedInUsbMass,             // NOLINT: Scan not allowed in USB mass storage mode (0x22040000+318)
        EC_ScanProjectTransferring,             // NOLINT: Scan not allowed during project transfer (0x22040000+319)
        EC_ScanPclRefineError,                  // NOLINT: PCL refine failed (0x22040000+320)
        EC_ScanPcbinDataError,                  // NOLINT: Pcbin data abnormal (will cause LAS file generation failure) (0x22040000+321)
        EC_ScanXbinDataError,                   // NOLINT: Xbin data abnormal (will cause post-processing failure) (0x22040000+322)
    };
```

## 9. Message Definition (proto)

`lixel_openapi/aiot_msgs.proto`

```protobuf
syntax = "proto3";
package openapi.aiot_msgs;
// clang-format off
message Header {
    uint32 seq = 1;   // frame sequence number
    sint64 stamp = 2; // frame timestamp
    sint64 scaler = 3; // scale factor (positive: magnify, negative: shrink, 0: disable scaling)
    string device_id = 4;            // device ID (generated by the device)
    string session_id = 5;           // session ID (generated by the request/report side)
    optional string openapi_key = 6; // API key, optional (not needed by a device with an active OpenAPI authorization; see docs)
}

message Error {
    uint32 code = 1; // error code
    string desc = 2; // descriptor
}

message Point {
    double x = 1;
    double y = 2;
    double z = 3;
}

message Quaternion {
    double x = 1;
    double y = 2;
    double z = 3;
    double w = 4;
}

message Pose {
    Point position = 1;
    Quaternion orientation = 2;
}

message PoseStamped {
    sint64 stamp = 1;
    Pose pose = 2;
}

message Application {
    enum ActionCmd {
        AC_UNKNOW = 0;                 // unknown
        AC_START = 1;                  // start
        AC_STOP = 2;                   // stop
        AC_PAUSE = 3;                  // pause
        AC_RESUME = 4;                 // resume
        AC_OPEN = 5;                   // open
        AC_CLOSE = 6;                  // close
        AC_START_FS = 7;               // enable file sharing
        AC_STOP_FS = 8;                // disable file sharing
        AC_ADD = 10;                   // add
        AC_REMOVE = 11;                // remove (delete)
        AC_UPDATE = 12;                // modify (update)
        AC_LOGIN = 13;                 // log in
        AC_LOGOUT = 14;                // log out
        AC_USB_MASS = 15;              // USB mass storage
        AC_USB_ETHER = 16;             // USB ethernet
        AC_DISK_FORMAT = 17;           // format disk
        AC_USER_RESET = 18;            // user reset (clear user data)
        AC_POWER_OFF = 20;             // power off
        AC_SYSTEM_REBOOT = 22;         // reboot
        AC_LIST_ALL_PROJECTS = 23;     // list all projects
        AC_MODIFY_PROJECT_LABELS = 24; // modify project labels
        AC_DELETE_PROJECTS = 25;       // delete projects
        AC_UDISK_FORMAT = 29;          // format external USB disk
        AC_GET_CONFIG = 34;            // get configuration
    }
}

message Modeling {
    enum ScanMode {
        SM_PCL = 0;      // point cloud mode
        SM_LCC = 1;      // LCC mode
        SM_PORTRAIT = 2; // portrait mode
    }
    enum RecordMode {
        RM_CALC = 0;        // compute only (no recording)
        RM_RECORD = 1;      // record only (no algorithm)
        RM_RECORD_CALC = 2; // record + compute
    }
    enum MountType {
        MT_HAND = 0;     // default handheld
        MT_CAR = 1;      // vehicle-mounted
        MT_UAV = 2;      // airborne (DJI)
        MT_BACKPACK = 3; // backpack
    }
    enum AssistMode {   // scan assist mode
        AM_GUIDED = 0;  // guided assist mode
        AM_VISUAL = 1;  // visual (RGB) mode
    }
}

message UdiskInfo {
    enum MountedState {
        Unknown = 0;     // not mounted
        Mounted = 1;     // mounted
        FsTypeError = 2; // filesystem type error, not exfat
        UsbIdError = 3;  // USB pid/vid verification failed
        InFormat = 4;    // formatting
    }
    MountedState state = 1; // mount state
    bool rw_status = 2;     // disk read/write status
    sint64 total = 3;       // unit: KB
    sint64 used = 4;        // unit: KB
    bool project_use = 5;   // used by the current project during recording
}

message BatteryInfo{
    enum PowerSupply {
        Battery = 0; // battery power
        DCPower = 1; // external power
    }
    PowerSupply power_type = 1;   // power type
    sint32 level = 2;             // battery level: 0~100
    float temp = 3;               // battery temperature, Celsius
    float voltage = 4;            // battery voltage
}

message SystemStatus {
    enum PowerSupply {
        Battery = 0; // battery power
        DCPower = 1; // external power
    }
    repeated sint32 cpu_loading = 1; // 0~100
    sint64 mem_total = 2;            // unit: KB
    sint64 mem_used = 3;             // unit: KB
    sint64 disk_total = 4;           // unit: KB
    sint64 disk_used = 5;            // unit: KB
    PowerSupply power_type = 6;      // power type
    sint32 battery_level = 7;        // battery level: 0~100
    bool udisk_mounted = 8;          // whether the USB disk is mounted
    sint64 udisk_total = 9;          // unit: KB
    sint64 udisk_used = 10;          // unit: KB
    bool udisk_rw_status = 11;       // USB disk read/write status
    UdiskInfo udisk = 12;            // new status, backward compatible
    BatteryInfo battery_info = 13;   // new status, backward compatible
}

// Rtk attributes
message RtkAttr {
    enum Type {
        RTK = 0;
        PPK = 1;
        DJI = 2;
    }

    enum State {
        HwDisconnected = 0; // hardware not connected
        HwConnected = 1;    // hardware connected (Ntrip not connected)
        NtripConnected = 2; // Ntrip connected (hardware connected)
    }
    // Message defining RTK bracket parameters (deprecated [20250528])
    message BracketParams {
        bool customized = 1;       // whether customized
        repeated float xyz = 2;    // offset relative to the IMU
        repeated float degree = 3; // angle relative to the IMU
    }
}

message RtkStatus {
    enum NavSatState {
        Invalid = 0;     // positioning unavailable or invalid
        SinglePoint = 1; // single-point positioning
        SBAS = 2;        // pseudorange differential or SBAS positioning
        Fixed = 4;       // RTK fixed solution
        Float = 5;       // RTK float solution
        INS = 6;         // inertial navigation positioning
        UserFixed = 7;   // user-set position (FixedPosition)
    };
    RtkAttr.Type type = 1;
    RtkAttr.State state = 2;
    NavSatState navsat_state = 3; // satellite state
    sint32 navsat_nums = 4;       // number of satellites
    bool auth_expired = 5;        // RTK authorization expired (scanning forbidden after expiry, L2PS1 only)
    string register_status = 7;   // "YES": permanent auth, "NO": unregistered, "2025-01-01": expiry date
}

/******************************************************************************
 | type | topic                                | payload
 | RPT  | lixel/application/report/heartbeat   | JSON
 * notes:
 * Used for device heartbeat broadcast (payload is a JSON string)
    {
        "DeviceSN":"A256A60000",
        "Timestamp":1697703246.500000,
        "ProtocolVersion":"3.0.0"
    }
 *****************************************************************************/

/******************************************************************************
 | type | topic                                      | payload
 | RPT  | lixel/application/report/device_status     | DeviceStatusReport
 * notes:
 * Device status info (report frequency 1Hz)
 * Possible values of modeling_state:
    EC_UnknownState = 0x12040000,       // unknown state (0x12040000)
    EC_ScanReady = 0x12040000+300,      // standby (0x12040000+300)
    EC_ScanStarting,                    // starting scan (0x12040000+301)
    EC_ScanModeling,                    // scanning (0x12040000+302)
    EC_ScanStopping,                    // stopping scan (0x12040000+303)
    EC_ScanStopped,                     // scan finished (0x12040000+304)
    EC_ScanMappingAbort=0x22040000+317, // mapping aborted, record only (0x22040000+317)
    EC_ScanNotAllowedInUsbMass,         // scanning forbidden in USB mass mode (0x22040000+318)
    EC_ScanProjectTransferring,         // scanning forbidden during project transfer (0x22040000+319)
 *****************************************************************************/
message DeviceStatusReport {
    message DeviceStatus {
        sint32 app_sessions = 1; // number of APP sessions
    }
    Header header = 1;
    uint32 modeling_state = 2; // uses the unified status code
    string device_sn = 3;      // device serial number
    string project_id = 4;     // project name
    string time_zone = 5;      // current time zone
    bool init_ready = 6;       // 0: not initialized, 1: initialized
    SystemStatus system_status = 7;
    RtkStatus rtk_status = 8;
    DeviceStatus device_status = 9;
}

/******************************************************************************
 | type | topic                                    | payload
 | REQ  | lixel/application/request/device_info    | DeviceInfoRequest
 | RSP  | lixel/application/response/device_info   | DeviceInfoResponse
 * notes:
 * Query device info
 *****************************************************************************/

message DeviceInfoRequest {
    Header header = 1;
}

message DeviceInfo {
    // Activation info
    message ActivationInfo {
        string user_name = 1;
        string uuid = 2;
        string activation_time = 3;
    }
    // Base info
    message BaseInfo {
        string version_time = 1;
        string software_version = 2;
        string system_version = 3;
        string algorithm_version = 4;
        string mcu_version = 5;
        string device_model = 6;
        string device_sn = 7;
        string device_type = 8;
        sint32 motor_spins = 9;
        string agent_id = 10;
        // Index matches the ScanMode enum values: ["PCL","LCC"]; empty string for unsupported types.
        repeated string scan_mode_list = 11;
        Modeling.ScanMode scan_mode = 12;
        repeated string assist_mode_list = 13;
        Modeling.AssistMode assist_mode = 14;
        string gui_version = 15;
        string bsp_version = 16;
        string motor_version = 17;
    }
    message CameraInfo {
        sint32 bitrate_mode = 1; // 0:6Mbps 1:24Mbps 2:36Mbps 3:48Mbps 4:96Mbps
        repeated string camera_list = 2;
        repeated sint32 camera_bitrate = 3;
    }

    message LidarInfo {
        string lidar_type = 1;    // lidar type
        string lidar_version = 2; // firmware version
        sint32 return_mode = 3;   // echo mode
        string lidar_sn = 4;      // lidar serial number
    }

    message RtkInfo {
        // Index matches the RtkAttr.Type enum values: ["RTK","PPK","DJI"]; empty string for unsupported types.
        repeated string rtk_type_list = 1;
        string version = 2;         // current firmware version
        string upgrade_version = 3; // upgradable firmware version
    }

    message StatisticInfo {
        double area = 1;
        sint32 count = 2;
        double distance = 3;
        sint32 time = 4;
        sint32 lidar_time = 5;
    }

    message WorkingStatus {
        bool is_activated = 1;    // whether activated
        bool is_mag_recalib = 2;  // whether magnetometer recalibration is needed
        bool is_rtk_working = 3;  // whether RTK is working normally
        bool is_usb_massmode = 4; // whether in USB mass mode
        bool is_use_mqttssl = 5;  // whether MQTT encryption is used
    }

    message WlanStatus {
        string ip_address = 1;   // IP address
        string mac_address = 2;  // MAC address
        string connect_ssid = 3; // current SSID
        string country_code = 4; // country code
        sint32 channel_used = 5; // current channel in use
        sint32 wifi_mode = 6;    // wifi mode (0: STA mode, 1: AP mode)
    }

    message UdiskInfo {
        bool rw_enable = 1; // external USB disk read/write enable.
    }
    // All storage-related config goes here; UdiskInfo will be deprecated!!!
    message StorageInfo {
        sint32 main_storage_type = 1; // main storage type (0: internal, 1: TF card, 2: USB)
    }

    ActivationInfo activation_info = 1;
    BaseInfo base_info = 2;
    CameraInfo camera_info = 3;
    LidarInfo lidar_info = 4;
    RtkInfo rtk_info = 5;
    StatisticInfo statistic_info = 6;
    WorkingStatus working_status = 7;
    WlanStatus wlan_status = 8;
    UdiskInfo udisk_info = 9;
    StorageInfo storage_info = 10;
}

// Cumulative data
message CumulativeInfo {
    sint32 cumulative_mileage = 1;
    sint32 cumulative_time = 2;
    sint32 cumulative_area = 3;
    sint32 cumulative_count = 4;
    sint32 battery_cycle = 5;
}

message DeviceInfoResponse {
    Header header = 1;
    DeviceInfo device_info = 2;
    CumulativeInfo cumulative_info = 3;
    Error error = 15;
}

/******************************************************************************
 | type | topic                                    | payload
 | REQ  | lixel/application/request/device_config  | DeviceConfigRequest
 | RSP  | lixel/application/response/device_config | DeviceConfigResponse
 | RPT  | lixel/application/report/device_config   | DeviceConfigReport
 * notes:
 * REQ configures device parameters; when parameters change the device reports them via RPT
 *****************************************************************************/
message DeviceConfigRequest {
    enum CommandType {
        CT_CONFIG = 0;            // default (configure the device)
        CT_GET_SYSTEM_CONFIG = 3; // query the system configuration
    }
    message TimeConfig {
        sint64 time_secs = 1; // timestamp (second precision)
        string time_zone = 2; // time zone (e.g. "Asia/Shanghai")
    }
    message MainStorageConfig {
        sint32 storage_type = 1; // 0: internal storage, 1: TF card, 2: USB Disk
    }
    message SystemConfig {
        // Power-on auto start: the device starts up by itself when power is applied.
        // Set: 0: default, 1: enable. Takes effect at the next power-on; any other value is an error.
        // Query (CT_GET_SYSTEM_CONFIG): 0: the device will not start by itself at the next power-on,
        //   1: it will. A device that does not support it leaves the field out of the response or answers with an error.
        optional sint32 auto_startup = 4;
    }
    Header header = 1;
    optional TimeConfig time_config = 4;
    optional MainStorageConfig main_storage_config = 8;
    optional SystemConfig system_config = 10;
    CommandType command_type = 15;
}

message DeviceConfigResponse {
    Header header = 1;
    oneof config {
        // WHEN command_type: CT_GET_SYSTEM_CONFIG (currently only auto_startup is returned)
        DeviceConfigRequest.SystemConfig system_config = 4;
    }
    // Possible error codes: EC_RequestSuccess, EC_RequestError, EC_ProtoError
    Error error = 15;
}

/******************************************************************************
 | type | topic                                       | payload
 | REQ  | lixel/application/request/device_control    | DeviceControlRequest
 | RSP  | lixel/application/response/device_control   | DeviceControlResponse
 * notes:
 * Device control request
 * Supported ActionCmd:
 * AC_USB_MASS,AC_USB_ETHER,AC_DISK_FORMAT,AC_POWER_OFF,AC_SYSTEM_REBOOT
 * Possible DeviceControlResponse error codes:
 * EC_RequestSuccess,EC_RequestError,EC_ProtoError
 *****************************************************************************/
message DeviceControlRequest {
    Header header = 1;
    Application.ActionCmd action = 2;
}

message DeviceControlResponse {
    Header header = 1;
    Application.ActionCmd action = 2;
    Error error = 15;
}

/******************************************************************************
 | type | topic                                    | payload
 | REQ  | lixel/application/request/modeling       | ModelingRequest
 | RSP  | lixel/application/response/modeling      | ModelingResponse
 | RPT  | lixel/application/report/modeling        | ModelingReport
 * notes:
 * Scan control & scan status report
 * Possible ModelingResponse error codes:
 * EC_RequestSuccess,EC_RequestError,EC_ProtoError
 *****************************************************************************/
message ModelingRequest {
    Header header = 1;
    Application.ActionCmd action = 2; // supports AC_START/AC_STOP
    string project_name = 3;          // custom project name
    Modeling.RecordMode record_mode = 4;
    Modeling.ScanMode scan_mode = 5;
    Modeling.MountType mount_type = 6;
    string pre_project_id = 7; // preceding project ID (continued-scan feature in later versions)
    Modeling.AssistMode assist_mode = 8; // scan assist mode
}

message ModelingResponse {
    Header header = 1;
    Application.ActionCmd action = 2;
    Error error = 15;
}

message ModelingReport {
    message ScanStatus {
        float move_distance = 1; // movement distance
        float move_speed = 2;    // movement speed
        sint64 scan_time = 3;    // scan time (unit: seconds)
    }
    Header header = 1;
    sint32 pgo_progress = 2; // data processing progress at scan end (0~100)
    ScanStatus scan_status = 3;
}

/******************************************************************************
 | type | topic                                         | payload
 | REQ  | lixel/application/request/modeling_status     | ModelingStatusRequest
 | RSP  | lixel/application/response/modeling_status    | ModelingStatusResponse
 * notes:
 * Scan status request
 *****************************************************************************/
message ModelingStatusRequest {
    Header header = 1;
}

message ModelingStatusResponse {
    Header header = 1;
    string project_id = 2;         // project ID
    string poses_url = 3;          // pose data
    string control_points_url = 4; // control point data
    string measure_points_url = 5; // measure point data
    string project_name = 6;       // project directory name
    Error error = 15;
}

/******************************************************************************
 | type | topic                                | payload
 | RPT  | lixel/application/report/lio_pose    | LioPoseReport
 * notes:
 * Realtime pose report
 *****************************************************************************/
message LioPoseReport {
    Header header = 1;
    PoseStamped pose = 2;
    float distance = 3;      // distance (unit: m)
    float pose_accuracy = 4; // not used yet
}

/******************************************************************************
 | type | topic                               | payload
 | RPT  | lixel/application/report/lio_pcl    | MqttCompressMsg
 * notes:
 * Realtime intensity point cloud or true-color point cloud report
 *****************************************************************************/
message LioPclReport {
    message Point {
        sint64 x = 1;    // val = raw value * header.scaler
        sint64 y = 2;    // val = raw value * header.scaler
        sint64 z = 3;    // val = raw value * header.scaler
        uint32 rgbi = 4; // R+G+B+Intensity
    }
    Header header = 1;
    repeated Point points = 2; // point cloud data
}

message MqttCompressMsg {
    enum CompressionType {
        CompressionLz4 = 0;
        CompressionZstd = 1;
    }
    Header header = 1;
    CompressionType compression = 2;// compression type
    uint32 compressed_size = 3;     // size before compression (serialized LioPclReport size)
    bytes compressed_data = 4;      // compressed data (compressed serialized LioPclReport)
}

/******************************************************************************
 | type | topic                                       | payload
 | REQ  | lixel/application/request/control_point     | ControlPointRequest
 | RSP  | lixel/application/response/control_point    | ControlPointResponse
 | RPT  | lixel/application/report/control_point      | ControlPointReport
 * notes:
 * Control point operations
 * Possible ControlPointResponse error codes:
 * EC_RequestSuccess,EC_RequestError,EC_ProtoError
 *****************************************************************************/
message ControlPointRequest {
    Header header = 1;
    Application.ActionCmd action = 2;   // supports only: AC_ADD,AC_REMOVE,AC_UPDATE
    sint32 id = 3;                      // control point ID
    sint32 type = 4;                    // control point type (0: device, 1: centering pole, 100: legacy)
    string label = 5;                   // control point label
    sint32 height = 6;                  // base point height (unit: mm)
}

message ControlPointResponse {
    Header header = 1;
    Application.ActionCmd action = 2;   // supports only: AC_ADD,AC_REMOVE,AC_UPDATE
    sint32 id = 3;                      // control point ID
    sint32 type = 4;                    // control point type (0: device, 1: centering pole, 100: legacy)
    string label = 5;                   // control point label
    sint32 height = 6;                  // base point height (unit: mm)
    Error error = 15;
}

// Report control point update (reported to the APP when marking manually via a button)
message ControlPointReport {
    Header header = 1;
    sint32 id = 2;     // sequence number (auto-increment)
    sint32 type = 3;   // control point type (0: device, 1: centering pole, 100: legacy)
    string label = 4;  // control point label
    sint32 height = 5; // base point height (unit: mm)
}

/******************************************************************************
 | type | topic                                           | payload
 | REQ  | lixel/application/request/measure_point         | MeasurePointRequest
 | RSP  | lixel/application/response/measure_point        | MeasurePointResponse
 * notes:
 * Measure point operations
 * Possible MeasurePointResponse error codes:
 * EC_RequestSuccess,EC_RequestError,EC_ProtoError
 *****************************************************************************/
message MeasurePointRequest {
    Header header = 1;
    Application.ActionCmd action = 2; // supports only: AC_ADD,AC_REMOVE
    optional sint32 id = 3;
    optional string label = 4;
}

message MeasurePointResponse {
    Header header = 1;
    Application.ActionCmd action = 2; // supports only: AC_ADD,AC_REMOVE
    sint32 id = 3;
    optional string label = 4;
    Error error = 15;
}

/**
 * topic: lixel/application/request/project_list
 * topic: lixel/application/response/project_list
 * notes: Project file operations
 */
/******************************************************************************
 | type | topic                                           | payload
 | REQ  | lixel/application/request/project_list          | ProjectListRequest
 | RSP  | lixel/application/response/project_list         | ProjectListResponse
 * notes:
 * Project list request
 * Possible ProjectListResponse error codes:
 * EC_RequestSuccess,EC_RequestError,EC_ProtoError
 *****************************************************************************/
message ProjectListRequest {
    Header header = 1;
    // supports only: AC_LIST_ALL_PROJECTS,AC_MODIFY_PROJECT_LABELS,AC_DELETE_PROJECTS
    Application.ActionCmd action = 2;
    optional string id = 3;
    optional string tag_name = 4;
    repeated string id_list = 5; // used to delete multiple projects at once
}

message ProjectInfo {
    string id = 1; // scan project ID
    string project_name = 2;
    sint64 project_create_time = 3;
    string poses_url = 4;
    string control_points_url = 5;
    string measure_points_url = 6;
    string preview_photo_url = 7; // preview image url, empty if none
    float move_distance = 8;      // movement distance, unit: m
    sint64 scan_time = 9;         // scan time, unit: s
    bool gps_working = 10;
    string potree_url = 11; // reserved Potree point cloud, empty if none
    string xbin_url = 12;   // xbin
    Modeling.ScanMode scan_mode = 13;
    bool udisk = 14;          // project on external storage
    uint64 project_size = 15; // project size, unit: KB
    string project_tree = 16; // project directory, stored as JSON
}

message ProjectListResponse {
    Header header = 1;
    Application.ActionCmd action = 2;
    optional string id = 3;
    repeated ProjectInfo project_list = 4;
    Error error = 15;
}

/******************************************************************************
 | type | topic                                              | payload
 | REQ  | lixel/application/request/get_ntrip_profile        | GetNtripProfileRequest
 | RSP  | lixel/application/response/get_ntrip_profile       | GetNtripProfileResponse
 * notes:
 * Get ntrip profile
 *****************************************************************************/
message NtripAttr {
    enum CorsType {
        CUSTOM = 0;  // custom CORS
        QIANXUN = 1; // Qianxun CORS
        ZHONGYI = 2; // China Mobile CORS
    }
    enum CoordinateFrame {
        UNKNOWN = 0; // unknown coordinate frame
        ITRF2008 = 1;
        WGS84 = 2;
        CGCS2000 = 3;
    }
}

message GetNtripProfileRequest {
    Header header = 1;
}

message GetNtripProfileResponse {
    Header header = 1;
    NtripAttr.CorsType cors = 2;         // CORS type
    NtripAttr.CoordinateFrame frame = 3; // coordinate frame
    string server = 4;                   // server address
    sint32 port = 5;                     // port number
    string mount_point = 6;              // mount point
    string username = 7;                 // username
    string password = 8;                 // password
    Error error = 15;
}

/******************************************************************************
 | type | topic                                              | payload
 | REQ  | lixel/application/request/set_ntrip_profile        | SetNtripProfileRequest
 | RSP  | lixel/application/response/set_ntrip_profile       | SetNtripProfileResponse
 * notes:
 * Set ntrip profile
 * Possible SetNtripProfileResponse error codes:
 * EC_NtripLoginSuccess,EC_NtripLogoutSuccess,EC_NtripLogoutFailed,
 * EC_NtripDisConnected,EC_NtripNetworkError,EC_NtripAuthError
 *****************************************************************************/
message SetNtripProfileRequest {
    Header header = 1;
    Application.ActionCmd action = 2;    // AC_LOGIN/AC_LOGOUT
    NtripAttr.CorsType cors = 3;         // CORS type
    NtripAttr.CoordinateFrame frame = 4; // coordinate frame
    string server = 5;                   // server address
    sint32 port = 6;                     // port number
    string mount_point = 7;              // mount point
    string username = 8;                 // username
    string password = 9;                 // password
}

message SetNtripProfileResponse {
    Header header = 1;
    Application.ActionCmd action = 2;
    Error error = 15;
}

/******************************************************************************
 | type | topic                                            | payload
 | REQ  | lixel/application/request/get_rtk_advance       | GetRtkAdvanceRequest
 | RSP  | lixel/application/response/get_rtk_advance      | GetRtkAdvanceResponse
 * notes:
 * Get RTK advanced config
 * Possible GetRtkAdvanceResponse error codes:
 * EC_RequestSuccess,EC_RequestError,EC_ProtoError
 * Supported satellite systems: "GPS","BDS","GLO","GAL","QZSS","IRNSS"
 *****************************************************************************/
message GetRtkAdvanceRequest {
    Header header = 1;
}

message GetRtkAdvanceResponse {
    Header header = 1;
    optional RtkAttr.Type rtk_type = 2;     // RTK type
    repeated string satellite_system = 3;   // satellite systems
    Error error = 15;
}

/******************************************************************************
 | type | topic                                            | payload
 | REQ  | lixel/application/request/set_rtk_advance       | SetRtkAdvanceRequest
 | RSP  | lixel/application/response/set_rtk_advance      | SetRtkAdvanceResponse
 * notes:
 * Set RTK advanced config
 * Possible SetRtkAdvanceResponse error codes:
 * EC_RequestSuccess,EC_RequestError,EC_ProtoError
 * Supported satellite systems: "GPS","BDS","GLO","GAL","QZSS","IRNSS"
 *****************************************************************************/
message SetRtkAdvanceRequest {
    Header header = 1;
    optional RtkAttr.Type rtk_type = 2;     // RTK type
    repeated string satellite_system = 3;   // satellite systems
    optional string rtk_register_code = 7;  // register code (L2PS1 model only)
    optional sint32 rtk_control_mode = 8;   // control mode (0: default, 1: passthrough, L2PS1 model only)
}

message SetRtkAdvanceResponse {
    Header header = 1;
    Error error = 15;
}

/******************************************************************************
 | type | topic                                       | payload
 | RPT  | lixel/application/report/system_error       | SystemErrorReport
 * notes:
 * System error code report
 *****************************************************************************/
message SystemErrorReport {
    Header header = 1;
    Error error = 15;
}

/******************************************************************************
 | type | topic                                          | payload
 | REQ  | lixel/application/request/openapi_license      | OpenapiLicenseRequest
 | RSP  | lixel/application/response/openapi_license     | OpenapiLicenseResponse
 * notes:
 * Query the OpenAPI authorization state of the device (no OpenAPI key needed)
 * This SDK sends action AC_GET_CONFIG only; an action the device does not
 * support returns EC_RequestError
 * Only devices whose heartbeat Features contains "openapi_license" reply
 * info is present only when action is AC_GET_CONFIG
 * state and state_text values:
 *   none    Not authorized
 *   active  Authorized
 *   expired Expired
 * Possible OpenapiLicenseResponse error codes:
 * EC_RequestSuccess,EC_RequestError,EC_ProtoError
 * error.desc is a fixed English string:
 *   EC_RequestSuccess success
 *   EC_ProtoError     parse error
 *   EC_RequestError   unsupported action
 *****************************************************************************/
message OpenapiLicenseRequest {
    Header header = 1;
    Application.ActionCmd action = 2; // AC_GET_CONFIG
    string license = 3;               // not used by this SDK, leave empty
}
message OpenapiLicenseInfo {
    reserved 2, 3;
    bool licensed = 1;         // an authorization record exists (expired ones included)
    string device_sn = 4;      // serial number of the device the authorization is bound to
    string code = 5;           // authorization code bound to this device
    sint64 granted_min = 6;    // total granted minutes, -1 for a permanent authorization
    sint64 used_min = 7;       // total used minutes
    sint64 remaining_min = 8;  // remaining minutes, -1 for a permanent authorization
    string state = 9;          // none, active, expired
    string state_text = 10;    // state text in English
}
message OpenapiLicenseResponse {
    Header header = 1;                // session_id is the same as in the request
    Application.ActionCmd action = 2; // the action of the request
    OpenapiLicenseInfo info = 3;
    Error error = 15;
}
// clang-format on
```
