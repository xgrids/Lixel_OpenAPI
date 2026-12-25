# OpenAPI interface examples

Each script demonstrates how to call one interface and can be run directly, for
reference during secondary development. All are based on
`example.core.OpenApiClient` and do not depend on GUI / Qt.

## How to run

```bash
# From the project root, after activating the virtual environment in which `pip install -e python` was run
cd python/example/usage
python device_info.py --host 192.168.55.1 --port 1883
```

`--key` exists only to migrate an existing 1.x program. A new V2.x integration activates the device's OpenAPI license and sends no key. If the license is missing or exhausted, contact XGRIDS instead of using a legacy key as a fallback.

Common connection parameters (available to all scripts):

| Parameter | Description | Default |
|------|------|--------|
| `--host` | device address | 192.168.55.1 |
| `--port` | MQTT port | 1883 |
| `--tls` | use MQTTS(TLS) | off |
| `--username` | MQTT username | empty |
| `--password` | MQTT password | empty |
| `--key` | Legacy OpenAPI Key; existing 1.x migrations only | empty |
| `--timeout` | connect and request timeout (seconds, greater than 0) | 10 |

### Common exit statuses

| Exit status | Meaning |
|-------------|---------|
| `0` | Success |
| `1` | Connection failed, no response, or connection lost |
| `2` | Invalid option or value; nothing is sent |
| `3` | Device returned an error code; response is still printed |
| `130` | Interrupted with Ctrl-C |

Subscription scripts use `0`, `1`, `2` and `130`. `modeling.py` adds the codes listed below.

### Extra parameters of `modeling.py`:

| Parameter | Description | Default |
|------|------|--------|
| `--project` | project name | demo_project |
| `--watch` | seconds to watch scan reports once the device is scanning | 5 |
| `--start-timeout` | max seconds to wait for the device to start scanning | 90 |
| `--stop-timeout` | max seconds to wait for the device to return to standby | 180 |

### Exit statuses of `modeling.py`

| Exit status | Meaning |
|-------------|---------|
| `0` | Success |
| `1` | Connection failed, or start/stop wait timed out |
| `2` | Device was not in standby, or an option was invalid |
| `3` | Device rejected `AC_START` |
| `4` | No response to `AC_START` or `AC_STOP` |
| `5` | Connection was lost before a request could be sent |
| `130` | Interrupted with Ctrl-C; `AC_STOP` is still sent |

The script follows device states instead of sleeping for a fixed duration. `--start-timeout` and `--stop-timeout` set its wait limits.

## Script overview

### Status monitoring (subscribe to reports)
- `heartbeat.py` -- device heartbeat (JSON payload, device discovery)
- `device_status.py` -- device status (1Hz)
- `lio_pose.py` -- real-time pose
- `lio_pcl.py` -- real-time point cloud (decompress + secondary decode, requires `pip install lz4 zstandard`)
- `system_error.py` -- system errors

### Device management (request-response)
- `device_info.py` -- query device info
- `device_config.py` -- configure device time/storage; set or query the power-on auto start (`--auto-startup 1|0|get`)
- `device_control.py` -- device control (USB drive/Ethernet/power off/reboot, etc.)
- `openapi_license.py` -- query the OpenAPI authorization state and remaining minutes

### Scan mapping
- `modeling.py` -- start/stop scanning + subscribe to status. It waits for the device to be in standby, starts the scan, waits until the device is really scanning, watches the reports, stops the scan and waits for standby again
- `modeling_status.py` -- query scan output URLs

### Point management
- `control_point.py` -- add/remove/update control points
- `measure_point.py` -- add/remove measure points

### Project management
- `project_list.py` -- list/relabel/delete projects

### RTK / Ntrip
- `get_ntrip_profile.py` / `set_ntrip_profile.py` -- Ntrip(CORS) configuration
- `get_rtk_advance.py` / `set_rtk_advance.py` -- RTK advanced configuration
