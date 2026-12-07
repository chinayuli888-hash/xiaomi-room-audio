小米全屋播放 **v1.0.0-rc.2** 是免驱预发行版，安装要求为 Windows 10 22H2 或更新版本（x64）。它用 Windows 原生 WASAPI 采集电脑播放的音频，通过局域网发送给兼容的 AirPlay 2 接收端。项目为独立开发，与小米、米家和 Apple 无隶属关系。

## 下载与使用

1. 在本页 **Assets** 下载 [xiaomi-room-audio-1.0.0-rc.2-wasapi-x64-setup.exe](https://github.com/chinayuli888-hash/xiaomi-room-audio/releases/download/v1.0.0-rc.2/xiaomi-room-audio-1.0.0-rc.2-wasapi-x64-setup.exe)。安装包包含运行时，无需另外安装 Python、VB-CABLE 或 FFmpeg。安装包未签名，运行前请核对来源和 [SHA-256](https://github.com/chinayuli888-hash/xiaomi-room-audio/releases/download/v1.0.0-rc.2/SHA256SUMS.txt)。
2. 将电脑和兼容音箱接入同一局域网，从开始菜单打开「小米全屋播放（免驱试用）」。点击「搜索音箱」，勾选要使用的音箱，再点「开始播放」。
3. 开始投放时，应用会临时静音电脑播放设备并验证后台仍能采集。如果声卡无法在静音时提供采集信号，软件会提示并结束投放，同时恢复原设置。点击「停止播放」或「退出」可恢复电脑声音。

[完整中文使用说明](https://github.com/chinayuli888-hash/xiaomi-room-audio/releases/download/v1.0.0-rc.2/USAGE.zh.md)

## 软件截图

![v1.0.0-rc.2 程序主窗口](https://raw.githubusercontent.com/chinayuli888-hash/xiaomi-room-audio/v1.0.0-rc.2/docs/room-audio-rc2.png)

免驱 rc.2 实际程序窗口。已遮盖 Wi-Fi 名称，截图时程序未发现可投放的音箱。

## 实测范围

- **已验证** Windows 10 22H2 x64 上的安装、首次启动、原生采集、临时静音及恢复、正常退出和卸载。110 项自动化测试通过。
- **待验证** Windows 11、更多声卡，以及真实音箱的出声、延迟和持续播放。验收时的测试网络未发现可投放音箱。能搜索到设备也不代表该型号的投放已验证。

如果找不到音箱，请先确认支持 AirPlay 2、已启用接收，且电脑和音箱能在同一局域网互访。若异常退出后电脑仍处于静音，重新启动应用以尝试恢复，再检查 Windows 当前输出和静音状态。

[验收记录](https://github.com/chinayuli888-hash/xiaomi-room-audio/releases/download/v1.0.0-rc.2/VALIDATION-WASAPI.md) · [对应源码与构建说明](https://github.com/chinayuli888-hash/xiaomi-room-audio/releases/download/v1.0.0-rc.2/xiaomi-room-audio-1.0.0-rc.2-wasapi-source.zip) · [第三方许可](https://github.com/chinayuli888-hash/xiaomi-room-audio/blob/v1.0.0-rc.2/THIRD_PARTY.md)
