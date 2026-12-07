# 小米全屋播放 v1.0.0-rc.1 验收记录

验收日期为 2026 年 12 月 7 日。测试对象为 `xiaomi-room-audio-1.0.0-rc.1-windows-x64-setup.exe`，19,172,307 字节，未签名。其 SHA-256 为 `e04bd00690b714b3634c9b86d4a7c73810b44349ebe54e39c4d4152b5afcc1fd`。

公开基线是 [0.7.0 源码预览版](https://github.com/chinayuli888-hash/xiaomi-room-audio/releases/tag/v0.7.0-preview) 的 `d3ce8f10d8da29b22507c8b41e7366ea15759367`。隔离副本合入了后续界面、原生命令、低音量映射和对应回归。候选新增安装器、冻结版预检和发行文档。原仓工作树与既有桌面版独立保留。候选包仅在本机交付。

| 场景 | 本轮结果 |
| --- | --- |
| 锁定构建 | 通过。Windows 10 22H2 x64、CPython 3.12.10 x64、PyInstaller 6.22.3 和 NSIS 3.13。在含中文、空格的隔离构建目录运行，wheel 哈希校验与 `pip check` 通过。 |
| 自动化回归 | 107 项通过。涵盖旧版路由恢复、设备发现与参与选择、比例和静音、低音量模拟步进、界面生命周期、命名事件，以及新增的依赖检查与设置持久化。 |
| 当前用户安装 | 通过。Windows 10 22H2 x64 的非提升进程运行最终 EXE，把候选装到含中文和空格的路径。候选有独立的卸载项与开始菜单组。 |
| 随附 Python 与首次启动 | 通过。清空子进程的 Python 搜索路径和相关环境变量，确认安装目录带 `python312.dll`，运行 EXE 打开主窗口。宿主机本身已有用于构建的 Python。 |
| 缺失依赖 | 通过。新测试数据目录中，两项依赖均缺时，EXE 可启动并出报告。模拟缺依赖的 Tk 面板检查确认播放按钮禁用。 |
| 外部 FFmpeg | 通过检测。将现有的独立 Windows x64 FFmpeg 7.1 用作外置测试工具，`-devices` 显示 `D dshow`，最终 EXE 识别 DirectShow 为可用。该测试二进制留在隔离测试目录。 |
| 退出与卸载 | 通过。通过命名事件正常退出后运行实际卸载程序，应用 EXE 与候选卸载登记消失，测试用 `settings.json` 与 `speaker_profiles.json` 哈希一致。 |
| 默认输出和录音端点 | 通过无变更检查。对比烟测前后的默认播放和录音端点，均一致。 |
| Windows 11、真正无 Python 的干净 Windows | 待验收。当前机器未提供独立干净 Windows VM。本轮清空路径的实验验证随包运行时，覆盖范围限于上述宿主机。 |
| 真音箱播放与路由恢复 | 待验收。当前系统缺少可用的 VB-CABLE 两端，因此没有新做单台、多台、声学起播、真实音量键、退出后路由恢复及欠载/丢弃测试。 |

历史 0.7.0 和本机改版曾在两台小米 Sound 和一台 Sound Pro 上验证发现、播放和停止恢复。历史记录包含源 PCM 欠载和缓冲丢弃。实测原生音量步长、同步和声学延迟仍需分别验收。[历史 0.7.0 验收](VALIDATION-0.7.0.md) · [本机改版记录](VALIDATION-UI-20261121.md)

安装包仅随附项目及冻结运行时。FFmpeg 和 VB-CABLE 由用户分别获取，应用提供官方下载入口和预检。VB-CABLE 保留经验证过的默认媒体路由方案。Windows 原生 WASAPI 回环可以复制当前输出，替代现有全屋投放仍需验证电脑本地重复出声、静音行为、时钟和退出恢复。[WASAPI 回环采集](https://learn.microsoft.com/en-us/windows/win32/coreaudio/loopback-recording) · [FFmpeg 许可](https://ffmpeg.org/legal.html) · [VB-Audio 许可](https://vb-audio.com/Services/licensing.htm)
