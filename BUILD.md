# Windows x64 候选版构建

候选源码取自公开预览标签 `v0.7.0-preview`（`d3ce8f10d8da29b22507c8b41e7366ea15759367`）和之后验收的本机界面、低音量细调。使用对应源码包可重建同一版本。

构建机需要 Windows x64、带 Tcl/Tk 和 pip 的 [CPython 3.12.10 x64](https://www.python.org/downloads/release/python-31210/) 和 [NSIS 3.13 官方 ZIP](https://sourceforge.net/projects/nsis/files/NSIS%203/3.13/nsis-3.13.zip/download)。NSIS ZIP 的 SHA-256 为 `ba63dffc4410ee89193e1cb5a41989991bd77c61068da17e3156d136b7b0b3d8`。解压后传入 ZIP 根目录的 `makensis.exe`。运行安装包的电脑不需要上述构建工具。

在源码目录的 PowerShell 中运行一次构建命令。可按本机位置替换两个工具路径。

```powershell
.\build-windows.ps1 -Python 'C:\Build Tools\Python312\python.exe' -NsisCompiler 'C:\Build Tools\nsis-3.13\makensis.exe'
```

脚本在新目录创建隔离虚拟环境，按锁文件校验每个 Windows x64 wheel 的 SHA-256，跑回归测试，冻结 Python 运行时，再生成每用户安装 EXE。默认输出在 `.build\release`。用 `-BuildRoot` 指定一个尚不存在的目录可独立重建。脚本接受中文和空格路径。

可以先把锁中的 wheel 下载到一台有网电脑的空目录，再用 `-Wheelhouse` 从本地构建。

```powershell
py -3.12 -m pip --isolated download --index-url https://pypi.org/simple --require-hashes --only-binary=:all: -r requirements-windows-x64.lock -d .\wheels
.\build-windows.ps1 -Python 'C:\Build Tools\Python312\python.exe' -NsisCompiler 'C:\Build Tools\nsis-3.13\makensis.exe' -BuildRoot 'C:\构建 测试\RC1' -Wheelhouse .\wheels
```

免驱试用版沿用相同工具链。安装器时间戳和 Python 编译文件的源路径可能导致不同目录构建的 EXE 字节有差异。依赖、安装内容和验证步骤均可按上述脚本重现。下载核对值对应实际交付的文件。

烟测可执行 `RoomAudio.exe --check --report 报告.json`。检查只打开并关闭原生采集客户端。

对外分发时随安装包提供对应源码、归属和 zeroconf 的源码。
