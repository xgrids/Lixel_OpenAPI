# OpenAPI-XPanel

OpenAPI-XPanel 是 Lixel OpenAPI 的图形化控制面板：交互式地向设备发布请求、订阅设备上报。
**仅支持 Linux**（Ubuntu 20.04 / 22.04 / 24.04，x86_64）。它把 [../python](../python/README.zh-CN.md)
里的 Python 客户端库作为包依赖使用。仓库总览见 [../README.zh-CN.md](../README.zh-CN.md)。

> 中文 README。English version: [README.md](README.md)。

**本页所有命令都在仓库根目录执行**，所以每条路径都以 `xpanel/` 开头。

## 功能特性

- 发布面板：主题与消息类型下拉框、JSON 模板、一键发布
- 订阅面板：主题与通配符订阅、已收消息列表及详情查看
- 3D 视图（第二个标签页）：实时 LIO 点云、按体素去重的累积地图、轨迹和设备位姿坐标轴，带「清空地图」按钮。
  它只订阅，不发布任何请求
- 连接栏保留旧版 OpenAPI Key 输入框，仅用于已有 1.x 程序迁移
- 支持 MQTT / MQTTS (TLS) 连接设备
- 中英文界面，运行时可通过 **设置 → 语言** 切换
- 通过 Nuitka 打包为单文件可执行程序

## 支持的系统与运行要求

| 项目 | 要求 |
|------|------|
| 操作系统 | Ubuntu 20.04、22.04 或 24.04（x86_64） |
| 系统库 | `libxcb-cursor0`（Qt 6.5+ 的 X11 平台插件需要它）以及下面列出的 Qt 运行库 |
| 显示 | 需要图形会话（X11 或 Wayland）。通过 ssh 登录且没有图形会话时程序无法启动，见下面的“图形会话” |
| 图形 | 3D 视图需要可用的 **OpenGL 2.0 或更高版本** 驱动（Mesa 或厂商驱动；Mesa 软件渲染就够用）。不满足时，3D 标签页显示原因而不显示场景，程序其余功能照常，见下面的“OpenGL 与 3D 视图” |

```bash
sudo apt install libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0 libxcb-randr0 \
    libxkbcommon0 libxkbcommon-x11-0 libglib2.0-0 libgl1 libegl1 libfontconfig1 libdbus-1-3 \
    libgssapi-krb5-2
```

可执行程序在 Ubuntu 20.04（glibc 2.31）上构建，所以也能在更新的版本上运行；它用到的最高 glibc 符号是
`GLIBC_2.29`。已在干净的 `ubuntu:20.04`、`ubuntu:22.04`、`ubuntu:24.04` 镜像上装好上面的软件包后，用
`--self-test` 分别在 `QT_QPA_PLATFORM=offscreen` 和虚拟 X 显示（xvfb）下运行通过。桌面版系统里大部分软件包已经
安装，`apt` 会跳过它们。缺少 `libxcb-cursor0` 时 X11 平台插件无法加载，程序以退出码 134 退出；
`QT_QPA_PLATFORM=offscreen` 仍可运行。

### 图形会话

OpenAPI-XPanel 是桌面程序，需要图形会话（设置了 `DISPLAY` 或 `WAYLAND_DISPLAY`）。通过 ssh 登录且没有
X 转发时，程序会打印

```
qt.qpa.xcb: could not connect to display
qt.qpa.plugin: From 6.5.0, xcb-cursor0 or libxcb-cursor0 is needed to load the Qt xcb platform plugin.
```

并以退出码 134 退出。第一行才是原因：没有显示。第二行是 Qt 在平台插件加载失败时一律会打印的通用提示，
这里安装 `libxcb-cursor0` 没有用。请在桌面里启动程序，或通过远程桌面 / X 转发会话启动。只有在
`QT_QPA_PLATFORM=offscreen` 下运行 `--self-test` 才不需要显示。

### OpenGL 与 3D 视图

3D 视图需要 OpenGL 2.0 或更高版本（桌面 OpenGL，不是 OpenGL ES）。创建 3D 场景之前，OpenAPI-XPanel 会先建一个
短暂的 OpenGL 上下文，判断它能不能用。不能用时，3D 标签页显示“3D 视图不可用：<原因>”而不是场景，状态栏在
启动时以及每次切到该标签页时显示同样的文字，**控制**标签页和其余功能照常可用。3D 标签页下方的状态行仍会统计收到的帧。
可能显示的原因：

