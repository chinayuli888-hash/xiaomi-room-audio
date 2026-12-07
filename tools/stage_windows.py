"""Stage reviewed notices and project documentation beside the frozen binary."""
from importlib.metadata import distribution
from pathlib import Path
import shutil
import sys


ROOT = Path(__file__).resolve().parents[1]
STAGE = Path(sys.argv[1]).resolve(strict=True)
NOTICES = STAGE / "third-party-licenses"
NOTICES.mkdir()

for name in ("LICENSE", "NOTICE", "README.md", "USAGE.md", "THIRD_PARTY.md"):
    shutil.copy2(ROOT / name, STAGE / name)
shutil.copytree(ROOT / "licenses", NOTICES / "project-upstreams")
shutil.copy2(ROOT / "srptools" / "LICENSE", NOTICES / "srptools-LICENSE")
shutil.copy2(Path(sys.base_prefix) / "LICENSE.txt", NOTICES / "CPython-LICENSE.txt")
shutil.copy2(Path(sys.argv[3]), NOTICES / "NSIS-COPYING.txt")

for name in ("numpy", "cryptography", "cffi", "pycparser", "zeroconf", "ifaddr", "pyinstaller"):
    package = distribution(name)
    copied = []
    for member in package.files or ():
        if not any(part.endswith(".dist-info") for part in member.parts):
            continue
        if not any("license" in part.lower() or "copying" in part.lower() or
                   "notice" in part.lower() for part in member.parts):
            continue
        target = NOTICES / member
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(package.locate_file(member), target)
        copied.append(member)
    if not copied:
        raise SystemExit(f"No installed license files were found for {name}")

def nsis_path(path):
    relative = str(path.relative_to(STAGE))
    if any(char in relative for char in ('"', '\r', '\n')):
        raise ValueError(f"Unsupported payload path: {relative}")
    return f'"$INSTDIR\\{relative.replace("$", "$$")}"'


entries = sorted(STAGE.rglob("*"))
remove_files = [f"Delete {nsis_path(path)}" for path in entries if path.is_file()]
remove_dirs = [f"RMDir {nsis_path(path)}" for path in reversed(entries) if path.is_dir()]
Path(sys.argv[2]).write_text("\n".join(remove_files + remove_dirs) + "\n", encoding="utf-8-sig")
