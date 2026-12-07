# Third-party software and attribution

New project work and the combined source project use **GPL-3.0-only**.
Upstream portions retain their original notices and permissions. See
[LICENSE](LICENSE), [NOTICE](NOTICE) and the pinned [provenance review](docs/PROVENANCE.md).

| Component or reference | Use | License / retained notice |
| --- | --- | --- |
| [pyatv](https://github.com/postlund/pyatv) | Adapted TLV8, timestamps, encrypted framing, pairing and transport behavior | [MIT](licenses/pyatv-MIT.txt) |
| [airplay2-sender-cpp](https://github.com/akustikrausch/airplay2-sender-cpp) | ALAC packing, AP2 setup/event ordering and minimum-response behavior | [Apache-2.0](licenses/Apache-2.0.txt), [NOTICE](licenses/airplay2-sender-cpp-NOTICE.txt), [upstream third-party notices](licenses/airplay2-sender-cpp-THIRD-PARTY-NOTICES.txt) |
| [srptools 2.0.0](https://pypi.org/project/srptools/2.0.0/) | Unmodified vendored SRP package | [BSD-3-Clause](srptools/LICENSE) |
| [OwnTone](https://github.com/owntone/owntone-server) | Historical protocol reference; possible adaptations treated under its GPLv3 option | Relevant output files: GPL-2.0-or-later; [headers](licenses/OwnTone-headers.txt), [GPLv2 text](licenses/GPL-2.0-OwnTone.txt) |
| [saundo](https://github.com/4202217/saundo) | Historical binary interoperability reference | GPL-3.0-only project; some core files Apache-2.0. [Upstream NOTICE](licenses/saundo-NOTICE.txt). No Go source, executable or artwork bundled |
| [Shairport Sync](https://github.com/mikebrady/shairport-sync) | ALAC wire-format reference | Referenced decoder's [MIT notice](licenses/Shairport-alac-MIT.txt) |
| [libraop / RAOP-Player](https://github.com/philippe44/libraop) | Credited by pyatv's timestamp helpers | [Original statement](licenses/RAOP-Player-MIT.txt); no C library bundled |
| [AudioDeviceCmdlets](https://github.com/frgnca/AudioDeviceCmdlets) | PolicyConfig interface signature reference | [MIT](licenses/AudioDeviceCmdlets-MIT.txt); no C# implementation bundled |

The copied upstream NOTICE files describe their original projects and can name
components absent here. This repository does not include upstream executables,
SF Symbols, fonts, Mbed TLS, Ed25519 C code, or AirFlash capture/PTP code.

## Windows 安装包随附组件

- [zeroconf 0.154.0](https://pypi.org/project/zeroconf/0.154.0/) 采用 LGPL-2.1-or-later，用于当前局域网 DNS-SD。其模块留在安装目录的 `_internal/zeroconf`，可由用户替换。对应源码 `zeroconf-0.154.0.tar.gz` 和构建说明随候选交付。其 SHA-256 为 `830315497af9bbd75924c2218cd3b64f0bde0e808ee316aabb5d9288836c0c43`。
- [NumPy](https://numpy.org/) 采用 BSD-3-Clause，发行轮子附带的依赖许可一并保留。
- [cryptography](https://cryptography.io/) 采用 Apache-2.0 或 BSD-3-Clause，发行轮子附带 OpenSSL 等组件的许可。
- 安装版带 [CPython 3.12.10](https://www.python.org/downloads/release/python-31210/) 和 Tcl/Tk。保留原始 Python Windows 版许可证，包括 Tcl/Tk 和 Microsoft 运行时说明。
- 安装版保留锁定的 cffi、pycparser、ifaddr 许可及其署名。构建使用有引导程序例外的 [PyInstaller](https://pyinstaller.org/en/stable/license.html) 和采用 zlib/libpng 等许可的 [NSIS](https://nsis.sourceforge.io/License)。

具体版本和 wheel 哈希见 [Windows 依赖锁](requirements-windows-x64.lock)。安装目录的 `third-party-licenses` 保存原始声明。项目和安装器源码使用项目自身的 GPL-3.0-only 许可。

## 音频采集

免驱试用版调用 Windows WASAPI 端点回环。安装包无需获取、捆绑或安装 VB-CABLE 和 FFmpeg。

This is an independent compatibility project, not an official Xiaomi or Apple
product. Product names identify device/protocol compatibility and grant no
trademark rights.
