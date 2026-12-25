# Lixel OpenAPI — C++ client

The C++ way to talk to a Lixel device over its OpenAPI. The Python way (example scripts,
reusable client library) is in [../python](../python/README.md), the OpenAPI-XPanel GUI is in
[../xpanel](../xpanel/README.md); the repository overview is in [../README.md](../README.md).
Both use the **same MQTT topics and the same protobuf definition**
([`../proto/openapi/aiot_msgs.proto`](../proto/openapi/aiot_msgs.proto)).

> 中文版见 [README.zh-CN.md](README.zh-CN.md)。

## Status
**Released: 2.1.0, Linux only.** The client library and the 18 command line examples are implemented:
connect over MQTT or MQTTS, request/response, subscriptions, JSON conversion, point cloud
decoding and the scan flow. There is no `install` or CMake package export yet: use it with
`add_subdirectory` (see below).

What has been verified, and what has not. The table below is the record made for 1.1.x, with one
addition for 2.0.0: the tests against an L3. For 2.0.0 the build and the full `ctest` run
(including `broker_integration` and `examples_e2e`, which now also cover devices that need no key)
have also been repeated; the AddressSanitizer run and the L2Pro test have not. For 2.0.1 the build
and the full `ctest` run (99 tests, CMake 3.22.1, GCC 11.4.0, including `broker_integration` and
`examples_e2e`) pass. The power-on auto start of `device_config` is covered by the device wire
bytes test (`Codec.PowerOnAutoStartMatchesTheDeviceWireFormat`) and by `examples_e2e`.
2.1.0 changes no C++ code: the headers, sources, examples and tests are the same as in 2.0.1, and only the version
number in `CMakeLists.txt` differs. For 2.1.0 the build and the full `ctest` run (99 tests, CMake 3.22.1, GCC 11.4.0,
including `broker_integration` and `examples_e2e`) were repeated and pass.

| Verified | How |
|----------|-----|
| Library logic, 91 cases | unit tests with a fake transport, including a stress test, also run under AddressSanitizer |
| MQTT layer, plain and TLS | tests against a throw-away Mosquitto broker |
| The 18 examples | end-to-end tests against a fake device played by the Python client side, plain and TLS, including exit codes and Ctrl-C |
| A real device | one Lixel L2Pro: read-only examples, a full scan during which 42 point cloud frames were decoded without error, and an interrupted scan |
| TLS against a real device (2.0.0) | one Lixel L3 on port 8883, with the `device_info` example: without `--ca-file`, and with `--ca-file certs/lixel_mqtts_ca.crt` but without `--no-verify-hostname`, the handshake is refused; with `--ca-file certs/lixel_mqtts_ca.crt --no-verify-hostname` and with `--insecure` it succeeds; the server certificate or the system CA bundle as `--ca-file` is refused |
| Read-only examples over MQTTS on a real device (2.0.0) | the same L3, which holds no OpenAPI authorization (`state` `none`), with `--ca-file certs/lixel_mqtts_ca.crt --no-verify-hostname`. Without `--key`: `openapi_license` answered with success; `device_info`, `modeling_status`, `project_list`, `get_ntrip_profile` and `get_rtk_advance` were refused with `EC_ProtoError` (`openapi auth error`) and exit status 3; `heartbeat` and `device_status` received reports during 8 s; `system_error` and `lio_pose` subscribed without error and received no message during 8 s, with the device in standby. The subscriptions were run without `--key` only. With a valid OpenAPI Key, the request/response examples: `device_info`, `project_list`, `get_ntrip_profile`, `get_rtk_advance` and `openapi_license` answered with success; `modeling_status` answered `EC_RequestError` (`not scanning`), as the device was in standby |

> The key-based part of this table is a historical 1.x migration-compatibility test, not the recommended flow for a new V2.x integration.

| Not verified | |
|--------------|---|
| Examples that change the device (`device_control`, `device_config`, `modeling`, `set_ntrip_profile`, `set_rtk_advance`, `control_point`, `measure_point`) over MQTTS on a real device | not run |
| `lio_pcl` over MQTTS on a real device | not run |
| A device with an active OpenAPI authorization | not tested |
| `--ca-file` with `--no-verify-hostname` against a K2 device | not tested |
| Other device models, Windows, macOS, ThreadSanitizer | not available during development |

