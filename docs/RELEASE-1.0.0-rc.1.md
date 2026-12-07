# 小米妙播 / 米家音响：Windows 全屋播放工具（非官方） · v1.0.0-rc.1

小米全屋播放的 Windows x64 正式发行候选。它把 Windows 电脑的默认媒体声音经局域网投放至支持 AirPlay 2 的小米音箱，让多个房间一起播放。该版本基于公开的 0.7.0 源码预览版，并合入随后验证的本机界面和低音量控制改进。[历史 0.7.0 预览版](https://github.com/chinayuli888-hash/xiaomi-room-audio/releases/tag/v0.7.0-preview)

## 安装包

- `xiaomi-room-audio-1.0.0-rc.1-windows-x64-setup.exe`。包含应用的 Python 运行时，可以从「开始」菜单启动。
- 安装包未签名，Windows 可能显示 SmartScreen 提示。下载后请核对来源和 SHA-256。
- 安装包 SHA-256 为 `e04bd00690b714b3634c9b86d4a7c73810b44349ebe54e39c4d4152b5afcc1fd`。可用 PowerShell 的 `Get-FileHash -Algorithm SHA256` 校验。
- 播放需要支持 DirectShow 的 FFmpeg 和由用户安装的 VB-CABLE。两个依赖均从各自入口获取。启用播放前可在应用内检查，并通过文件选择器设置 `ffmpeg.exe`。 [FFmpeg 下载](https://ffmpeg.org/download.html) · [VB-CABLE 官方入口](https://vb-audio.com/Cable/)

## 这个版本的变化

- 统一开始、取消连接与停止按钮。每台音箱有独立勾选与长滑条，窗口缩小时列表可滚动。
- 用 Windows 音量键调节时，低音量区间的输出变化更细，多台仍按原有比例一起升降。保留起播保护和静音状态。
- 播放前重新确认已选音箱。换网时停止原会话、恢复电脑的默认媒体输出，再清空列表重搜。
- 将播放依赖检查放入界面。缺少依赖时可打开应用与搜索设备，在安装驱动或选择 FFmpeg 后重新检查。
- 通过当前用户安装。卸载时保留本机偏好，方便重新安装后继续使用原来的勾选与比例。

## 支持范围与已知限制

电脑和音箱须在可互访的同一 IPv4 局域网。设备需要支持 AirPlay 2。小米 Sound、Sound Pro 属于历史本机验证范围，其他型号的支持取决于型号、固件和网络。接收设备最多选择 8 台。

安装目标为 Windows 10/11 x64，实际完成的系统、安装场景、回归结果及播放覆盖以本轮验收记录为准。音频稳定性受电脑与网络状态影响，历史验证仍观察到采集欠载或缓冲丢弃。未测场景与结果都记录在验收页。[候选版验收](VALIDATION-1.0.0-rc.1.md) · [历史 0.7.0 验收](VALIDATION-0.7.0.md)

[安装与使用说明](../USAGE.md) · [Windows 构建入口](../BUILD.md) · [第三方许可](../THIRD_PARTY.md)
