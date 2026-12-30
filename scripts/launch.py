"""Bootstrap the private macOS runtime and keep the server in the foreground."""
import argparse
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path.home() / "Library/Caches/Fixin"
HOST = "127.0.0.1"


def ready(port):
    connection = http.client.HTTPConnection(HOST, port, timeout=2)
    try:
        connection.request("GET", "/api/info")
        response = connection.getresponse()
        data = json.loads(response.read(65536))
        return response.status == 200 and isinstance(data, dict) and data.get("name") == "Fixin"
    except (OSError, http.client.HTTPException, ValueError):
        return False
    finally:
        connection.close()


def runtime():
    env = CACHE / "venv"
    python = env / "bin/python"
    requirements = ROOT / "requirements.txt"
    fingerprint = hashlib.sha256(requirements.read_bytes() + sys.version.encode()).hexdigest()
    stamp = env / ".fixin-requirements"
    if not python.exists() or not stamp.exists() or stamp.read_text() != fingerprint:
        print("正在准备 Fixin 运行环境，首次安装需要联网。", flush=True)
        subprocess.run([sys.executable, "-m", "venv", env], check=True)
        subprocess.run([python, "-m", "pip", "install", "--disable-pip-version-check",
                        "--only-binary=:all:", "-r", requirements], check=True)
        stamp.write_text(fingerprint)
    return python


def apple_model():
    if os.getenv("FIXIN_APPLE_BIN") or os.getenv("FIXIN_PROVIDER", "apple") != "apple":
        return
    source = ROOT / "scripts/Foundation.swift"
    binary = CACHE / "fixin-apple"
    sdk = Path("/Library/Developer/CommandLineTools/SDKs/MacOSX26.sdk")
    try:
        if not binary.exists() or source.stat().st_mtime > binary.stat().st_mtime:
            print("正在准备 Apple 本地模型。", flush=True)
            compiler = ["swiftc"] + (["-sdk", sdk] if sdk.is_dir() else [])
            subprocess.run([*compiler, "-parse-as-library", "-module-cache-path", CACHE / "swift",
                            source, "-o", binary], check=True, timeout=180)
        subprocess.run([binary, "--check"], check=True, capture_output=True, timeout=10)
        os.environ["FIXIN_APPLE_BIN"] = str(binary)
    except (OSError, subprocess.SubprocessError):
        os.environ["FIXIN_PROVIDER"] = "off"
        print("Apple 本地模型暂不可用，已启用资料检索模式。", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    port = int(os.environ.get("FIXIN_PORT", "8877"))
    if not 1 <= port <= 65535:
        raise SystemExit("FIXIN_PORT 需要在 1 到 65535 之间。")
    url = f"http://{HOST}:{port}/"
    os.umask(0o077)
    CACHE.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("FIXIN_DATA_DIR", str(Path.home() / "Library/Application Support/Fixin"))
    process = None
    with (CACHE / "startup.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not ready(port):
            with socket.socket() as probe:
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    probe.bind((HOST, port))
                except OSError as error:
                    raise SystemExit(f"端口 {port} 无法使用。请更换 FIXIN_PORT 或关闭占用程序。") from error
            python = runtime()
            apple_model()
            process = subprocess.Popen(
                [python, "-m", "uvicorn", "fixin.main:app", "--host", HOST,
                 "--port", str(port), "--no-proxy-headers"], cwd=ROOT,
            )
            deadline = time.monotonic() + 60
            while not ready(port):
                if process.poll() is not None:
                    raise SystemExit("Fixin 启动失败，请查看上方日志。")
                if time.monotonic() >= deadline:
                    process.terminate()
                    process.wait()
                    raise SystemExit("Fixin 启动超时，请稍后再试。")
                time.sleep(0.25)
    print(f"Fixin 已就绪  {url}", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    if process is not None:
        print("请保持此窗口打开。按 Control+C 停止服务。", flush=True)
        return process.wait()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        pass
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        raise SystemExit(f"Fixin 启动失败，请检查环境和网络。{error}") from error
