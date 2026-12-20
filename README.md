# 小米全屋播放 · Windows 免驱试用版

Windows x64 单 EXE 安装包自带 Python 运行时和 Windows WASAPI 采集模块。首次安装无需另装 VB-CABLE、FFmpeg 或 Python。小米全屋播放是面向兼容 AirPlay 2 音箱的独立工具。

开始投放时，软件暂时静音当前电脑播放设备，并验证本机静音后仍能采集。如果验证失败，结束投放并恢复原设备的设置。投放时继续用 Windows 音量键控制参与音箱的总音量。系统的静音图标代表电脑扬声器。如果 Windows 取消静音，投放结束，声音回到电脑。

rc.3 会在连续 60 秒没有有效音频后停止投放、结束音箱会话并恢复电脑声音。窗口保持就绪，下一次播放需重新点「开始播放」。也可随时点「停止播放」立即释放音箱。

当前为免驱预发行版。测试结果及适配范围见验收记录。

[使用说明](USAGE.md) · [本版验收](https://github.com/chinayuli888-hash/xiaomi-room-audio/blob/v1.0.0-rc.3/docs/VALIDATION-RC3.md) · [构建说明](BUILD.md) · [第三方许可](THIRD_PARTY.md)
