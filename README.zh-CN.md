# Lixel OpenAPI

基于 Lixel 设备 OpenAPI 进行二次开发所需的全部内容。OpenAPI 通过 MQTT 传输 protobuf 消息，
可以用 **Python** 或 **C++** 使用。

> 中文 README。English version: [README.md](README.md)。

```
Lixel_OpenAPI/
├── python/     Python：示例脚本与可复用客户端库
├── xpanel/     OpenAPI-XPanel 图形界面（仅 Linux）
├── cpp/        C++：   客户端库与 18 个示例
├── proto/      共用：  两种方式都使用的 protobuf 定义
├── certs/      共用：  设备的 CA 证书，用于 TLS 校验
└── docs/       共用：  开发者指南与协议参考
```

## 选择你的语言

| | **[Python](python/README.zh-CN.md)** | **[C++](cpp/README.zh-CN.md)** |
|---|---|---|
| 提供内容 | 18 个示例脚本、可复用客户端库 | 客户端库，以及同样的 18 个示例（命令行程序） |
| 平台 | Linux | Linux |
| 状态 | 已发布：2.1.0 | 已发布：2.1.0（验证情况见其 README） |
| 从这里开始 | [python/README.zh-CN.md](python/README.zh-CN.md) | [cpp/README.zh-CN.md](cpp/README.zh-CN.md) |

两种方式使用同一套 MQTT 主题和同一份 protobuf 定义
（[`proto/openapi/aiot_msgs.proto`](proto/openapi/aiot_msgs.proto)），协议参考里描述的内容对两者都适用。

图形化控制面板 **OpenAPI-XPanel** 位于 [`xpanel/`](xpanel/README.zh-CN.md)。它运行在
Ubuntu 20.04 / 22.04 / 24.04（x86_64）上，并把 Python 客户端库作为包依赖使用。
它需要的系统库（`libxcb-cursor0` 和其他 Qt 运行库）列在 [`xpanel/README.zh-CN.md`](xpanel/README.zh-CN.md) 中。

## 文档（共用）

- [`docs/lixel_openapi_developer_guide_en.md`](docs/lixel_openapi_developer_guide_en.md) —— 开发者指南（英文）
- [`docs/lixel_openapi_developer_guide_zh.md`](docs/lixel_openapi_developer_guide_zh.md) —— 开发者指南（中文）
- [`docs/lixel_openapi_protocol_reference_en.md`](docs/lixel_openapi_protocol_reference_en.md) —— 协议参考（英文）
- [`docs/lixel_openapi_protocol_reference_zh.md`](docs/lixel_openapi_protocol_reference_zh.md) —— 协议参考（中文）

## 支持机型与连接范围

从 2.0.0 起，本 SDK 仅支持 **Lixel L3、Lixel K2、Lixel L2Pro**。V2.x 文档只说明有线连接；其他机型以及 Wi-Fi、蓝牙配网不属于 V2.x 的支持范围，旧版集成请查阅对应的 1.x 文档。

## 2.1.0 的变化
**OpenAPI-XPanel 新增 3D 视图。** 新标签页显示实时点云（`lixel/application/report/lio_pcl`）、累积地图、轨迹和设备位姿（`lixel/application/report/lio_pose`）。

该页面只订阅，不发布；开始和停止扫描仍在「控制」页的「发布」面板操作。画面需要桌面版 OpenGL 2.0 或更高版本；不满足时页面显示原因，XPanel 其他功能仍可使用。详见 [xpanel/README.zh-CN.md](xpanel/README.zh-CN.md)。

**protobuf：默认使用 upb。** Python 客户端不再强制使用 protobuf 的纯 Python 实现，默认改用自带的 upb 实现。

如需回退，请在进程启动前设置 `PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION=python`；protobuf 会在首次导入时读取该变量。打包后的 XPanel 同样支持。`OpenAPI-XPanel --self-test` 会输出 `protobuf=upb` 或 `protobuf=python`。详见开发者指南 3.1 节（[English](docs/lixel_openapi_developer_guide_en.md)、[中文](docs/lixel_openapi_developer_guide_zh.md)）。

**Python 示例采用与 C++ 示例一致的退出码约定。**

| 退出码 | 含义 |
|--------|------|
| `0` | 成功 |
| `1` | 连接失败、没有响应或连接中断 |
| `2` | 选项或取值错误；不会向设备发送请求 |
| `3` | 设备返回错误码；仍会打印响应 |
| `130` | 被 Ctrl-C 中断 |

`modeling.py` 还有附加退出码，见其文件头和 [python/example/usage/README.md](python/example/usage/README.md)。

与 2.0.x 相比：

- 设备返回错误码时，退出码由 `0` 改为 `3`。
- 连接失败时打印一行原因并以 `1` 退出，不再以 Python 回溯结束。
- 不存在的动作或枚举名会在发送前以 `2` 拒绝。
- `--timeout` 同时限制连接和请求等待时间。

