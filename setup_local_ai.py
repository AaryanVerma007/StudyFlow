"""One-time Windows installation of StudyFlow's local model and signed inference runtime."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent / "local-ai"
MODEL = ROOT / "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
MODEL_URL = "https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/a06e946bb6b655725eafa393f4a9745d460374c9/Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
MODEL_HASH = "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597"
RUNTIME = ROOT / "ollama-0.40.26"
RUNTIME_URL = "https://github.com/ollama/ollama/releases/download/v0.40.26/ollama-windows-amd64.zip"
# The last 37.85 MB of the pinned ZIP includes the central directory and all
# the signed CPU and Vulkan components. Skip unrelated large CUDA packages.
CORE_RANGE = "1774199039-1812044672"
CORE_HASH = "05f33bb6c00a69d89e365cc2196cc7cb8c9321fd5053f7a9a76ea99ffd0f94f6"


def verify(path, digest):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == digest


def fetch(target, url, digest, byte_range=None):
    if target.exists():
        if verify(target, digest):
            return
        raise RuntimeError(f"Unexpected file at {target}. Move it aside and try again.")
    partial = target.with_suffix(target.suffix + ".part")
    options = ["--range", byte_range, "--max-filesize", "37845634"] if byte_range else ["--continue-at", "-"]
    if not partial.exists() or not verify(partial, digest):
        subprocess.run(["curl.exe", "--fail", "--location", "--progress-bar", "--retry", "3",
                        "--connect-timeout", "25", *options, "--output", str(partial), url], check=True)
        if not verify(partial, digest):
            raise RuntimeError(f"Download failed verification. Remove {partial.name} and try again.")
    partial.replace(target)


def install_runtime(archive):
    if not verify(archive, CORE_HASH):
        raise RuntimeError("Unexpected runtime checksum.")
    # Keep the model server, its dependencies and license files only.
    with zipfile.ZipFile(archive) as bundle:
        for item in bundle.infolist():
            if item.header_offset < 0 or item.is_dir() or not item.filename.startswith("lib/ollama/"):
                continue
            name = Path(item.filename.removeprefix("lib/ollama/"))
            if name.is_absolute() or name.drive or ".." in name.parts:
                raise RuntimeError("Unexpected archive path.")
            if not (name.suffix == ".dll" or name.name == "llama-server.exe" or "LICENSE" in name.name):
                continue
            dest = RUNTIME / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(item) as src, dest.open("wb") as dst:
                shutil.copyfileobj(src, dst)
    if not (RUNTIME / "llama-server.exe").is_file():
        raise RuntimeError("The runtime is incomplete.")


def main():
    if os.name != "nt" or sys.version_info < (3, 11):
        raise RuntimeError("Use Windows x64 and Python 3.11 or newer for this installer.")
    ROOT.mkdir(exist_ok=True)
    print("Preparing free local AI. The first setup downloads about 2.54 GB.", flush=True)
    core = ROOT / "ollama-core.zip"
    fetch(core, RUNTIME_URL, CORE_HASH, CORE_RANGE)
    install_runtime(core)
    core.unlink()
    print("Checking the Qwen3 4B model...", flush=True)
    fetch(MODEL, MODEL_URL, MODEL_HASH)
    print("Ready. Open StudyFlow or reload the page and select Professor.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.CalledProcessError, zipfile.BadZipFile) as exc:
        sys.exit(f"Setup could not finish. {exc}")