## Requirements (Linux)

| Item | Version | Note |
|------|---------|------|
| CMake | 3.16 or newer | tested with 3.22.1 |
| C++ compiler | C++14 | tested with GCC 11.4 |
| `git`, network access | | needed at configure time to fetch the pinned dependencies below |
| OpenSSL development files | | `libssl-dev` |
| lz4 development files | 1.9 or newer | `liblz4-dev`, found through `pkg-config` |
| GoogleTest | | optional, version 1.14.0 is fetched when the system one is missing |

Pinned dependencies fetched by CMake:

| Dependency | Version | Why this version |
|------------|---------|------------------|
| protobuf | v21.12 (3.21.12) | generated code and runtime must be the same release |
| paho.mqtt.c | v1.3.13 | the release the device side builds against |

## Build and test

```bash
cmake -S cpp -B cpp/build
cmake --build cpp/build -j
ctest --test-dir cpp/build --output-on-failure
```

The tests that need a broker (`broker_integration`) start a throw-away Mosquitto on free
ports of `127.0.0.1` and need `mosquitto`, `mosquitto_passwd` and `openssl`; without them that
test is not registered. No key or password is stored in the repository: the certificate and the
account are generated for each run.

The first configure builds protobuf from source. A clean build took 47 s with 20 parallel jobs on
the tested machine (Ubuntu 22.04).

### Options

| Option | Values | Default | Meaning |
|--------|--------|---------|---------|
| `LIXEL_OPENAPI_PROTOBUF_PROVIDER` | `AUTO`, `SYSTEM`, `FETCH` | `AUTO` | `AUTO` uses the system protobuf when it is 3.21.0 or newer, otherwise builds the pinned release. `SYSTEM` always uses the system one; below 3.21.12 a warning is printed, and below 3.15 the experimental proto3 `optional` switch is added automatically. `FETCH` always builds the pinned release |
| `LIXEL_OPENAPI_PAHO_PROVIDER` | `FETCH`, `SYSTEM` | `FETCH` | `SYSTEM` uses `libpaho-mqtt-dev`; its version differs from the one the device builds against and is not tested |
| `LIXEL_OPENAPI_SANITIZER` | empty, `address`, `thread`, `undefined` | empty | sanitizer for this project's own targets |
| `LIXEL_OPENAPI_BUILD_TESTS` | `ON`, `OFF` | `ON` when this is the top-level project | build the tests |
| `LIXEL_OPENAPI_BUILD_EXAMPLES` | `ON`, `OFF` | `ON` when this is the top-level project | build the 18 examples |
| `LIXEL_E2E_PYTHON` | path | empty | a Python with `paho-mqtt`, `protobuf`, `grpcio-tools` and `lz4` (`pip install -r python/requirements.txt lz4`); when set, the `examples_e2e` test is registered. It generates the Python message module on its first run |

Ubuntu 22.04 ships protobuf 3.12.4. It can build this project with
`-DLIXEL_OPENAPI_PROTOBUF_PROVIDER=SYSTEM`, which was verified, but `AUTO` builds the pinned
release instead.

## Use the library

