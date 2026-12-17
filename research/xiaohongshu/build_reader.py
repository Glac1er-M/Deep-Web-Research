"""Compile a read-only adapter using verified sources from xiaohongshu-mcp."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
BASE = Path(os.environ["LOCALAPPDATA"]) / "JobFinderXHS"
UPSTREAM = json.loads((HERE / "upstream.json").read_text("utf-8"))
ORIGIN = "https://raw.githubusercontent.com/xpzouying/xiaohongshu-mcp/"


def stage(root, path):
    destination = (root / path).resolve()
    if not destination.is_relative_to(root):
        raise ValueError(path)
    expected = UPSTREAM["files"][path]
    cached = BASE / "build" / path
    data = cached.read_bytes() if cached.is_file() else b""
    if sha256(data).hexdigest() != expected:
        for attempt in range(3):
            try:
                with urlopen(ORIGIN + UPSTREAM["commit"] + "/" + path, timeout=30) as response:
                    data = response.read()
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(1 + attempt)
    if sha256(data).hexdigest() != expected:
        raise ValueError("SHA-256 mismatch for " + path)
    destination.parent.mkdir(exist_ok=True, parents=True)
    destination.write_bytes(data)


def main():
    go = BASE / "go/bin/go.exe"
    if not go.is_file():
        go = shutil.which("go.exe")
    if not go:
        raise SystemExit("Install Go 1.27.4+ using winget install --id GoLang.Go -e")
    BASE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BASE) as tmp:
        root = Path(tmp).resolve()
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda path: stage(root, path), UPSTREAM["files"]))
        shutil.copyfile(HERE / "reader.go", root / "reader.go")
        env = dict(os.environ, GOWORK="off", CGO_ENABLED="0")
        worker = root / "reader.exe"
        subprocess.run([go,"build","-mod=readonly","-trimpath","-o",worker,"reader.go"],
                       cwd=root,env=env,check=True)
        subprocess.run([go,"mod","verify"],cwd=root,env=env,check=True)
        shutil.copyfile(root / "LICENSE", BASE / "xiaohongshu-mcp-LICENSE")
        worker.replace(BASE / "xhs-skill-reader.exe")


if __name__ == "__main__":
    main()