| 显示的原因 | 成因 |
|------------|------|
| Qt 平台“offscreen”无法承载 OpenGL 控件 | 设置了 `QT_QPA_PLATFORM=offscreen` 或 `minimal` |
| Qt 无法创建 OpenGL 上下文（没有可用的 GLX 或 EGL 驱动） | 没有 OpenGL 驱动（例如 X 服务器没有 GLX、又没装 EGL 驱动），或设置了 `QT_XCB_GL_INTEGRATION=none` |
| Qt 无法激活其 OpenGL 上下文 | 驱动建出的上下文不能使用 |
| 只有 OpenGL ES 可用，3D 视图需要桌面版 OpenGL 2.0 或更高版本 | Qt 跑在 OpenGL ES 上 |
| 检测到 OpenGL 1.4，3D 视图需要 OpenGL 2.0 或更高版本 | 驱动提供的 OpenGL 低于 2.0（会显示实际版本） |
| `ImportError: ...` 之类 | PyOpenGL 或它依赖的库（`libgl1`、`libegl1`）无法加载 |

X 服务器带 GLX 扩展时 Qt 用 GLX，否则用 EGL（Wayland 下一律用 EGL）。OpenAPI-XPanel 会向 OpenGL 库查询当前
Qt 上下文属于哪一种，并按它配置 PyOpenGL，所以两种情况下都能画出点云。你自己设置的 `PYOPENGL_PLATFORM` 不会被改动。
Mesa 软件渲染（llvmpipe）足够用于 3D 视图：在虚拟显示器上，回放约 8 帧/秒、每帧 2000 到 3000 点、地图约 2 万点时，
Ubuntu 20.04、22.04、24.04 上进程占用一个 CPU 核的 22% 到 57%。软件渲染下接近 200 万点上限的地图的刷新耗时没有
测过，会更慢。

## 从源码运行

从源码运行需要带 venv 和 pip 模块的 Python 3，Ubuntu 把它们拆成单独的软件包：

```bash
sudo apt install python3 python3-venv python3-pip
```

缺少它们时，`xpanel/build-venv.sh` 会检查出来并打印这条命令；之前失败的运行留下的半成品 `xpanel/venv`，它也会删除。

```bash
# 创建 xpanel/venv，在 requirements.txt 与 constraints.txt 的版本范围内安装 requirements.txt 里的包
# （PySide6==6.6.3.1、numpy、pyqtgraph、PyOpenGL、lz4）与客户端库（pip install -e python），
# 并生成 protobuf 模块
./xpanel/build-venv.sh

# 运行 OpenAPI-XPanel（默认英文界面；使用 --lang zh 切换为中文）
source xpanel/venv/bin/activate
python xpanel/main.py
```

从源码运行需要 Python 3.8 到 3.12（PySide6 6.6.3.1 支持的范围），以及上面列出的
软件包。依赖有上限：numpy、pyqtgraph、PyOpenGL、lz4 的上限在 [requirements.txt](requirements.txt)，客户端库的
protobuf、paho-mqtt、grpcio-tools 的上限在 [constraints.txt](constraints.txt)（见下面的“依赖版本”）。

`xpanel/main.py` 的命令行参数：

| 参数 | 说明 |
|------|------|
| `--lang zh` | 以中文界面启动（默认英文） |
| `--self-test` | 隐藏的检查参数：构造主窗口，打印一行 `XPANEL_SELF_TEST_OK ...`，不显示窗口，以退出码 0 退出。该行末尾是 `protobuf=<实现类型>`（`upb` 表示 C 实现）和 `gl_modules=ok`（3D 视图的 OpenGL 模块能导入时）。配合 `QT_QPA_PLATFORM=offscreen` 用来在新系统上检查打包出的可执行程序 |

protobuf 默认运行它的 C 实现（upb）。如果它在某个系统上出问题，可以改用纯 Python 实现启动程序（打包好的可执行程序同样适用），
方法是在程序**启动之前**设置环境变量，因为 protobuf 在首次导入时才读取它：

```bash
PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION=python ./OpenAPI-XPanel
PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION=python python xpanel/main.py
```

这时 `--self-test` 会打印 `protobuf=python`。

## 连接设备

连接栏预填设备地址 `192.168.55.1` 和 MQTT 端口。V2.x 仅支持三款机型：

