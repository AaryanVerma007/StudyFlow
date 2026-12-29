"""Download only the pinned MiniLM encoder and tokenizer, with integrity checks."""

from pathlib import Path
from urllib.request import urlopen
import hashlib
import sys
from concurrent.futures import ThreadPoolExecutor

REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
BASE = "https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/" + REVISION + "/"
FILES = {
    "onnx/model_quint8_avx2.onnx": "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
}


def fetch(name):
    file = root / Path(name).name
    if file.is_file() and hashlib.sha256(file.read_bytes()).hexdigest() == FILES[name]:
        print("Already installed", file.name)
        return
    for attempt in range(3):
        try:
            with urlopen(BASE + name, timeout=60) as res:
                data = res.read(25000000)
            check = hashlib.sha256(data).hexdigest()
            if FILES[name] != check:
                raise ValueError("Unexpected file for " + name)
            partial = file.with_suffix(".part")
            partial.write_bytes(data)
            partial.replace(file)
            print("Verified", file.name, flush=True)
            return
        except OSError:
            if attempt == 2:
                raise


if __name__ == "__main__":
    root = (
        (Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent) / "local-ai" / "search"
    )
    root.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(fetch, FILES))
