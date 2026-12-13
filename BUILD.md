# Building DTXify from source

The release build is made on **Linux** and cross-compiled for Windows. You need:

- Linux with bash, Python 3.10+ and pip
- `mingw-w64` (provides `x86_64-w64-mingw32-gcc` and `x86_64-w64-mingw32-windres`), `make`, `pkg-config`, `xz-utils`
- Internet access to download Python, the wheels, the ffmpeg sources and the model weights

## 1. Get the source

Clone the repository. The repository does **not** contain the Python runtime, the wheels, ffmpeg or the model weights (see step 5).

## 2. Embedded Python and wheels

Download the Windows embeddable Python (python-build-standalone, CPython 3.12.16, x86_64, "install_only", includes Tcl/Tk):

```bash
mkdir -p portable_work && cd portable_work
curl -L -o pbs.tar.gz "https://github.com/astral-sh/python-build-standalone/releases/download/20261208/cpython-3.12.16%2B20261208-x86_64-pc-windows-msvc-install_only.tar.gz"
mkdir -p py && tar -xzf pbs.tar.gz -C py        # gives portable_work/py/python
```

Install the pinned Windows wheels into `portable_work/sp` (no dependencies are resolved automatically; `constraints.txt` pins every package):

```bash
P="python3 -m pip install --no-deps --target sp --platform win_amd64 --python-version 3.12 --implementation cp --abi cp312 --only-binary=:all: --no-compile"
grep -v -E '^(torch|torchaudio|demucs)==' ../constraints.txt > req_all.txt
$P --index-url https://download.pytorch.org/whl/cpu torch==2.15.0 torchaudio==2.11.1
$P -r req_all.txt
$P demucs==4.1.0
cd ..
```

## 3. Minimal LGPL ffmpeg

```bash
cd tools/ffmpeg
curl -LO https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz
curl -LO https://downloads.xiph.org/releases/ogg/libogg-1.3.6.tar.xz
curl -LO https://downloads.xiph.org/releases/vorbis/libvorbis-1.3.7.tar.xz
./build.sh            # writes out-win/ffmpeg.exe
cd ../..
```

The sha256 values of the three tarballs are in `tools/ffmpeg/SOURCES.txt`. The build is configured without GPL parts (LGPL-2.1-or-later).

## 4. Launcher DTXify.exe

```bash
python3 tools/launcher/make_icons.py      # optional: rebuilds DTXify.ico from tools/launcher/icon_src.jpg
cd tools/launcher && ./build_exe.sh       # writes DTXify.exe in the repository root
cd ../..
```

## 5. Model weights

```bash
python3 tools/fetch_models.py             # downloads Demucs htdemucs, ADTOF and beat_this; sha256-checked; skips files already present
python3 tools/fetch_models.py --check     # only verify
```

By default the files come from the projects' own sites (Hugging Face, GitHub, JKU). `--source release` uses the DTXify GitHub Release v1.0.0 instead (`https://github.com/DTXify/DTXify/releases/download/v1.0.0`). The weights keep their own licences (ADTOF: CC BY-NC-SA 4.0; Demucs: research / non-commercial use only; beat_this: MIT).

## 6. Assemble the portable package and the repository copy

`tools/build_public.py` uses paths relative to the repository root (the folder above `tools/`), so it
runs the same way from a checkout and from an installed folder such as `C:\Grok Products\DTXify`.

```bash
python3 tools/build_public.py --list-repo          # files that belong in the git repository
python3 tools/build_public.py --export-repo DIR    # copy them into a fresh folder DIR (clean repo copy)
python3 tools/build_public.py --estimate           # size estimate of the portable zip
python3 tools/build_public.py                      # builds dist_release/DTXify-Windows-portable.zip
```

The portable zip needs the runtime next to the app: `python/` (embedded Python with the installed
packages), `models/`, `ffmpeg/ffmpeg.exe` and `DTXify.exe`. Both outputs leave out `_work/`, `backup*/`,
`settings.json`, `*.log`, `__pycache__/`, `UPDATE_README.txt` and the unused `opencc_*.txt` files.

## 7. Check the result

```bash
python3 tools/selftest_ui.py              # language strings, About text, saved language (no audio processing)
```

Then test the zip on a clean Windows 10/11 PC: extract, start `DTXify.exe`, chart one song you own, and check the four difficulties in DTXManiaNX.

## Release files

Attach to the GitHub Release v1.0.0: `DTXify-Windows-portable.zip`, `DTXify-ffmpeg-source.tar.gz` (the three source tarballs plus `build.sh`, the LGPL source offer), the model files `955717e8.safetensors`, `htdemucs.yaml`, `adtof_frame_rnn_pytorch_weights.pth` and `beat_this-final0.ckpt` (unchanged copies, so `tools/fetch_models.py --source release` can download them), and `SHA256SUMS.txt`.
