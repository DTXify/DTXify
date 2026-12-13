#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Download the DTXify model weights into this folder (next to the app), with sha256 checks.

    python tools/fetch_models.py              # fetch whatever is missing or damaged
    python tools/fetch_models.py --check      # only report which files are present and valid
    python tools/fetch_models.py --source upstream   # (default) the projects' own download sites
    python tools/fetch_models.py --source release    # the DTXify GitHub Release (see RELEASE_BASE_URL)
    python tools/fetch_models.py --force      # download again even if the file is already valid

Files that are already present and match their sha256 are skipped, so it is safe to run again.
A download goes to a temporary file first and is only moved into place after the sha256 matches.
The portable Windows package already contains all three models; this script is for building from
source or for repairing a damaged copy. It uses only the Python standard library.

Licences: the ADTOF weights are CC BY-NC-SA 4.0 and the Demucs weights are, per their author,
for scientific (research) purposes only, so DTXify as distributed is for non-commercial use only.
beat_this final0 is MIT. See NOTICE.txt and LICENSES/THIRD_PARTY_LICENSES.txt.
"""
import argparse, hashlib, os, shutil, sys, urllib.error, urllib.request
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent

# GitHub Release v1.0.0 of github.com/DTXify/DTXify.
# Each model file must be uploaded to that
# Release under the asset name given in "release_asset" below (unchanged file, same sha256).
RELEASE_BASE_URL = "https://github.com/DTXify/DTXify/releases/download/v1.0.0"

DEMUCUS_SNAP = "models/huggingface/hub/models--adefossez--HTDemucs/snapshots/cbc8a9b1a87023b7fd74e7b3412e6321c0eab003"

MODELS = [
    {
        "name": "Demucs htdemucs weights (84 MB)",
        "dest": DEMUCUS_SNAP + "/955717e8.safetensors",
        "sha256": "d9fa14133cfcc034a6758923bb3a8ca9f8dfd0b582134643bbf83f72c17576dd",
        "upstream": "https://huggingface.co/adefossez/HTDemucs/resolve/main/955717e8.safetensors",
        "release_asset": "955717e8.safetensors",
    },
    {
        "name": "Demucs htdemucs model list (21 bytes)",
        "dest": DEMUCUS_SNAP + "/htdemucs.yaml",
        "sha256": "239c445d0b14454d541ad8bd9bb271c9e536d267e8a4625208744cbb2e7bb66c",
        "upstream": "https://huggingface.co/adefossez/HTDemucs/resolve/main/htdemucs.yaml",
        "release_asset": "htdemucs.yaml",
    },
    {
        "name": "ADTOF Frame-RNN weights, PyTorch port (3.6 MB)",
        "dest": "vendor/ADTOF-pytorch/src/adtof_pytorch/data/adtof_frame_rnn_pytorch_weights.pth",
        "sha256": "1bc986e596ec47ba0b44916f87cd4a39f0b2bec23596df3fb5d0e87749217320",
        "upstream": "https://raw.githubusercontent.com/xavriley/ADTOF-pytorch/main/src/adtof_pytorch/data/adtof_frame_rnn_pytorch_weights.pth",
        "release_asset": "adtof_frame_rnn_pytorch_weights.pth",
    },
    {
        "name": "beat_this final0 checkpoint (81 MB)",
        "dest": "models/torch/hub/checkpoints/beat_this-final0.ckpt",
        "sha256": "8c328b45f59d8dd3dff219253ff6a8d6482be57d0133a29140e2febbf8eb8331",
        "upstream": "https://cloud.cp.jku.at/public.php/dav/files/7ik4RrBKTS273gp/final0.ckpt",
        "release_asset": "beat_this-final0.ckpt",
    },
]
# Demucs also reads models/huggingface/hub/models--adefossez--HTDemucs/refs/main (text: the snapshot id).
REFS_MAIN = ("models/huggingface/hub/models--adefossez--HTDemucs/refs/main", "cbc8a9b1a87023b7fd74e7b3412e6321c0eab003")


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def is_valid(path, sha):
    return path.is_file() and sha256_of(path) == sha


def url_for(m, source):
    if source == "upstream":
        return m["upstream"]
    if "<OWNER>" in RELEASE_BASE_URL or "<REPO>" in RELEASE_BASE_URL or "<TAG>" in RELEASE_BASE_URL:
        sys.exit("RELEASE_BASE_URL in tools/fetch_models.py is still a placeholder. Use --source upstream, "
                 "or fill in the GitHub Release address first.")
    return RELEASE_BASE_URL.rstrip("/") + "/" + m["release_asset"]


def download(url, target, sha):
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".part")
    print(f"  downloading {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "DTXify-fetch-models"})
    h = hashlib.sha256()
    try:
        with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            while True:
                block = r.read(1 << 20)
                if not block:
                    break
                f.write(block); h.update(block); done += len(block)
                if total:
                    print(f"\r  {done / 1e6:7.1f} / {total / 1e6:.1f} MB", end="", flush=True)
            print()
    except (urllib.error.URLError, OSError) as e:
        tmp.unlink(missing_ok=True)
        raise SystemExit(f"  download failed: {e}")
    if h.hexdigest() != sha:
        tmp.unlink(missing_ok=True)
        raise SystemExit(f"  sha256 mismatch for {target.name}: got {h.hexdigest()}, expected {sha}. File discarded.")
    os.replace(tmp, target)


def ensure_refs_main():
    p = APP_DIR / REFS_MAIN[0]
    if not p.is_file() or p.read_text(encoding="utf-8").strip() != REFS_MAIN[1]:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(REFS_MAIN[1], encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Download DTXify model weights with sha256 verification.")
    ap.add_argument("--check", action="store_true", help="only report; download nothing")
    ap.add_argument("--force", action="store_true", help="download again even if the file is valid")
    ap.add_argument("--source", choices=("upstream", "release"), default="upstream")
    ap.add_argument("--only", choices=("demucs", "adtof", "beat_this"), help="fetch only one model")
    a = ap.parse_args(argv)
    bad = 0
    for m in MODELS:
        if a.only:
            key = m["dest"].lower()
            if not ((a.only == "demucs" and "htdemucs" in key) or (a.only == "adtof" and "adtof" in key)
                    or (a.only == "beat_this" and "beat_this" in key)):
                continue
        dest = APP_DIR / m["dest"]
        print(m["name"])
        if not a.force and is_valid(dest, m["sha256"]):
            print(f"  OK (present, sha256 matches): {m['dest']}")
            continue
        if a.check:
            print(f"  MISSING or DAMAGED: {m['dest']}")
            bad += 1
            continue
        if dest.exists():
            print("  present but sha256 differs - downloading again")
        download(url_for(m, a.source), dest, m["sha256"])
        print(f"  saved and verified: {m['dest']}")
    if not a.check:
        ensure_refs_main()
    print("All model files are present and verified." if bad == 0 else f"{bad} file(s) missing or damaged.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