- **Lixel L2Pro：** 使用 MQTT。
- **Lixel L3、Lixel K2：** 使用 MQTTS，并填写 XGRIDS 提供的用户名和密码。

当前文档只说明有线连接，完整参数见[开发者指南](../docs/lixel_openapi_developer_guide_zh.md#21-连接参数)。OpenAPI Key 输入框仅供已有 1.x 程序迁移，V2.x 新项目留空。

## 3D 视图

第二个标签页 **3D 视图** 绘制设备在 `lixel/application/report/lio_pcl`（点云，包在 LZ4 压缩的
`MqttCompressMsg` 里）和 `lixel/application/report/lio_pose`（设备位姿）上报的内容。先连接设备，再点
**开始接收**；它订阅这两个主题，不发送任何请求。开始和停止扫描仍用第一个标签页里的发布面板。

| 看到的内容 | 含义 |
|------------|------|
| 按强度着色的点 | 最新一帧点云 |
| 按高度着色的点 | 累积地图：每个体素一个点，取最先落入该体素的点 |
| 黄色折线 | 设备轨迹（约每 0.05 m 记一个点） |
| 红 / 绿 / 蓝坐标轴 | 设备位姿（x / y / z）；原点处较大的坐标轴表示世界系 |

按钮：**清空地图**（清空地图和轨迹）、**适配视图**、**跟随设备**（相机中心跟着设备走）。拖动旋转，滚轮缩放，
中键拖动或 Ctrl+左键拖动平移。**体素大小**（默认 0.10 m）和 **点数上限**（默认 2,000,000）决定地图；修改任一项
都会清空地图（轨迹保留）。地图达到上限后不再新增点，状态行会提示；清空地图或调大上限后继续累积。
说明：

- 解码在单独的线程里进行。3D 视图和订阅面板可以监听同一个主题：在订阅面板里取消订阅不会让 3D 视图断流。
- `lio_pcl` 帧里的点云是设备上报的世界系坐标。负的 `scaler` 和 Zstd 压缩帧不解码，会计入状态行的丢弃数。
- 默认值来自手持扫描仪的录制数据：室内录制里，地图在 0.05 m 时约 6.6 万点，0.10 m 时约 2.2 万点，0.20 m 时约
  0.7 万点；21 分钟、范围约 500 m 的室外录制里，三档分别是 1280 万、680 万、280 万点。200 万点在独立显卡上重绘约
  36 ms（集成显卡未测），所以 0.10 m 下长时间室外扫描几分钟就会触顶。软件渲染、小地图时的 CPU 占用见上面的
  “OpenGL 与 3D 视图”。
- 状态行提示"无数据"时，请检查连接和扫描是否在进行。连接中断后需要重新连接，并再次点 **开始接收**。

测试（标准库 `unittest`；只有 `XPANEL_LIO_REPLAY` 指向录制的 `pcl_raw.bin` 时才运行回放用例。该文件是一串
`<dI` 格式的时间戳/长度头，每个头后面跟一条 `MqttCompressMsg` 数据）：

```bash
xpanel/venv/bin/python -m unittest discover -s xpanel/tests -t xpanel -v
XPANEL_LIO_REPLAY=<路径>/pcl_raw.bin xpanel/venv/bin/python -m unittest discover -s xpanel/tests -t xpanel -v
```

场景本身只能在真实显示器上绘制，因为 Qt 的 `offscreen` 平台没有 OpenGL 控件：`xpanel/tests/render_check.py`
会把录制数据回放进 3D 视图并保存截图。

## 构建可执行程序

```bash
./xpanel/build.sh V2.1.0       # 版本号可选，默认 V0.0.0
# 产出：xpanel/dist/OpenAPI-XPanel，同目录还有 LICENSE.txt 和 THIRD-PARTY-NOTICES.txt
```

`build.sh` 会把 [requirements-build.txt](requirements-build.txt) 中列出的 Python 依赖固定到精确版本；numpy、pyqtgraph、PyOpenGL、lz4 的版本还与 `THIRD-PARTY-NOTICES.txt` 对齐。

构建产物包含当前构建时间，而且基础镜像与 APT 软件包没有固定到内容摘要，因此不同时间构建的可执行程序不保证逐字节一致。发布构建应使用按当前 Dockerfile 重建的干净镜像。

`build.sh` 需要 Docker 和网络（如果你的网络访问不到 `archive.ubuntu.com`，设置 `XPANEL_APT_MIRROR`，
例如 `XPANEL_APT_MIRROR=<你的 apt 镜像地址>/ubuntu ./xpanel/build.sh V2.1.0`；该变量只在构建镜像时使用）。它在镜像 `xpanel-build-focal:latest`（Ubuntu 20.04、系统自带
Python 3.8、Nuitka、PySide6 6.6.3.1）中构建，镜像不存在时按 [Dockerfile](Dockerfile) 自动构建。
脚本处理的是 `xpanel/`、`python/`、`proto/` 和 `LICENSE.txt` 的暂存副本：版本号和构建时间写进副本里的
`openapi_xpanel/_build_info.py`，protobuf 模块在容器内生成，所以检出目录里的源文件不会被改动。

在干净的系统上检查产物：

```bash
QT_QPA_PLATFORM=offscreen xpanel/dist/OpenAPI-XPanel --self-test
```

## 依赖版本

从源码安装时，依赖有上限，取已验证的最新版本之后的下一个发布系列。这些版本在 Ubuntu 20.04（Python 3.8）、
22.04（3.10）、24.04（3.12）上通过了单元测试、`--self-test` 和 3D 视图：numpy `<2`、pyqtgraph `<0.15`、
PyOpenGL `<4.1`、lz4 `<5`（[requirements.txt](requirements.txt)）；客户端库的 protobuf `<8`、paho-mqtt `<3`、
grpcio-tools `<2`（[constraints.txt](constraints.txt)，只由 `build-venv.sh` 使用，`python/pyproject.toml` 里客户端库
的依赖声明不变）。想试更新的版本，可以改上限，然后运行单元测试和 `--self-test`。

## 为什么锁定 PySide6 6.6.3.1

[requirements.txt](requirements.txt) 把 PySide6 锁定为 `6.6.3.1`。它是最后一个支持 Python 3.8
（Ubuntu 20.04 的系统 Python）的版本，其 Linux wheel 要求 glibc 2.28 或更新。之后的版本要求
Python 3.9 或更新。

## 本地化

源文本以英文编写并用 `tr()` 包裹。中文翻译位于 `xpanel/openapi_xpanel/i18n/openapi_zh.ts`，
编译为 `.qm`。发布面板里显示的接口说明来自 `python/example/core/api_catalog.py`，所以 `.ts`
里对应的原文必须与它逐字一致。请手工编辑 `.ts`（`lupdate` 会重排整个文件），然后编译：

```bash
bash xpanel/openapi_xpanel/i18n/build_i18n.sh release   # 编译 .ts -> .qm
```

`build_i18n.sh` 需要系统的 Qt 工具 `lrelease`（`update` 命令还需要 `lupdate`）。

## 目录结构

```
xpanel/
├── main.py                  # 入口
├── openapi_xpanel/          # XPanel 包（内部使用，不是公开 API）
│   ├── _build_info.py       # APP_VERSION / APP_BUILD_TIME，由 build.sh 写入暂存副本
│   ├── gui/                 # 控制 / 发布 / 订阅 / 3D 视图面板
│   ├── viewer/              # 3D 视图：解码、体素地图、处理管线（不依赖 Qt）和 OpenGL 场景
│   └── i18n/                # 翻译文件（.ts / .qm）+ build_i18n.sh
├── assets/                  # 应用图标（icon.ico / icon.png）
├── fonts.conf               # 字体配置，随可执行程序一起打包
├── tests/                   # 单元测试和 3D 视图的渲染检查
├── requirements.txt         # PySide6==6.6.3.1、numpy、pyqtgraph、PyOpenGL、lz4（带上限）
├── constraints.txt          # 客户端库依赖的上限（build-venv.sh 使用）
├── requirements-build.txt   # 打包出的可执行程序所用的精确版本（build.sh 使用）
├── Dockerfile               # 构建镜像（Ubuntu 20.04）
├── build.sh                 # 在 Docker 里用 Nuitka 打包
├── build-venv.sh            # 创建本地开发环境
└── THIRD-PARTY-NOTICES.txt  # 随可执行程序发布的第三方声明
```

发布包包含 `OpenAPI-XPanel`、`LICENSE.txt` 和 `THIRD-PARTY-NOTICES.txt`；这两个文本文件缺任何一个，
`build.sh` 都会失败。

## 版权

Copyright © XGRIDS. All rights reserved. <https://www.xgrids.com/>
