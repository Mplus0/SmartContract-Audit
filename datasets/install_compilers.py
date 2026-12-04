"""在项目 Linux 容器内安装本批样本所需的历史 solc，不修改全局默认版本。"""

import hashlib
from pathlib import Path
import platform
import shutil
from urllib.request import urlopen


# SHA256 来自官方 solc-bin/linux-amd64/list.json，2026-12-04 核验。
BUILDS = {
    "0.4.24": ("solc-linux-amd64-v0.4.24+commit.e67f0147",
               "665675b9e0431c2572d59d6a7112afbdc752732ea0ce9aecf1a1855f28e02a09"),
    "0.4.25": ("solc-linux-amd64-v0.4.25+commit.59dbf8f1",
               "c9b268750506b88fe71371100050e9dd1e7edcf8f69da34d1cd09557ecb24580"),
}


def main():
    if platform.system() != "Linux":
        raise SystemExit("请在项目 Linux 开发容器中运行本脚本。")
    if platform.machine() not in ("x86_64", "aarch64"):
        raise SystemExit("仅支持 Linux amd64 / arm64。")
    if platform.machine() == "aarch64" and not shutil.which("qemu-x86_64"):
        print("ARM64 运行旧编译器还需 QEMU 环境；本次先下载并校验产物。", flush=True)
    from solc_select.constants import ARTIFACTS_DIR

    for version, (filename, checksum) in BUILDS.items():
        target = Path(ARTIFACTS_DIR) / f"solc-{version}" / f"solc-{version}"
        if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == checksum:
            print(f"{version}: 已安装，SHA256 通过", flush=True)
            continue
        # 官方编译器仓库；使用固定产物名和固定校验和，不依赖第三方镜像源。
        url = f"https://raw.githubusercontent.com/argotorg/solc-bin/gh-pages/linux-amd64/{filename}"
        with urlopen(url, timeout=90) as response:
            binary = response.read()
        if hashlib.sha256(binary).hexdigest() != checksum:
            raise ValueError(f"{version}: 官方产物 SHA256 不匹配，未安装")
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".download")
        temporary.write_bytes(binary)
        temporary.chmod(0o755)
        temporary.replace(target)
        print(f"{version}: 安装完成，SHA256 通过", flush=True)


if __name__ == "__main__":
    main()