**协议参考里关于 RTSP 和 HTTP 访问的说法已更正**（[English](docs/lixel_openapi_protocol_reference_en.md)、[中文](docs/lixel_openapi_protocol_reference_zh.md)）：

- **RTSP：** 并发路数因机型而异。Lixel L2Pro 为 1 路；Lixel K2 最多 3 路且每个相机只保留一个客户端；Lixel L3 全设备最多 3 个连接。客户端发送 `DESCRIBE` 时即被登记。
- **HTTP：** U 盘工程使用 `/udisk/`，Lixel L3 的 TF 卡工程使用 `/sdcard/`；协议参考同时说明客户端应采用哪个主机地址。

**公开客户端库 API 与 2.0.x 保持源码兼容。** Python `example.core` 接口不变，C++ 头文件、源码、示例和测试除版本号外与 2.0.1 相同。

运行时行为并非完全相同：protobuf 默认改用 upb，Python 示例脚本也采用上面的退出码。直接调用客户端库的程序通常不需要修改源码；显式依赖纯 Python protobuf 的程序需要设置环境变量，调用示例脚本的自动化程序则必须核对退出码迁移说明。

## 2.0.1 的变化

`device_config` 请求可以设置和查询 Lixel K2、Lixel L2Pro 和 Lixel L3 的上电自启动：用
`system_config.auto_startup` 设置，用 `command_type` = `CT_GET_SYSTEM_CONFIG` 读取（协议参考 3.4 节：
[English](docs/lixel_openapi_protocol_reference_en.md)、[中文](docs/lixel_openapi_protocol_reference_zh.md)）。
Python 和 C++ 的 `device_config` 示例用 `--auto-startup 1|0|get` 两种都能做。这次只增加字段：不用新字段的
请求编码和以前一样，为 2.0.0 编写的程序无需修改。设备线上字节的单元测试和对假设备的端到端测试均已通过
（见 [cpp/README.zh-CN.md](cpp/README.zh-CN.md)）。

## 2.0.0 的变化

已获得有效 OpenAPI 授权的支持机型接受不带 OpenAPI Key 的请求。新的 2.x 集成保持 `openapi_key` 为空。

该字段只为已有 1.x 程序迁移保留。授权缺失或用完时，不要把旧 Key 当作替代方案，请联系 XGRIDS 开通或续期。线格式没有变化（`Header.openapi_key` 仍是第 6 号字段）。

支持的设备可以用 `openapi_license` 查询授权状态和剩余录制分钟（开发指南 4.2 节）。

授权由 XGRIDS 授予，本 SDK 不能授予授权。详见开发指南 2.2 节
（[English](docs/lixel_openapi_developer_guide_en.md)、[中文](docs/lixel_openapi_developer_guide_zh.md)）。

从 2.0.0 起，Python 客户端与 OpenAPI-XPanel 只支持 Linux：Windows 构建脚本已删除，
OpenAPI-XPanel 移到了 `xpanel/`，其 Qt 绑定只用 PySide6。

C++ 客户端可以只按 CA 校验设备证书、不校验主机名（`TransportOptions::verify_hostname`，示例里是
`--no-verify-hostname`）。K2 和 L3 出示的证书不含 IP 地址，连接时用
`--ca-file certs/lixel_mqtts_ca.crt --no-verify-hostname`（见 [TLS 证书校验](cpp/README.zh-CN.md#tls-证书校验)）。
C++ 示例会拒绝会被忽略的 TLS 选项（例如没有 `--tls` 时给了 `--ca-file`），以退出码 2 退出。

2.0.0 的 C++ 客户端在真机上对一台没有 OpenAPI 授权的 L3 做过 TLS 和只读请求验证，也覆盖了旧 Key 的 1.x 迁移兼容性；该 Key 流程不是 V2.x 新项目的推荐接入方式。`heartbeat`、`device_status`、`system_error`、`lio_pose` 的订阅结果见 [cpp/README.zh-CN.md](cpp/README.zh-CN.md)。已获得授权的设备和会改动设备的示例尚未测试。

## 从 1.0.x 升级

Python 相关文件移进了 `python/`，让两种语言并排；图形化控制面板则从 `python/` 里移出，放到 `xpanel/`。
客户端代码本身不变，只有定位 `proto/` 和仓库根目录的脚本做了调整。客户端库用 `pip install -e python`
安装。旧路径的去向：

| 1.0.x | 现在 |
|-------|------|
| `example/main.py` | `xpanel/main.py` |
| `example/usage/` | `python/example/usage/` |
| `src/generate_proto.py` | `python/src/generate_proto.py` |
| `build-venv.sh` | `xpanel/build-venv.sh` |
| `build.sh` | `xpanel/build.sh` |
| `requirements.txt` | `python/requirements.txt` |
| `requirements-linux.txt` | `xpanel/requirements.txt` |
| Windows 构建脚本与 Windows 依赖文件 | 已删除（2.0.0 起仅支持 Linux） |

## 版权

Copyright © XGRIDS. All rights reserved. <https://www.xgrids.com/>
