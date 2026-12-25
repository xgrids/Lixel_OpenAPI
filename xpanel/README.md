# OpenAPI-XPanel

OpenAPI-XPanel is the graphical control panel for the Lixel OpenAPI: publish requests to a
device and subscribe to its reports interactively. **Linux only** (Ubuntu 20.04 / 22.04 /
24.04, x86_64). It uses the Python client library in [../python](../python/README.md) as a
package dependency. The repository overview is in [../README.md](../README.md).

> English README. 中文版见 [README.zh-CN.md](README.zh-CN.md)。

**All commands on this page are run from the repository root**, so every path starts with
`xpanel/`.

## Features

- Publish panel: topic and message-type drop-downs, JSON templates, one-click publish
- Subscribe panel: topic and wildcard subscriptions, received-message list with a detail view
- 3D view (second tab): live LIO point cloud, voxel-deduplicated accumulated map, trajectory and
  device pose axes, with a "Clear map" button. It only subscribes and never publishes
- Legacy OpenAPI Key field for existing 1.x migrations
- MQTT / MQTTS (TLS) connection to the device
- English / Chinese UI, switchable at runtime via **Settings → Language**
- One-file executable packaging via Nuitka

## Supported systems and runtime requirements

| Item | Requirement |
|------|-------------|
| OS | Ubuntu 20.04, 22.04 or 24.04 (x86_64) |
| Libraries | `libxcb-cursor0` (needed by Qt 6.5+ for the X11 platform plugin) and the Qt runtime libraries listed below |
| Display | A graphical session (X11 or Wayland). Over an ssh login without one the program cannot start, see "Graphical session" below |
| Graphics | For the 3D view, a working **OpenGL 2.0 or newer** driver (Mesa or the vendor driver; Mesa software rendering is enough). Without one, the 3D tab shows the reason instead of the scene and the rest of the program works as before, see "OpenGL and the 3D view" below |

```bash
sudo apt install libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0 libxcb-randr0 \
    libxkbcommon0 libxkbcommon-x11-0 libglib2.0-0 libgl1 libegl1 libfontconfig1 libdbus-1-3 \
    libgssapi-krb5-2
```

The executable is built on Ubuntu 20.04 (glibc 2.31), so it also runs on the newer releases; the
highest glibc symbol it uses is `GLIBC_2.29`. It was started with `--self-test` on clean
`ubuntu:20.04`, `ubuntu:22.04` and `ubuntu:24.04` images with the command above, with
`QT_QPA_PLATFORM=offscreen` and on a virtual X display (xvfb). On a desktop installation most of
these packages are already present, and `apt` skips them. Without `libxcb-cursor0` the X11 platform
plugin does not load and the program exits with code 134; `QT_QPA_PLATFORM=offscreen` still works.

### Graphical session

OpenAPI-XPanel is a desktop program and needs a graphical session (`DISPLAY` or `WAYLAND_DISPLAY` set).
When you log in over ssh without X forwarding, it prints

```
qt.qpa.xcb: could not connect to display
qt.qpa.plugin: From 6.5.0, xcb-cursor0 or libxcb-cursor0 is needed to load the Qt xcb platform plugin.
```

and exits with code 134. The first line is the cause: there is no display. The second line is a
general hint that Qt prints whenever the platform plugin fails to load, so installing
`libxcb-cursor0` does not help here. Start the program from the desktop or through a remote
desktop / X forwarding session. Only `--self-test` with `QT_QPA_PLATFORM=offscreen` works without a display.

### OpenGL and the 3D view

The 3D view needs OpenGL 2.0 or newer (desktop OpenGL, not OpenGL ES). Before the 3D scene is
created, OpenAPI-XPanel creates a short-lived OpenGL context to find out whether that works. When it
does not, the 3D tab shows "3D view is not available: <reason>" instead of the scene, the status
bar shows the same text at startup and whenever you open the tab, and the **Control** tab and
everything else keep working. The status line of the 3D tab keeps counting the received frames.
The reasons are:

