#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DTXify packaging helper.  Lives in tools/, so the repository root is the folder above it.

All paths are relative to that root, so it works from a checkout or from the installed folder
(for example C:\\Grok Products\\DTXify) on Windows, Linux or macOS. Standard library only.

    python tools/build_public.py --list-repo            show the files that belong in the git repository
    python tools/build_public.py --export-repo DIR      copy those files into DIR (a fresh, clean repo folder)
    python tools/build_public.py --estimate             estimate the portable Release zip size
    python tools/build_public.py                        build dist_release/DTXify-Windows-portable.zip

The portable zip (GitHub Release) contains the app plus the runtime: python/, models/, ffmpeg/ffmpeg.exe
and DTXify.exe. The git repository contains only source, small assets, licences and build scripts.
Neither ever contains: _work/, backup*/, settings.json, *.log, __pycache__/, *.pyc, UPDATE_README.txt,
opencc_*.txt, dist_release/, songs_out/ or any private material.
"""
import fnmatch, re, shutil, sys, zipfile, zlib, importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # repository root / installed DTXify folder
DIST = ROOT / "dist_release"

spec = importlib.util.spec_from_file_location("branding", ROOT / "branding.py")
br = importlib.util.module_from_spec(spec); spec.loader.exec_module(br)
APP_NAME, APP_ID = br.APP_NAME, br.APP_ID
TOP = APP_ID
ZIP_NAME = f"{APP_ID}-Windows-portable.zip"

# ---- what belongs in the git repository -------------------------------------------------
REPO_FILES = [
    ".gitignore", "README.md", "BUILD.md", "README.txt", "NOTICE.txt", "LICENSE.txt",
    "autochart_core.py", "gui.py", "i18n.py", "branding.py", f"{APP_ID}.ico",
    f"{APP_ID}.bat", f"{APP_ID}-debug.bat",
    "requirements.txt", "constraints.txt",
]
REPO_DIRS = ["kits/public", "LICENSES", "tools", "vendor", "vendor_overrides"]

# ---- never packaged, anywhere -------------------------------------------------------------
JUNK_DIRS = {"_work", "__pycache__", ".numba_cache", ".git", ".venv", "dist_release", "songs_out",
             "kits_personal", "kits_private", "human_charts", "DTXFiles"}
JUNK_NAMES = {"settings.json", "UPDATE_README.txt", "opencc_JPVariants.txt", "opencc_TSCharacters.txt",
              "sd7.wav", ".DS_Store", "Thumbs.db", "GITHUB_UPLOAD_GUIDE_zh.md"}
JUNK_GLOBS = ["backup*", "*_backup*", "*.log", "*.pyc", "*.pdb", "*.zip", "*.7z",
              "*.mp3", "*.ogg", "*.flac", "*.m4a", "*.dtx"]
PRIVATE_NAME = re.compile(r"kits_personal|kits_private|sd7\.wav|human_charts", re.I)

# Release-only runtime (kept in the portable zip, not in git)
RELEASE_ONLY_DIRS = {"python", "models", "ffmpeg"}
RELEASE_ONLY_NAMES = {f"{APP_ID}.exe"}
WEIGHT_SUFFIXES = {".pth", ".safetensors", ".ckpt"}


def is_junk(rel):
    parts = rel.split("/")
    if any(p in JUNK_DIRS or p.startswith("backup") for p in parts[:-1]):
        return True
    name = parts[-1]
    if name in JUNK_NAMES or name.startswith("backup"):
        return True
    return any(fnmatch.fnmatch(name.lower(), g) for g in JUNK_GLOBS)


def walk(base):
    base = ROOT / base
    if not base.is_dir():
        return
    for p in sorted(base.rglob("*")):
        if p.is_file() and not p.is_symlink():
            yield p, p.relative_to(ROOT).as_posix()


def repo_files():
    """Relative paths of the files that belong in the git repository."""
    out = []
    for f in REPO_FILES:
        if (ROOT / f).is_file():
            out.append(f)
    for d in REPO_DIRS:
        for p, rel in walk(d):
            if is_junk(rel):
                continue
            top = rel.split("/")[0]
            if top in RELEASE_ONLY_DIRS or p.suffix.lower() in WEIGHT_SUFFIXES:
                continue
            if rel.startswith("LICENSES/") and "GPL-3.0-ffmpeg" in rel:
                continue
            out.append(("vendor/" + rel[len("vendor_overrides/"):]) if rel.startswith("vendor_overrides/") else rel)
    return sorted(set(out))


def check_private(rels):
    bad = [r for r in rels if PRIVATE_NAME.search(r)]
    if bad:
        sys.exit("REFUSING: private material in the file list: " + ", ".join(bad))


def export_repo(dest):
    dest = Path(dest).resolve()
    if dest == ROOT or ROOT in dest.parents and dest.name in ("", "."):
        sys.exit("Choose an output folder outside the repository.")
    files = repo_files(); check_private(files)
    for rel in files:
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        src = ROOT / rel
        if rel.startswith("vendor/"):
            ov = ROOT / ("vendor_overrides/" + rel[len("vendor/"):])
            if ov.is_file():
                src = ov          # public-only replacement wins over the shared vendor copy
        elif not src.is_file() and rel.startswith("vendor/"):
            src = ROOT / ("vendor_overrides/" + rel[len("vendor/"):])
        shutil.copy2(src, target)
    print(f"repo copy: {len(files)} files -> {dest}")


# ---- portable Release zip -----------------------------------------------------------------
def portable_items():
    """(source path, archive name) for the portable zip."""
    items = []
    app = [f for f in REPO_FILES if f not in (".gitignore", "README.md", "BUILD.md", "requirements.txt", "constraints.txt")]
    app += [f"{APP_ID}.exe"]
    for f in app:
        if (ROOT / f).is_file():
            items.append((ROOT / f, f))
    # vendor_overrides first: public-only replacements win over the shared vendor copy
    ov = ROOT / "vendor_overrides"
    if ov.is_dir():
        for p, rel in walk("vendor_overrides"):
            if not is_junk(rel):
                items.append((p, "vendor/" + rel[len("vendor_overrides/"):]))
    for d in ("vendor", "models", "python", "kits/public", "LICENSES"):
        for p, rel in walk(d):
            if is_junk(rel) or (rel.startswith("LICENSES/") and "GPL-3.0-ffmpeg" in rel):
                continue
            items.append((p, rel))
    ff = ROOT / "ffmpeg" / "ffmpeg.exe"
    if ff.is_file():
        items.append((ff, "ffmpeg/ffmpeg.exe"))
    seen, out = set(), []
    for src, arc in items:
        if arc not in seen:
            seen.add(arc); out.append((src, arc))
    return out


def check_portable(items):
    arcs = [a for _, a in items]
    check_private(arcs)
    missing = [n for n in (f"{APP_ID}.exe", "gui.py", "autochart_core.py", "i18n.py", "python/python.exe",
                           "ffmpeg/ffmpeg.exe") if n not in arcs]
    if not any(a.endswith(".safetensors") for a in arcs):
        missing.append("models/.../955717e8.safetensors")
    if missing:
        sys.exit("Missing for the portable build: " + ", ".join(missing))


def estimate(items):
    total = sum(p.stat().st_size for p, _ in items)
    print(f"files={len(items)}  unzipped={total/1e6:.0f} MB  (GitHub release asset limit 2048 MB)")


def build_portable():
    items = portable_items(); check_portable(items)
    if "--estimate" in sys.argv:
        estimate(items); return
    DIST.mkdir(exist_ok=True)
    zp = DIST / ZIP_NAME
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as z:
        for src, arc in items:
            z.write(src, f"{TOP}/{arc}")
    print(f"{zp}  files={len(items)}  size={zp.stat().st_size/1e6:.0f} MB")


def main(argv):
    if "--list-repo" in argv:
        files = repo_files(); check_private(files)
        print("\n".join(files)); print(f"{len(files)} files")
    elif "--export-repo" in argv:
        i = argv.index("--export-repo")
        if i + 1 >= len(argv):
            sys.exit("Usage: --export-repo DIR")
        export_repo(argv[i + 1])
    elif "--estimate" in argv or not argv:
        build_portable()
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