Add it to your CMake project (nothing else is needed; protobuf and paho are fetched by this
directory's CMake):

```cmake
set(LIXEL_OPENAPI_BUILD_TESTS OFF)
set(LIXEL_OPENAPI_BUILD_EXAMPLES OFF)
add_subdirectory(path/to/Lixel_OpenAPI/cpp lixel)
target_link_libraries(my_app PRIVATE LixelOpenApi::lixel_openapi)
```

Connect, send a request, read the answer:

```cpp
#include "lixel/openapi/client.h"
#include "openapi/aiot_msgs.pb.h"

lixel::openapi::ClientOptions options;
options.transport.host = "192.168.55.1";
// options.openapi_key = "<your legacy key>";  // only while migrating an existing 1.x program
lixel::openapi::Client client(options);
if (!client.Connect().ok()) return 1;

openapi::aiot_msgs::DeviceInfoRequest request;
openapi::aiot_msgs::DeviceInfoResponse response;
lixel::openapi::Result r = client.Request("lixel/application/request/device_info", request,
                                          "lixel/application/response/device_info", &response);
// r.ok(): answered with a success code. Errc::DeviceError: the device answered with an error
// code (r.device_code, r.desc), `response` is filled. Errc::RequestTimeout: no answer.
```

| Header | What it gives you |
|--------|-------------------|
| `client.h` | `Client`: `Connect`, `Request`, `Publish`, `Subscribe`, `SubscribeMessage`, `RemoveSubscription` |
| `scan.h` | `RunScan`: start a scan, wait until the device scans, stop it, wait for standby |
| `pointcloud.h` | `DecodePointCloud`: the `lio_pcl` payload to scaled points |
| `codec.h` | message by name, protobuf to and from JSON |
| `catalog.h` | the table of 18 interfaces and their 33 topics |
| `codes.h`, `result.h` | device status codes, `Result` and `Errc` |

How it differs from the Python client, on purpose:

- A response is matched to its request by `header.seq`, which the device copies into the answer.
  The Python client takes the first message on the response topic.
- JSON conversion is strict: a misspelled field or enum name is an error. The Python codec drops
  it silently.
- MQTTS verifies the server certificate by default; see [TLS certificate checks](#tls-certificate-checks).
  The Python client never verifies.
- The `report/device_config` topic that the Python catalog lists is not used: the device has no such
  topic.
- Calling `Request` from inside a subscription handler returns `Errc::CalledFromCallback` instead
  of blocking.

Limits to know:

- Several `Client` objects in one process share one worker thread of the MQTT library, which wakes
  once a second: opening a second connection takes about two seconds (measured: 2.10 s).
  A process with one `Client`, like every example, is not affected.
- A `Request` that is waiting cannot be cancelled; it ends within `request_timeout`.
- Zstd compressed point clouds are reported as `Errc::Unsupported`. A negative `header.scaler` too.

### TLS certificate checks

Two checks can be made on the certificate that the device presents on its MQTTS port:

| Check | Passes when | Field in `TransportOptions` |
|-------|-------------|-----------------------------|
| CA check | the certificate was issued by a CA in `ca_file` | `verify_server` |
| Name check | `host` is a DNS or IP entry of the certificate's subjectAltName, or, when the subjectAltName has no DNS entry, its common name | `verify_hostname` |

| `verify_server` | `verify_hostname` | Examples | Checks made |
|-----------------|-------------------|----------|-------------|
| `true` | `true` (default) | `--ca-file <ca.crt>` | both |
| `true` | `false` | `--ca-file <ca.crt> --no-verify-hostname` | CA check only |
| `false` | ignored | `--insecure` | none: encrypted, but anybody on the network can pose as the device and read the MQTT account, the OpenAPI Key and the data |

- `ca_file` must hold the CA certificate that issued the device certificate. The device
  certificate itself does not work as `ca_file`.
- `verify_hostname = false` with an empty `ca_file`: `Connect` returns `Errc::InvalidArgument` and
  does not connect. An empty `ca_file` means the system store, which would accept any certificate
  from a public CA. The same holds for a `ca_file` that is a bundle of public CAs (such as
  `/etc/ssl/certs/ca-certificates.crt`): do not use one with `verify_hostname = false`.
- `verify_hostname` has no effect when `use_tls` or `verify_server` is false.
- The examples refuse TLS options that would be ignored and exit with status 2: `--insecure`
  without `--tls`; `--ca-file` without `--tls` or together with `--insecure`;
  `--no-verify-hostname` without `--tls`, without `--ca-file`, or together with `--insecure`.

**K2 and L3.** The K2 and the L3 present the same MQTTS certificate (subject `CN=server`). It is
issued by a CA whose certificate is in this repository:
[`certs/lixel_mqtts_ca.crt`](../certs/lixel_mqtts_ca.crt).

| CA certificate | |
|----------------|---|
| Subject and issuer | `CN=ca` |
| Valid | 2025-08-20 to 2125-07-27 |
| SHA-256 fingerprint | `D8:CC:A6:CB:FF:C2:4E:95:FC:16:A4:50:66:15:DC:7B:21:8D:C0:BA:9D:4F:48:A8:83:02:CF:C7:9B:D7:AD:54` |

Check the fingerprint with `openssl x509 -in certs/lixel_mqtts_ca.crt -noout -fingerprint -sha256`.

The device certificate has no subjectAltName, so the name check fails for every IP address,
`192.168.55.1` included, and the default setting cannot connect. Use the CA check only (run from
the repository root):

```bash
./cpp/build/examples/device_info --tls --port 8883 --username <user> --password <password> \
    --ca-file certs/lixel_mqtts_ca.crt --no-verify-hostname
```

The CA check confirms that the device presents a certificate issued by this CA. It does not
identify a particular device.

## Examples

`examples/` has one program for each script in `python/example/usage/`, with the same name and
options. Build them with the library (`-DLIXEL_OPENAPI_BUILD_EXAMPLES=ON`, on by default) and find
them in `cpp/build/examples/`.

```bash
./cpp/build/examples/heartbeat --seconds 5
./cpp/build/examples/device_info
./cpp/build/examples/modeling --project demo --watch 8
./cpp/build/examples/lio_pcl --seconds 20                       # while the device scans
./cpp/build/examples/device_info --key <your legacy key>        # existing 1.x migration only
```

Common options: `--host` (default `192.168.55.1`), `--port`, `--tls`, `--username`, `--password`,
`--key` (existing 1.x migrations only; leave empty for V2.x), `--timeout`, and for TLS
`--ca-file`, `--no-verify-hostname` and `--insecure` (not in the Python scripts; see
[TLS certificate checks](#tls-certificate-checks)).
`--help` lists the rest. Exit status: 0 success, 1 could not connect or no answer, 2 bad option
(`modeling`: the device was not in standby), 3 the device answered with an error code (the answer is
printed anyway), 130 interrupted. `modeling` has more exit codes, listed in its source header.

The 18 examples: `control_point`, `device_config`, `device_control`, `device_info`,
`device_status`, `get_ntrip_profile`, `get_rtk_advance`, `heartbeat`, `lio_pcl`, `lio_pose`,
`measure_point`, `modeling`, `modeling_status`, `openapi_license`, `project_list`,
`set_ntrip_profile`, `set_rtk_advance`, `system_error`. `device_control`, `device_config`, `set_ntrip_profile`,
`set_rtk_advance`, `control_point` and `measure_point` change the device; `device_control` can power
it off or format the disk.

## Tests

| Program | Cases | What it covers |
|---------|------:|----------------|
| `test_smoke` | 7 | build pipeline, wire format against the Python client |
| `test_catalog_codec` | 16 | interface table, JSON conversion, status codes |
| `test_codec_standalone` | 2 | finding messages by name in a program that includes no generated header |
| `test_client`, `test_client_stress` | 27, 2 | request/response, subscriptions, reconnect, thread safety |
| `test_pointcloud` | 16 | frames made by the Python side, damaged and random input |
| `test_scan` | 24 | the scan flow against a scripted device |
| `test_broker` (as `broker_integration`) | 31 | the MQTT layer against Mosquitto, plain and TLS, including a listener with a K2-like certificate |
| `tests/e2e/run_examples.py` (as `examples_e2e`) | 61 | the 18 examples against a fake device |
| `catalog_drift` | 1 | the C++ table equals the Python catalog (`tools/catalog_tool.py check`) |
| `ca_certificate` | 1 | `certs/lixel_mqtts_ca.crt` holds no private key and has the subject, validity and fingerprint shown above (`tests/check_ca_certificate.sh`) |

## Layout

```
cpp/
├── CMakeLists.txt
├── cmake/                     # dependency resolution, proto generation, sanitizers
├── include/lixel/openapi/     # public headers (namespace lixel::openapi)
├── src/
├── examples/                  # the 18 command line examples and their shared helpers
├── tools/catalog_tool.py      # generates and checks the interface table
└── tests/                     # GoogleTest tests; broker/ and e2e/ hold the scripts that need a broker
```

The C++ sources of the protobuf messages are generated at build time into the build directory.
They are never checked in, because they depend on the protobuf release they are built with.
