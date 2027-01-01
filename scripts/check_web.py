"""Run local Playwright workflows. Each suite gets a fresh server, port and database."""

import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
SUITES = ("browser.cjs", "engineering.cjs", "test_phase45_documents.cjs")


def check(name, screenshots):
    with TemporaryDirectory(prefix="fixin-web-") as data, socket.socket() as sock:
        # Pass the bound loopback socket to this server. A test must never attach
        # to a pre-existing Fixin installation or a shared database.
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
        env = {key: val for key, val in os.environ.items()
               if not key.startswith(("FIXIN_", "OPENAI_", "BRAVE_"))}
        env.update(FIXIN_DATA_DIR=data, FIXIN_PROVIDER="off", FIXIN_RESEARCH="off",
                   PYTHONDONTWRITEBYTECODE="1", FIXIN_TEST_PORT=port)
        if screenshots:
            env["FIXIN_TEST_SCREENSHOTS"] = str(screenshots.resolve())
        command = [sys.executable, "-m", "uvicorn", "fixin.main:app", "--fd", str(sock.fileno()),
                   "--log-level", "warning", "--no-proxy-headers"]
        server = subprocess.Popen(command, cwd=ROOT, env=env, pass_fds=(sock.fileno(),))
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for _ in range(150):
                if server.poll() is not None:
                    raise RuntimeError("Test server stopped during startup")
                try:
                    with opener.open(f"http://127.0.0.1:{port}/api/me", timeout=1) as response:
                        if json.load(response)["needs_setup"] is not True:
                            raise RuntimeError("Test did not start with a fresh database")
                    break
                except OSError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("Test server startup timed out")
            subprocess.run(["node", f"tests/{name}"], check=True, cwd=ROOT, env=env, timeout=150)
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", action="append", choices=SUITES)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    for suite in args.suite or SUITES:
        print(suite, flush=True)
        check(suite, args.screenshots)
