"""Compile a read-only adapter using verified sources from xiaohongshu-mcp."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
BASE = Path(os.environ["LOCALAPPDATA"]) / "JobFinderXHS"
UPSTREAM = json.loads((HERE / "upstream.json").read_text("utf-8"))


def stage(root, path):
    destination = (root / path).resolve()
    if not destination.is_relative_to(root):
        raise ValueError(path)
    expected = UPSTREAM["files"][path]
    data = (HERE / "upstream" / path).read_bytes()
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
        for path in UPSTREAM["files"]:
            stage(root, path)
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
