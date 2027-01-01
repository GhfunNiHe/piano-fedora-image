# 上游组件更新约定

本仓库把上游 [`yzddmr6/xiaomipad-8pro-mainline`](https://github.com/yzddmr6/xiaomipad-8pro-mainline)
的 ARM64 载荷与源码转换为 Fedora RPM。上游发布 tag 是唯一的同步基准；发布说明只作索引，
实际版本必须从仓库内的固定清单和上游产物读取。

## 固定来源

| 项目 | 位置 | 约定 |
| --- | --- | --- |
| 用户态与打包源码 | 上游 release tag | `.github/workflows/build-piano-rpms.yml` 的 `UPSTREAM_TAG` / `UPSTREAM_COMMIT` 必须指向 tag 及其 peeled commit |
| 内核源码 | <https://github.com/yzddmr6/linux-sm8750> | 跟踪 `main` 分支；`kernel-sm8750.spec` 的 `KERNEL_COMMIT` 与上游 `kernel/source.json` 一致 |
| Debian 载荷 | 上游 `apt` release | `APT_INRELEASE_SHA256` / `APT_PACKAGES_SHA256` 每次上游刷新索引后更新，keyring 固定在引入签名源时的 commit |
| 内核配置 | `linux-image-<kernel_release>` deb | 只从 `/boot/config-*` 提取，禁止手工生成或沿用旧 ABI 的配置 |
| iio-sensor-proxy | 上游 `deps/sources.json` 与 `iio-sensor-proxy-ssc.spec` | 用固定提交生成 3.9 源码归档，校验 SHA-256 后应用 SSC 补丁 |
| libssc | Codeberg 固定提交 | CI 先构建并安装本仓库的 `libssc` 和开发包，再构建传感器代理 |

上游 `kernel/source.json` 的 `url` 字段可能仍带旧仓库名，实际以重定向后的
`linux-sm8750` 为准。归档顶层目录为 `linux-sm8750-<commit>`，`%autosetup -n`
必须与 `Source0` 文件名保持一致。

## 更新判定

先读上游 `packaging/desktop-packages.json`、`kernel/source.json` 与 `kernel/abi.json`，
再对照上一基准 tag 的差异，不按发布说明逐条猜：

- `linux-image-*` 变化：更新内核包与 `piano-kernel.config`。
- `gunyahvm` 版本变化：该组件来自独立 GunyahVM release，更新 spec 及 workflow 中的
  `GUNYAHVM_SOURCE_*`。
- `piano-device-support`、`piano-camerad`、`piano-sensors`
  的 Debian 版本未变时，RPM 内容不变；但 workflow 会按新 tag 重新生成
  `piano-source-v<tag>.tar.gz`，所有引用该源的 spec 必须同步改 `Source` 名称。
- 更新 `iio-sensor-proxy-ssc` 时核对上游依赖清单和 spec 的提交号。CI 用上游
  `tools/fetch-deps.py` 获取 Git 对象，再用 `git archive` 和 `gzip -n` 生成源包。
  归档顶层目录须与 spec 的 `%autosetup -n` 一致，避免按提交下载时目录名变化。
- `device/`、`packaging/`、`tools/`、`firmware/` 中只有实际被 RPM 打包的文件变化时
  才需要 bump `Release` 并写 changelog。
- `device/power/tuned` 在 Fedora 由 `piano-device-support/power/*.conf` 承载时，逐文件
  对照上游，不能只看包版本。
- 原厂 stock DTB/DTBO 只在原厂基线变化时更新，由 `stock/PROVENANCE.json` 记录；内核源码
  更新不自动替换 stock 输入。

## 内核更新步骤

1. 确认 `linux-sm8750` 的 `main` HEAD 与上游 tag 的 commit 关系。当前 `kernel/source.json`
   的 commit 应同时是 tag 与 `main` 的 HEAD；若 `main` 领先，先评审新提交再决定是否采用。
2. 更新 `kernel-sm8750.spec`：`kernel_url`、`KERNEL_COMMIT`、`KERNEL_SHORT`、`Source0`
   文件名、`%autosetup -n` 目录名、`Release` 和 changelog。
3. 从签名 APT 索引选择目标 `linux-image-<kernel_release>`，按索引 `SHA256` 校验后解包，
   提取 `/boot/config-<kernel_release>` 替换 `piano-kernel.config`，并与
   `kernel/abi.json` 的 `config_sha256` 比对。保留基础配置的 `CONFIG_LTO_NONE=y`，
   用 Fedora 的 `dwarves` 提供 `pahole`。构建时检查内核和模块的 BTF、Rust Binder 与蓝牙，
   避免启用 ThinLTO 后丢失 Rust Binder。
4. 在新内核源码上对全部补丁执行 `git apply --check`。补丁必须基于新 commit 重新生成；
   只改 `Source-commit` 行不算适配。
5. 本地补丁职责：
   - `0001` Xiaomi MCA：只保留 MiPPS UFP VDM 超时后的一次 DFP 重试，以及失败时恢复
     UFP 数据角色。不得接管 USB controller role；自 v1.6.3 起上游通过
     `sm8750-erhai.dts` 的 `mode-switch`、UCSI connector 查找修复和 Type-C mux 修复
     负责 USB 主机/设备模式。
   - `0002` ASoC:按上游源码变化逐条复核。
   - `0004` 蓝牙连接清理回移自 [Linux 2e9a9a7bfe4f](https://github.com/torvalds/linux/commit/2e9a9a7bfe4faa0210d5de8fe8bbfc3334bec64c)。
     取消还在排队的连接请求时，释放内核里的连接对象，避免下次磁吸时能收到笔的广播却无法连接。
     更新内核基线时，若已包含该提交或等效修复，移除补丁以及 spec 和工作流中的引用。
     在 Android 重新配对后带笔启动 Fedora，检查能否自动恢复配对、书写和压感，全程保持蓝牙开启。

   THP 不再有本地内核补丁。`piano-device-support` 运行的是上游
   `piano-thp-live`，只使用驱动自带的 misc 独占流和笔 ioctl。
   `/proc/nvt_thp_*` 属于已移除的 piano-fedora 运行期，不要为它再加 proc 兼容层。
6. Fedora 内核沿用 `7.4.0-rc2-sm8750-g<commit>` 格式，RPM 的 `Release` 只用于软件包版本。
   同一内核提交的不同构建共用模块目录，安装时请使用同一次构建的内核和开发包。
   测试分支的内核构建产物从 Actions 下载，只有默认分支自动发布 Release。

## 用户态组件更新步骤

1. 更新 workflow 的 `UPSTREAM_TAG`、`UPSTREAM_COMMIT`、APT 索引校验和，并把 9 个引用上游
   源码树 spec 里的 `%global upstream_tag` 改成新 tag，包括 `iio-sensor-proxy-ssc`、`piano-camerad`、`piano-device-support`、
   `piano-sensors`、`piano-switch-boot`、`piano-switch-slot`、`qcom-npu`、
   `piano-vm`（写 `SourceN: piano-source-%{upstream_tag}.tar.gz`）和
   `xiaomi-piano-firmware`（写 `Source0: piano-firmware-%{upstream_tag}.tar.gz`）。workflow
   会校验宏值与 `UPSTREAM_TAG` 一致。
2. 在新 tag 下核对每个 spec 的 `Source` 引用名称与 workflow 生成的 tarball 名称一致。
3. 按组件映射判断内容是否真的变化；内容变化才 bump `Release`，并在 `%changelog` 写明
   上游版本与本仓库适配点。
4. Debian 包一律从签名 APT 源按 `Packages` 索引校验后取用，不手工替换 deb；本地覆盖文件
   只用于 Fedora 适配，并保持与上游文件分离。
5. `piano-device-support` 使用 `piano-source-<tag>.tar.gz` 中的源码构建触控和键盘认证程序，
   并安装 `packaging/piano-device-support`、`device/charge-policy` 和对应的设备脚本。
   Fedora 与上游的差异一律以补丁形式维护，不整文件覆盖：

   | 补丁 | 内容 |
   | --- | --- |
   | `0001-pen-docked-bond-recovery` | 磁吸笔先停止扫描再连接和配对，超时保留绑定，认证失败后按需重配，M80p 的 HID 身份为空时重连一次 |
   | `0002-pipewire-enable-the-speaker-upmix` | 两份 up-mix 配置补上 `channelmix.upmix = true` |
   | `0003-speaker-rotation-follow-wayland` | 用户单元在图形会话和方向服务就绪后启动原生 PipeWire 扬声器程序，断线退出后自动重启 |
   | `0004-dracut-resolve-the-fedora-busybox` | dracut 用发行版 BusyBox，`inst_binary` 带出依赖库 |
   | `0006-keyboard-auth-handle-startup-errors` | 键盘认证程序拒绝空文件和未读完的固件，初始化失败时只释放已创建的对象 |

   键盘认证程序按上游 `tools/build-device-debs.py` 从 `device/keyboard/auth` 编译。
   v1.6.7 的 Git 标签未包含 `devauth.mbn`，CI 从签名索引校验过的 `piano-device-support`
   deb 中仅提取该文件，并核对包版本与上游 `packaging/desktop-packages.json` 一致。
   RPM 将它原样安装至 `/usr/lib/piano-keyboard-auth/devauth.mbn`。键盘控制器使用的
   `MCU_Upgrade.bin` 仍由 `xiaomi-piano-firmware` 提供。

   升级后用 `systemctl status piano-keyboard-auth` 检查服务。接回键盘保护盖后，
   用 `journalctl -b -u piano-keyboard-auth` 确认出现新的 `Sent pad token to kernel driver`，
   再测试实际输入。升级时保留手动禁用的设置。

   同步笔服务时，确认重新磁吸不会丢弃仍在等待回包的请求。即使 BlueZ 已报告
   `Connected=true`，也要等 `Connect` 成功回包后再发起 `Pair`。遇到 `InProgress` 或
   D-Bus 超时，服务查询设备状态并等待后续通知，保留绑定且不计入失败次数。
   只有明确失败才按 5 秒间隔重试，每轮最多尝试 3 次。若日志提示重新磁吸，
   取下笔再吸回可开始新一轮。实机验证时检查蓝牙绑定和笔输入设备，并用笔实际书写。
   在缺少上述蓝牙连接清理补丁的内核上，若反复收到笔的可连接广播却没有建立连接的
   HCI 命令，可在确认其他蓝牙设备允许短暂断开后，关闭再开启蓝牙，重新吸附笔。

   更新笔服务时，保留上游的 BSD-2-Clause-Patent 声明。Fedora 的配对改动仅采用 MITNC-1.1。
   构建流程将许可全文和 `test-pen-pairing.py` 放入 RPM 的 `SOURCES`，
   `%check` 在应用补丁后的源码树里运行上游的 `tools/test-piano-pen-radio.py` 和
   Fedora 的配对测试，验证扫描、配对时序和错误恢复。

   屏幕方向、扬声器路由和相机节点刷新参考
   [marble-device-support 的 4af31fd](https://github.com/GhfunNiHe/marble-device-support/commit/4af31fdd0fdc146b603a6c3d2ba1fca18686d62f)。
   workflow 将 `piano-device-support/audio/speaker-rotation/` 下的文件暂存到 RPM
   `SOURCES`。扬声器程序和相机守护进程分别编入同一份 `piano-rotation.c` 和
   `piano-rotation.h`。更新共享客户端时同时构建 `piano-device-support` 和 `piano-camerad`。

   Wayland 方向服务及其用户单元、共享客户端和原生扬声器程序使用 MITNC-1.1。
   两个 RPM 都通过 `%license` 安装 `piano-device-support/MITNC-1.1.txt`。
   `LICENSE.wayland-transform` 保留最初移植的 Marble 监听器（`13a502a`）的 MIT 声明。
   相机旋转补丁和 WirePlumber 脚本沿用 MIT。

   两个用户服务随 `graphical-session.target` 启停。使用非默认 Wayland 套接字的会话需要把
   `WAYLAND_DISPLAY` 导入 systemd 用户环境。
   `piano-wayland-transform.service` 从 `wl_output.geometry` 读取实际显示方向，优先选择
   `DSI-` 内屏，只有一个输出时使用该输出。客户端连接 `$XDG_RUNTIME_DIR/piano-rotation/transform`
   后立即收到一个方向字节（0–3），之后按变化推送。共享客户端核对套接字对端 UID。
   扬声器服务使用当前用户的 UID，相机守护进程通过 logind 查找 `seat0` 的活动用户。
   方向服务断开时两者回到 Piano 默认横屏，重连后读取当前方向。

   `piano-speaker-rotation.service` 直接在 `alsa_output.platform-sound.HiFi__Speaker__sink`
   的 `audioconvert.filter-graph.100` 中重排 FL、FR、RL、RR 四个声道。回到默认横屏、
   方向服务断开或正常停止扬声器服务时，只清除这个图。同步上游时，用
   `packaging/piano-ubuntu-desktop/usr/share/piano/speaker-rotation/config.json` 的 `routes`
   核对四个方向的声道顺序。保留 PipeWire 原生客户端和 PulseAudio 客户端的两份立体声上混配置。
   从虚拟输出方案升级后，重新登录图形会话或重启系统，让 PipeWire 卸载旧虚拟输出，
   并让 WirePlumber 加载相机脚本。

   同步 `piano-camerad` 时按以下行为复核 Fedora 补丁：

   - `0002` 的画面旋转参考 Marble 的 `0b1802d`。前后摄像头的 ISP 输出为 1920×1440 NV12。
     Wayland 的 90 度变换为逆时针，libyuv 的 `kRotate90` 为顺时针，因此 Piano 前后摄像头
     都使用反向角度。空闲时回环节点随横竖屏交换宽高。采集中按已协商的尺寸等比加边，
     关闭再打开相机即可使用新尺寸。GTK 预览读取实际尺寸，照片按拍摄方向使用完整分辨率。
     改尺寸时先打开新的回环设备描述符，再关闭旧描述符，避免最后一个读者关闭时释放缓冲区。
     守护进程在每个镜头首次进入采集模式时向 udev 发送一次 `change` 以授予访问权限。
     此后即使改尺寸失败后重试，也只用 `O_TRUNC` 打开并关闭 sysfs 的 `uevent` 属性，
     避免重复探测 V4L2 设备触发 WirePlumber 死锁。
   - `0003` 的 `piano-camera.lua` 监听上述文件变化，只在后摄 `/dev/video40` 或前摄
     `/dev/video41` 空闲时重新发布对应的 PipeWire 节点。验证时边播放边转屏，确认
     `wpctl status` 和 `pactl info` 能返回、播放流仍能创建，关掉取景后再检查两个镜头的尺寸。
   - `0004` 处理快速重开时 `STREAMON` 成功却收不到首帧的情况。仍有应用读取时重试该路采集，
     保留应用已协商的回环格式。

6. `xiaomi-piano-firmware` 也从源码树构建：`%build` 用 `m4` + `alsatplg` 从 `device/audio`
   编译两个 ALSA 拓扑（依赖 `audioreach-topology` 的固定 commit，`AUDIOREACH_SOURCE_*` 钉住），
   并用 `device/audio/{diagnostic,card}.json` 的 size/SHA256 校验，工具链改了字节就构建失败；
   `%install` 调 `tools/firmware_payload.py` 按 `firmware/piano-*.json` 铺固件并生成 `inputs.json`。
7. 上游 KSU 模块、Ubuntu 镜像、桌面/Mesa 包不属于本仓库产物，不随 tag 自动打包。

## Source 能否直接写链接

第三方、按 commit 固定的归档可以直接写成 `SourceN: <URL>#/<文件名>`，`spectool -g` 或
`rpmbuild` 前一步就能取到，不必先进 CI 暂存；CI 仍保留带 `SHA256` 校验的下载步骤，文件已
存在时 `spectool` 会跳过。

| 已在 spec 里写链接 | 说明 |
| --- | --- |
| `casilda`、`qualcomm-iris-vaapi`、`hexagonrpc`（`piano-sensors`） | 上游池 / codeload / GitHub 归档 |
| `gunyahvm`、`libjpeg-turbo8`（`gunyahvm-macos`） | 上游 release 与 Ubuntu 池 |
| `kernel-sm8750` 的 `Source0`、`v4l2loopback` | GitHub / Ubuntu 归档 |
| `piano-vm` 的 `crosvm`、`minijail` | codeload，提交号即宏；与 CI 暂存字节一致 |
| `xiaomi-piano-firmware` 的 `audioreach-topology` | GitHub `archive/<commit>`（与 codeload 字节相同） |

只能生成、不能写链接的：

- `piano-source-<tag>.tar.gz`：`git archive` 带路径白名单，刻意排除 `firmware/` 里的二进制；
  直接指向 GitHub tag 归档会把整个仓库（含固件）拉进 SRPM，解包目录名也变成 `<repo>-<tag>`。
- `piano-firmware-<tag>.tar.gz`：固件包专用的第二个白名单包（`firmware/` + `device/audio` +
  `tools/firmware_payload.py` + 许可证，约 31 MB），不让 53 MB 的固件树进到其他 7 个包的 SRPM。
- `crosvm-vendor.tar.gz`（`cargo vendor` 输出）、`fedora-aarch64-sysroot.tar.gz`（下载 RPM 后组装）、
  `aosp-mkbootimg.tar.gz`（从 AOSP 仓库挑三个文件并按文件校验）、`avbtool.py`（仓库内 vendored 副本）。
- `qcom-npu` 的 `llama`/`fastrpc`/`hexagon-sdk`/模型/Ubuntu deb：URL 都在上游
  `packaging/npu/sources.json` 里，由 `qcom-npu/stage-sources.py` 按大小和 `SHA256` 落盘；
  再在 spec 里写一份会变成两处真相，而且其中两个是数百 MB 的大文件。
- `piano-vm-windows.deb`、`gunyahvm.deb`：来自签名 APT 源，用 `InRelease`/`Packages` 校验；
  换成裸链接会丢掉签名校验。
- 仓库自带的补丁、`runtime.json`、`zz-piano-boot`/`sta`/desktop 文件、THP 校准 JSON：
  本来就是本仓库产物。

## THP 触控与笔校准

上游按台校准：`piano-thp-live` 只接受一个 `thp-calibration.json`，由机主从自己机器的
原厂 `/odm/firmware/piano_nova_<panel>_thp_config.ini` 提取。Fedora 不能分发按台数据，
因此随包带**公开 OTA 里同一份 odm 配置**导出的两份面板校准：

| 文件 | 面板 | `project_vendor_id` | 原厂 ini 的 sha256 |
| --- | --- | --- | --- |
| `piano-device-support/thp/piano-csot-thp-calibration.json` | CSOT | 4 | `32f59bf4d6410b72fc8671efaa2e60dd243c41e281c2f860db8f1ce019518274` |
| `piano-device-support/thp/piano-boe-thp-calibration.json` | BOE | 26 | `7312773b68671c7907bee4aba83cdb88e74568aa0fea9ddedaad8f2b1c52d910` |

来源：公开 OTA `piano_images_OS4.0.5.0.XPYCNXM_20261021.0000.00_17.0_cn`，
`images/super.img` → `odm_a` → `/firmware/piano_nova_{csot,boe}_thp_config.ini`。
重新生成（使用上游工具，输出需与仓库内文件逐字节一致）：

```sh
python3 xiaomipad-8pro-mainline/tools/extract-thp-calibration.py \
    --input piano_nova_csot_thp_config.ini \
    --output piano-device-support/thp/piano-csot-thp-calibration.json
```

生成物同时含手指电极表、`pen`（P81c，vendor 3）和 `m80p`（普通笔，vendor 1）三段，
上游按蓝牙 HID 型号选择笔档。运行时由 `/usr/libexec/piano/piano-thp-calibration` 读
`/sys/class/misc/nvt-thp-*/device/panel_vendor` 选对应文件；若机主按上游文档放了
`/etc/piano/thp-calibration.json`，以该按台文件为准。上游 `piano-thp.service`、
`71-piano.rules` 的 `/dev/piano-touch` 别名和 udev 激活都保持原样，只用一个 drop-in
覆盖 `ExecStart`。`piano-thp-live` 由本包从 `device/piano-thp` 现场编译，不取预制二进制。

## 许可证字段

Fedora 要求 `License:` 是 SPDX 表达式：包内不同文件适用不同许可证时用大写 `AND`
连接（全部适用），可二选一时用 `OR`，带例外时用 `WITH`，必要时加括号分组。
逗号、小写 `and`/`or`、`and/or` 都不是合法写法。

- 按**实际打包的文件**取集合：`piano-vm` 主包只装自家脚本（`MIT AND GPL-2.0-only`），
  crosvm 与其 vendored crates 的许可证归 `piano-crosvm` 子包。
- 源文件头部有 `SPDX-License-Identifier` 的以头部为准（`piano-sensors` 因此多了 `MIT`）；
  没有头部的按仓库根 `LICENSE`（MIT）算。
- 专有二进制用 `LicenseRef-*`：`LicenseRef-Proprietary-Firmware`（固件、DSP 镜像）、
  `LicenseRef-Proprietary`（sensor 固件）。
- `kernel-sm8750` 直接采用 Fedora 自己 `kernel-core` 的完整表达式，覆盖内核树里
  全部 SPDX 标识，也包括随包安装的 `v4l2loopback`（GPL-2.0-only）。
- `%license` 必须真的装上对应文本；`xiaomi-piano-firmware` 装
  `LicenseRef-Proprietary-Firmware.txt` 与 `audioreach-BSD-3-Clause.txt`。

## 发版检查清单

```sh
git -C linux-sm8750 rev-parse main
sha256sum kernel-sm8750/piano-kernel.config          # 对照 kernel/abi.json
git -C linux-sm8750 apply --check kernel-sm8750/000*.patch
rpmspec -q --qf '%{name}-%{version}-%{release}\n' */*.spec
grep -h '%global upstream_tag' */*.spec | sort -u    # 应与 workflow 的 UPSTREAM_TAG 一致
python3 -c 'import yaml; yaml.safe_load(open(".github/workflows/build-piano-rpms.yml"))'
```

CI 构建后还要确认：`piano-source-v<tag>.tar.gz` 已被所有相关 spec 引用、APT 校验和未失效、
内核文件列表中的 release 与实际 `KERNEL_RELEASE` 一致。构建通过不等于真机通过，USB 角色、
充电与启动槽位仍需在设备上验收。