| Reason shown | Cause |
|--------------|-------|
| the Qt platform "offscreen" cannot host an OpenGL widget | `QT_QPA_PLATFORM=offscreen` or `minimal` is set |
| Qt cannot create an OpenGL context (no usable GLX or EGL driver) | No OpenGL driver (for example the X server has no GLX and no EGL driver is installed), or `QT_XCB_GL_INTEGRATION=none` |
| Qt cannot activate its OpenGL context | The driver created a context that cannot be used |
| only OpenGL ES is available, the 3D view needs desktop OpenGL 2.0 or newer | Qt runs on OpenGL ES |
| OpenGL 1.4 was found, the 3D view needs OpenGL 2.0 or newer | The driver offers OpenGL below 2.0 (the version is shown) |
| `ImportError: ...` or similar | PyOpenGL or its libraries (`libgl1`, `libegl1`) cannot be loaded |

Qt uses GLX on an X server that has the GLX extension and EGL otherwise (and always on Wayland).
OpenAPI-XPanel asks the OpenGL library which of the two holds Qt's context and configures PyOpenGL
for it, so the point cloud is drawn in both cases. A `PYOPENGL_PLATFORM` value that you set yourself is never changed.
Mesa software rendering (llvmpipe) is enough for the 3D view: a replay of about 8 frames/s with 2000 to
3000 points per frame and a 20 thousand point map used 22% to 57% of one CPU core on Ubuntu 20.04,
22.04 and 24.04 under a virtual display. The refresh time of a map close to the 2 million point
limit under software rendering was not measured; it will be slower.

## Run from source

Running from source needs Python 3 with its venv and pip modules, which Ubuntu ships as separate packages:

```bash
sudo apt install python3 python3-venv python3-pip
```

`xpanel/build-venv.sh` checks for them and prints this command when they are missing; it also removes
a half-made `xpanel/venv` that an earlier failed run left behind.

```bash
# Create xpanel/venv, install the packages of requirements.txt (PySide6==6.6.3.1, numpy,
# pyqtgraph, PyOpenGL, lz4) and the client library (pip install -e python) within the version
# limits of requirements.txt and constraints.txt, and generate the protobuf module
./xpanel/build-venv.sh

# Run OpenAPI-XPanel (English UI by default; use --lang zh for Chinese)
source xpanel/venv/bin/activate
python xpanel/main.py
```

Running from source needs Python 3.8 to 3.12 (the range PySide6 6.6.3.1 supports) and the
packages above. The dependencies have upper bounds: [requirements.txt](requirements.txt) for
numpy, pyqtgraph, PyOpenGL and lz4, [constraints.txt](constraints.txt) for the client library's
protobuf, paho-mqtt and grpcio-tools (see "Dependency versions" below).

Command-line arguments of `xpanel/main.py`:

| Argument | Description |
|----------|-------------|
| `--lang zh` | Start with the Chinese UI (default: English) |
| `--self-test` | Hidden check option: build the main window, print one `XPANEL_SELF_TEST_OK ...` line, exit with code 0 without showing a window. The line ends with `protobuf=<implementation>` (`upb` is the C implementation) and `gl_modules=ok` when the OpenGL modules of the 3D view import. Used to check a packaged executable on a new system, together with `QT_QPA_PLATFORM=offscreen` |

protobuf runs its C implementation (upb) by default. If it causes trouble on a system, start the
program (also the packaged executable) with the pure Python implementation by setting the variable
**before** the start, because protobuf reads it when it is first imported:

```bash
PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION=python ./OpenAPI-XPanel
PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION=python python xpanel/main.py
```

`--self-test` then prints `protobuf=python`.

## Connecting to a device

The connection bar is prefilled with device address `192.168.55.1` and the MQTT port. V2.x supports only three models:

- **Lixel L2Pro:** MQTT.
- **Lixel L3 and Lixel K2:** MQTTS with credentials provided by XGRIDS.

