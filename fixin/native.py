"""Build only the bundled Apple platform helpers, on demand."""
from functools import lru_cache
from hashlib import sha256
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


@lru_cache(maxsize=2)
def build_helper(name: str) -> Path | None:
    """Cache the program, never the input. A failed build leaves no executable."""
    source = Path(__file__).resolve().parents[1] / "scripts" / f"{name}.swift"
    cache = Path(os.getenv(f"FIXIN_{name.upper()}_CACHE", Path.home() / "Library/Caches/Fixin" / name.lower()))
    try:
        digest = sha256(source.read_bytes()).hexdigest()[:16]
        binary = cache / f"fixin-{name.lower()}-{digest}"
        if not binary.is_file():
            cache.mkdir(mode=0o700, parents=True, exist_ok=True)
            sdk = Path("/Library/Developer/CommandLineTools/SDKs/MacOSX26.sdk")
            compiler = ["/usr/bin/swiftc", "-module-name", f"Fixin{name}"]
            if sdk.is_dir():
                compiler.extend(["-sdk", sdk])
            with TemporaryDirectory(dir=cache) as tmp:
                target = Path(tmp) / "helper"
                subprocess.run(
                    [*compiler, "-module-cache-path", cache / "swift", source, "-o", target],
                    check=True, timeout=120, stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                target.replace(binary)
        return binary
    except (OSError, subprocess.SubprocessError):
        return None