Current documentation covers wired connections only; see section 2.1 of the [developer guide](../docs/lixel_openapi_developer_guide_en.md#21-connection-parameters). The OpenAPI Key field is only for migrating an existing 1.x program; leave it empty for a new V2.x integration.

## 3D view

The second tab, **3D View**, draws what the device reports on `lixel/application/report/lio_pcl`
(the point cloud, wrapped in an LZ4-compressed `MqttCompressMsg`) and
`lixel/application/report/lio_pose` (the device pose). Connect first, then press **Start
receiving**; it subscribes to the two topics and does not send any request. Start and stop
scanning with the Publish panel on the first tab.

| What you see | Meaning |
|--------------|---------|
| Intensity-colored points | The latest point cloud frame |
| Height-colored points | The accumulated map: one point per voxel, the first point that fell into the voxel |
| Yellow line | Device trajectory (a point is recorded about every 0.05 m) |
| Red / green / blue axes | Device pose (x / y / z); the larger axes at the origin mark the world frame |

Buttons: **Clear map** (clears the map and the trajectory), **Fit view**, **Follow device**
(keeps the camera centered on the device). Drag to rotate, scroll to zoom, middle-drag or
Ctrl-drag to pan. **Voxel size** (default 0.10 m) and **Max points** (default 2,000,000) set the
map; changing either one clears the map (the trajectory is kept). When the map reaches the limit, new points are no
longer added, the status line says so, and the map continues after you clear it or raise the limit.
Notes:

- Decoding runs on a separate thread. The 3D view and the Subscribe panel can listen to the same
  topic: unsubscribing in the Subscribe panel does not stop the 3D view.
- The point cloud in a `lio_pcl` frame is in the world frame as reported by the device. A negative
  `scaler` and Zstd-compressed frames are not decoded; they are counted in the status line.
- The default values come from recordings of a handheld scanner: indoors, the map holds about
  66 thousand points at 0.05 m, 22 thousand at 0.10 m and 7 thousand at 0.20 m; on a 21 minute
  outdoor recording about 500 m across it holds 12.8 million, 6.8 million and 2.8 million points.
  2 million points redraw in about 36 ms on a discrete GPU (integrated graphics were not
  measured), so a long outdoor scan at 0.10 m reaches the limit after a few minutes. With software
  rendering and a small map the CPU load is given in "OpenGL and the 3D view" above.
- If the status line reports "No data", check the connection and that a scan is running. After a
  connection loss, connect again and press **Start receiving** again.

Tests (standard `unittest`; the replay cases run only when `XPANEL_LIO_REPLAY` points to a
recorded `pcl_raw.bin`, a sequence of `<dI` timestamp/length headers, each followed by one
`MqttCompressMsg` payload):

```bash
xpanel/venv/bin/python -m unittest discover -s xpanel/tests -t xpanel -v
XPANEL_LIO_REPLAY=<path>/pcl_raw.bin xpanel/venv/bin/python -m unittest discover -s xpanel/tests -t xpanel -v
```

The scene itself can only be drawn on a real display, because the Qt `offscreen` platform has no
OpenGL widgets: `xpanel/tests/render_check.py` replays a recording into the 3D view and saves a
screenshot.

## Building the executable

```bash
./xpanel/build.sh V2.1.0       # version is optional, defaults to V0.0.0
# Output: xpanel/dist/OpenAPI-XPanel, plus LICENSE.txt and THIRD-PARTY-NOTICES.txt next to it
```

`build.sh` pins the Python dependencies listed in [requirements-build.txt](requirements-build.txt) to exact versions. The numpy, pyqtgraph, PyOpenGL and lz4 versions also match `THIRD-PARTY-NOTICES.txt`.

The executable embeds the current build time, and the base image and APT packages are not pinned by content digest. Builds made at different times are therefore not guaranteed to be byte-for-byte identical. Release builds should use a clean image rebuilt from the current Dockerfile.

`build.sh` needs Docker and network access (if `archive.ubuntu.com` is not reachable from your network,
set `XPANEL_APT_MIRROR`, for example `XPANEL_APT_MIRROR=<your apt mirror>/ubuntu ./xpanel/build.sh V2.1.0`;
the variable is used only when the image is built). It builds inside the image
`xpanel-build-focal:latest` (Ubuntu 20.04, system Python 3.8, Nuitka, PySide6 6.6.3.1), and
builds that image from [Dockerfile](Dockerfile) when it does not exist. It works on a staging
copy of `xpanel/`, `python/`, `proto/` and `LICENSE.txt`: the version and build time are written
into the copy of `openapi_xpanel/_build_info.py`, and the protobuf module is generated inside the
container, so no source file in the checkout is changed.

To check the result on a clean system:

```bash
QT_QPA_PLATFORM=offscreen xpanel/dist/OpenAPI-XPanel --self-test
```

## Dependency versions

The dependencies of a source installation have upper bounds, set to the next release series after
the newest versions that passed the unit tests, `--self-test` and the 3D view on Ubuntu 20.04
(Python 3.8), 22.04 (3.10) and 24.04 (3.12): numpy `<2`, pyqtgraph `<0.15`, PyOpenGL `<4.1`,
lz4 `<5` ([requirements.txt](requirements.txt)), and for the client library protobuf `<8`,
paho-mqtt `<3` and grpcio-tools `<2` ([constraints.txt](constraints.txt), applied by
`build-venv.sh` only; the dependency metadata of the client library in `python/pyproject.toml` is
unchanged). A newer release can be tried by changing the bound; run the unit tests and
`--self-test` afterwards.

## Why PySide6 6.6.3.1

PySide6 is pinned to `6.6.3.1` in [requirements.txt](requirements.txt). It is the last release
that supports Python 3.8, the system Python of Ubuntu 20.04, and its Linux wheels need
glibc 2.28 or newer. Later releases require Python 3.9 or newer.

## Localization

Source strings are written in English and wrapped with `tr()`. The Chinese translation lives
in `xpanel/openapi_xpanel/i18n/openapi_zh.ts` and is compiled to `.qm`. The interface
descriptions shown in the Publish panel come from `python/example/core/api_catalog.py`, so their
text in the `.ts` file must match it character by character. Edit the `.ts` by hand, because
`lupdate` rewrites the whole file, then compile it:

```bash
bash xpanel/openapi_xpanel/i18n/build_i18n.sh release   # compile .ts -> .qm
```

`build_i18n.sh` needs the system Qt tools `lrelease` (and `lupdate` for the `update` command).

## Directory structure

```
xpanel/
├── main.py                  # Entry point
├── openapi_xpanel/          # XPanel package (internal, not a public API)
│   ├── _build_info.py       # APP_VERSION / APP_BUILD_TIME, stamped by build.sh in its staging copy
│   ├── gui/                 # Control / publish / subscribe / 3D view panels
│   ├── viewer/              # 3D view: decoding, voxel map, pipeline (no Qt) and the OpenGL scene
│   └── i18n/                # Translations (.ts / .qm) + build_i18n.sh
├── assets/                  # Application icon (icon.ico / icon.png)
├── fonts.conf               # Font configuration, packaged with the executable
├── tests/                   # Unit tests and the render check of the 3D view
├── requirements.txt         # PySide6==6.6.3.1, numpy, pyqtgraph, PyOpenGL, lz4 (with upper bounds)
├── constraints.txt          # Upper bounds for the client library's dependencies (build-venv.sh)
├── requirements-build.txt   # Exact versions of the packaged executable (build.sh)
├── Dockerfile               # Build image (Ubuntu 20.04)
├── build.sh                 # Nuitka packaging in Docker
├── build-venv.sh            # Create the local development environment
└── THIRD-PARTY-NOTICES.txt  # Notices shipped with the executable
```

The release package contains `OpenAPI-XPanel`, `LICENSE.txt` and `THIRD-PARTY-NOTICES.txt`;
`build.sh` fails if either of the two text files is missing.

## License

Copyright © XGRIDS. All rights reserved. <https://www.xgrids.com/>
