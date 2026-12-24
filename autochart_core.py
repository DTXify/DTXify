#!/usr/bin/env python3
"""DTX auto-chart prototype: mp3 -> DTXmania chart folder.

Pipeline: Demucs htdemucs (drums / no_drums) -> LUFS normalise drum stem ->
ADTOF-pytorch (5-class drum onsets) -> beat_this (beats/downbeats on full mix)
-> per-bar tempo map -> quantise -> write multi-difficulty .dtx + SET.def
+ BGM ogg + the public drum-kit wavs (kits/public).

Channel mapping follows TubeDTX scripts/midi_to_dtx.py (Apache-2.0) GM defaults:
36/35->13 BD, 38->12 SD, 42->11 HH, 47->14 HighTom, 49->16 Cymbal.

Difficulty thinning is calibrated on the official-quality reference
Zankyo Sanka Full (bsc/adv/ext/mstr): Master = full auto chart; Extreme /
Advanced / Basic are strict subsets aimed at the measured per-lane
retention ratios. File names and SET.def style follow that reference.

Each heavy step is cached in <out>/work so a re-run skips finished steps.
"""
from __future__ import annotations
import argparse, hashlib, json, math, os, re, shutil, subprocess, sys, time, zipfile
from pathlib import Path
import warnings
import numpy as np
import soundfile as sf
# pyloudnorm warns about clipped samples on the (deliberately loud) analysis drum track; harmless
warnings.filterwarnings("ignore", message=".*[Pp]ossible clipped samples.*")


class NoDrumsError(Exception):
    """Raised when ADTOF finds no drum hits at all (shown to the user without a traceback)."""

SR = 44100

# ---- offline environment: bundled models + vendored model code ------------------
APP_DIR = Path(__file__).resolve().parent
for _p in (APP_DIR / "vendor" / "ADTOF-pytorch" / "src", APP_DIR / "vendor" / "beat_this"):
    if _p.exists():
        sys.path.insert(0, str(_p))
_models = APP_DIR / "models"
if (_models / "huggingface").exists():
    os.environ["HF_HOME"] = str(_models / "huggingface")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
if (_models / "torch").exists():
    os.environ["TORCH_HOME"] = str(_models / "torch")
from branding import APP_NAME, APP_ID, AUTHOR
BRAND = AUTHOR     # written to the .dtx #COMMENT (author) field (branding.py: AUTHOR = APP_NAME)
# ADTOF label -> (DTX channel, wav id, name)
CLASS_MAP = {35: ("13", "04", "BD"), 38: ("12", "03", "SD"), 42: ("11", "02", "HH"),
             47: ("14", "05", "TT"), 49: ("16", "06", "CY")}
CH_TO_CLS = {v[0]: v[2] for v in CLASS_MAP.values()}
TOM_CH = ("14", "15", "17")  # V2: high / low / floor tom split by pitch
CH_TO_CLS.update({"15": "TT", "17": "TT", "18": "HH"})  # 18 = open hi-hat
PLAY_CH = ("11", "12", "13", "14", "15", "16", "17", "18")
B36 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

# Retention targets vs Master, measured on Zankyo Sanka Full (see README).
# Basic 27.6% / Adv 54.5% / Ext 72.1% of all notes.
RETAIN = {
    "basic":    {"BD": 0.104, "SD": 0.462, "HH": 0.216, "TT": 0.079, "CY": 0.592},
    "advanced": {"BD": 0.490, "SD": 0.627, "HH": 0.518, "TT": 0.292, "CY": 0.713},
    "extreme":  {"BD": 0.827, "SD": 0.729, "HH": 0.528, "TT": 0.921, "CY": 0.885},
}
DIFF_META = {
    "basic":    ("BASIC",    "bscfull.dtx", 1),
    "advanced": ("ADVANCED", "advfull.dtx", 2),
    "extreme":  ("EXTREME",  "extfull.dtx", 3),
    "master":   ("MASTER",   "mstrfull.dtx", 4),
}
DEFAULT_DIFFS = ["basic", "advanced", "extreme", "master"]


def b36(n):
    return B36[n // 36] + B36[n % 36]


_LOG = [lambda m: print(f"[{APP_NAME}] {m}", flush=True)]


def set_logger(fn):
    _LOG[0] = fn


def log(msg):
    _LOG[0](msg)


# ---------------------------------------------------------------- steps
def _ffmpeg_exe():
    # portable build: minimal audio-only LGPL ffmpeg in <app>/ffmpeg/
    for cand in (APP_DIR / "ffmpeg" / "ffmpeg.exe", APP_DIR / "ffmpeg" / "ffmpeg"):
        if cand.is_file():
            return str(cand)
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg")


def load_audio_any(path):
    """Decode mp3/wav/flac/ogg to float32 (n, ch).  soundfile first (no external tools),
    bundled ffmpeg as fallback for odd files (e.g. .m4a)."""
    try:
        x, sr = sf.read(str(path), dtype="float32", always_2d=True)
        return x, sr
    except Exception as e:
        exe = _ffmpeg_exe()
        if not exe:
            raise RuntimeError(f"cannot decode audio: {e}")
        r = subprocess.run([exe, "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2", "-ar", "44100", "-"],
                           capture_output=True, check=True)
        return np.frombuffer(r.stdout, dtype=np.float32).reshape(-1, 2).copy(), 44100


def write_ogg(path, data, sr):
    peak = float(np.max(np.abs(data))) if len(data) else 0.0
    if peak > 0.98:
        data = data * (0.98 / peak)
    try:
        # chunked: one big sf.write() segfaults libsndfile's Vorbis encoder on long files
        data = np.ascontiguousarray(data, dtype="float32")
        ch = 1 if data.ndim == 1 else data.shape[1]
        kw = dict(format="OGG", subtype="VORBIS")
        try:
            f = sf.SoundFile(str(path), "w", sr, ch, compression_level=0.45, **kw)
        except TypeError:
            f = sf.SoundFile(str(path), "w", sr, ch, **kw)
        with f:
            for i in range(0, len(data), 16384):
                f.write(data[i:i + 16384])
    except Exception:
        exe = _ffmpeg_exe()
        tmp = Path(str(path) + ".tmp.wav")
        sf.write(str(tmp), data, sr, subtype="FLOAT")
        subprocess.run([exe, "-v", "error", "-y", "-i", str(tmp), "-c:a", "libvorbis", "-q:a", "6", str(path)], check=True)
        tmp.unlink()


def step_separate(inp, work):
    d, nd = work / "drums.wav", work / "no_drums.wav"
    if d.exists() and nd.exists() and (work / "mix_decoded.wav").exists():
        return
    from demucs.api import Separator
    import torch
    torch.set_num_threads(max(1, os.cpu_count() or 2))
    x, sr = load_audio_any(inp)
    if x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)
    x = x[:, :2]
    sep = Separator(model="htdemucs", device="cpu", jobs=0, progress=False)
    origin, stems = sep.separate_tensor(torch.from_numpy(x.T.copy()), sr)
    drums = stems["drums"]
    rest = sum(v for k, v in stems.items() if k != "drums")
    sf.write(d, drums.numpy().T, sep.samplerate, subtype="FLOAT")
    sf.write(nd, rest.numpy().T, sep.samplerate, subtype="FLOAT")
    sf.write(work / "mix_decoded.wav", origin.numpy().T, sep.samplerate, subtype="FLOAT")


def step_normalise(work, lufs):
    out = work / "drums_norm.wav"
    if out.exists():
        return out
    import pyloudnorm as pyln
    x, sr = sf.read(work / "drums.wav")
    meter = pyln.Meter(sr)
    y = pyln.normalize.loudness(x, meter.integrated_loudness(x), lufs)
    sf.write(out, y, sr, subtype="FLOAT")
    return out


def step_transcribe(drum_wav, work, thresholds):
    out = work / "drums_adtof.mid"
    if not out.exists():
        from adtof_pytorch import transcribe_to_midi
        transcribe_to_midi(str(drum_wav), str(out), thresholds=thresholds, device="cpu")
    import pretty_midi
    pm = pretty_midi.PrettyMIDI(str(out))
    onsets = {k: [] for k in CLASS_MAP}
    for inst in pm.instruments:
        for n in inst.notes:
            p = 35 if n.pitch == 36 else n.pitch
            if p in onsets:
                onsets[p].append(n.start)
    return {k: sorted(v) for k, v in onsets.items()}


def step_beats(mix_wav, work):
    out = work / "beats.json"
    if not out.exists():
        from beat_this.inference import File2Beats
        beats, downbeats = File2Beats(checkpoint_path="final0", device="cpu", dbn=False)(str(mix_wav))
        out.write_text(json.dumps({"beats": list(map(float, beats)), "downbeats": list(map(float, downbeats))}), encoding="utf-8")
    j = json.loads(out.read_text(encoding="utf-8"))
    return np.array(j["beats"]), np.array(j["downbeats"])


def clean_beats(beats, downbeats):
    """Drop half-beat insertions (classic end-of-song double-time glitch).

    If a beat interval is ~half the median, the later stamp is treated as an
    extra and removed.  The same is applied to downbeats that split a bar in half.
    """
    beats = np.asarray(beats, dtype=float)
    downbeats = np.asarray(downbeats, dtype=float)
    if len(beats) < 8:
        return beats, downbeats
    ibi = float(np.median(np.diff(beats)))
    kept = [beats[0]]
    for t in beats[1:]:
        if t - kept[-1] < 0.65 * ibi:
            continue  # extra half-beat
        kept.append(t)
    beats2 = np.array(kept)
    if len(downbeats) < 4:
        return beats2, downbeats
    dbi = float(np.median(np.diff(downbeats)))
    kept_d = [downbeats[0]]
    for t in downbeats[1:]:
        if t - kept_d[-1] < 0.65 * dbi:
            continue
        kept_d.append(t)
    return beats2, np.array(kept_d)


# ---------------------------------------------------------------- tempo map
def build_bars(beats, downbeats, duration, meter=None):
    """Return bar boundary times (audio seconds, may start <0) and meter."""
    beats = np.asarray(beats)
    if meter is None:
        if len(downbeats) >= 3:
            counts = [np.sum((beats >= a - 1e-3) & (beats < b - 1e-3)) for a, b in zip(downbeats[:-1], downbeats[1:])]
            meter = int(np.bincount(counts).argmax()) if counts else 4
        else:
            meter = 4
        if meter not in (2, 3, 4, 5, 6, 7):
            meter = 4
    i0 = int(np.argmin(np.abs(beats - downbeats[0]))) if len(downbeats) else 0
    ibi = float(np.median(np.diff(beats)))
    clean = [beats[0]]
    for b in beats[1:]:
        gap = b - clean[-1]
        if gap < 0.5 * ibi:
            continue
        n = int(round(gap / ibi))
        for k in range(1, n):
            clean.append(clean[-1] + gap / n)
        clean.append(b)
    clean = np.array(sorted(set(np.round(clean, 6))))
    i0 = int(np.argmin(np.abs(clean - beats[i0])))
    first = clean[i0]
    loc = float(np.median(np.diff(clean[i0:i0 + meter + 1]))) if len(clean) > i0 + 2 else ibi
    bounds = [first]
    while bounds[0] > 0:
        bounds.insert(0, bounds[0] - meter * loc)
    k = i0
    while k + meter < len(clean):
        k += meter
        bounds.append(clean[k])
    loc = float(np.median(np.diff(clean[-meter - 1:]))) if len(clean) > meter else ibi
    while bounds[-1] < duration + 0.5:
        bounds.append(bounds[-1] + meter * loc)
    return np.array(bounds), meter


def tempo_plan(bounds, meter, mode, beats=None):
    """Choose constant or per-bar tempo.

    beat_this works at 50 fps (20 ms frames), so raw per-bar BPMs jitter by
    ~±1.5 % even for click-tight songs.  Auto mode fits a straight line through
    the (cleaned) beats and only goes per-bar when the residual is large.
    """
    idx = np.arange(len(bounds))
    inner = slice(1, -1) if len(bounds) > 4 else slice(None)
    slope, icpt = np.polyfit(idx[inner], bounds[inner], 1)
    if mode == "auto":
        if beats is not None and len(beats) > 8:
            bi = np.arange(len(beats)); p = np.polyfit(bi, beats, 1)
            resid = np.abs(beats - np.polyval(p, bi))
            mode = "const" if np.percentile(resid, 95) < 0.040 else "bar"
        else:
            mode = "const"
    if mode == "const":
        bpm = 60.0 * meter / slope
        dur = 60.0 * meter / bpm
        start = icpt
        while start > 0:
            start -= dur
        n = len(bounds)
        bounds = start + dur * np.arange(n)
        bpms = np.full(n - 1, bpm)
    else:
        durs = np.diff(bounds)
        if len(durs) >= 3:
            k = np.ones(3) / 3
            durs = np.convolve(np.pad(durs, 1, mode="edge"), k, mode="valid")
        bpms = 60.0 * meter / durs
        bounds = bounds[0] + np.concatenate([[0], np.cumsum(durs)])
    return bounds, bpms, mode


def refine_grid(bounds, bpms, meter, mode, onsets, slots):
    """Shift (and for constant tempo, slightly rescale) the grid so that BD/SD/HH
    onsets sit closest to grid lines.  Searches phase ±60 ms and tempo ±0.6 %."""
    arrs = [np.asarray(onsets.get(k, [])) for k in (35, 38, 42) if len(onsets.get(k, []))]
    if not arrs:  # no kick/snare/hat at all -> keep the beat_this grid as is
        return bounds, bpms
    pts = np.sort(np.concatenate(arrs))
    if len(pts) < 8:
        return bounds, bpms

    def cost(b):
        k = np.clip(np.searchsorted(b, pts, side="right") - 1, 0, len(b) - 2)
        frac = (pts - b[k]) / (b[k + 1] - b[k]) * slots
        d = np.abs(frac - np.round(frac)) * (b[k + 1] - b[k]) / slots
        return np.mean(np.minimum(d, 0.030))

    best = (cost(bounds), 0.0, 1.0)
    scales = np.linspace(0.994, 1.006, 61) if mode == "const" else [1.0]
    for sc in scales:
        for ph in np.arange(-0.060, 0.0605, 0.001):
            b = bounds[0] + ph + (bounds - bounds[0]) * sc
            c = cost(b)
            if c < best[0] - 1e-7:
                best = (c, ph, sc)
    _, ph, sc = best
    nb = bounds[0] + ph + (bounds - bounds[0]) * sc
    while nb[0] > 0:
        nb = np.concatenate([[nb[0] - (nb[1] - nb[0])], nb]); bpms = np.concatenate([[bpms[0]], bpms])
    if mode == "const":
        bpm = round(float(bpms[0]) / sc, 3)
        nb = nb[0] + 60.0 * meter / bpm * np.arange(len(nb)); bpms = np.full(len(nb) - 1, bpm)
    else:
        bpms = np.round(60.0 * meter / np.diff(nb), 3)
        nb = nb[0] + np.concatenate([[0], np.cumsum(60.0 * meter / bpms)])
    log(f"grid refine: phase {ph*1000:+.0f} ms, tempo x{sc:.4f}, mean dist {best[0]*1000:.1f} ms")
    return nb, bpms


def quantise(times, bounds, slots):
    out = []
    for t in times:
        k = int(np.searchsorted(bounds, t, side="right") - 1)
        k = min(max(k, 0), len(bounds) - 2)
        frac = (t - bounds[k]) / (bounds[k + 1] - bounds[k])
        s = int(round(frac * slots))
        if s >= slots:
            k, s = k + 1, s - slots
        out.append((k, s))
    return out


def dequantise(ks, bounds, slots):
    return [bounds[k] + (bounds[k + 1] - bounds[k]) * s / slots for k, s in ks]


# ---------------------------------------------------------------- thinning (calibrated on Zankyo Sanka Full)
def _role(slot, slots, meter):
    """Subdivision of a slot inside a bar: down / backbeat / beat / 8th / 16th.

    In 4/4 with 16 slots: 0=down, 4 and 12=backbeat (2 and 4), 8=beat 3,
    even slots=8th, odd=16th.
    """
    spb = max(1, slots // meter)
    if slot % slots == 0:
        return "down"
    if slot % spb == 0:
        beat = (slot // spb) % meter
        return "backbeat" if beat in (1, meter - 1) and meter == 4 else "beat"
    if spb >= 2 and slot % (spb // 2) == 0:
        return "8th"
    return "16th"


def _is_fill_tom(notes, idx, slots):
    """True if this tom has another tom within an 8th-note (part of a fill)."""
    (k, s), ch, _ = notes[idx]
    for j, ((k2, s2), ch2, _) in enumerate(notes):
        if j == idx or ch2 not in TOM_CH:
            continue
        d = abs((k2 * slots + s2) - (k * slots + s))
        if 0 < d <= slots // 8 or (slots >= 8 and 0 < d <= 2):
            return True
    return False


def _priority(cls, role, is_fill, diff):
    """Higher = keep longer.  Mirrors Zankyo Sanka: 16ths/ghosts drop first,
    backbeat snare and downbeat cymbals last; tom fills survive on Extreme
    but not Advanced/Basic; hats collapse to quarters then to beats 1+3."""
    if cls == "BD":
        return {"down": 50, "beat": 30, "backbeat": 25, "8th": 28, "16th": 8}[role]
    if cls == "SD":
        return {"down": 40, "backbeat": 50, "beat": 42, "8th": 28, "16th": 6}[role]
    if cls == "HH":
        if role in ("8th", "16th"):
            return 6 if diff == "extreme" else 2
        # Basic prefers beats 1 and 3 (down + mid-bar), not the backbeat
        if diff == "basic":
            return {"down": 50, "beat": 45, "backbeat": 10}.get(role, 5)
        return {"down": 48, "beat": 46, "backbeat": 46}.get(role, 8)
    if cls == "TT":
        if is_fill:
            return 40 if diff == "extreme" else 4  # fills kept on Ext, dropped below
        return {"down": 30, "beat": 20, "backbeat": 20, "8th": 14, "16th": 8}[role]
    if cls == "CY":
        return {"down": 50, "beat": 40, "backbeat": 42, "8th": 24, "16th": 6}[role]
    return 10


def thin_notes(notes, diff, slots, meter, master_notes=None):
    """Return a subset of `notes` for one difficulty.  Master = unchanged.

    Per-class quotas follow measured Zankyo Sanka retention ratios, always computed
    against the Master (full) count when `master_notes` is given, so cascading
    Extreme->Advanced->Basic still hits the original ratios.  Within a class,
    notes are kept by priority then by even spacing (so Basic kicks become
    phrase-accent downbeats rather than a clump at the start).
    """
    if diff == "master" or diff not in RETAIN:
        return list(notes)
    targets = RETAIN[diff]
    base = master_notes if master_notes is not None else notes
    master_count = count_by_class(base)
    fill_src = base  # fill detection is more stable on the full set
    # annotate
    items = []
    for i, n in enumerate(notes):
        (k, s), ch, wid = n
        cls = CH_TO_CLS.get(ch)
        if not cls:
            items.append((n, None, 0, False))
            continue
        role = _role(s, slots, meter)
        fill = (cls == "TT" and _is_fill_tom(fill_src, fill_src.index(n) if n in fill_src else i, slots))
        pri = _priority(cls, role, fill, diff)
        items.append((n, cls, pri, fill))

    kept = []
    for cls, tgt in targets.items():
        cands = [(n, pri) for n, c, pri, _ in items if c == cls]
        if not cands:
            continue
        quota = max(1, int(round(master_count[cls] * tgt))) if tgt > 0 else 0
        quota = min(quota, len(cands))
        # sort by priority desc, then pick with a spacing penalty
        cands.sort(key=lambda x: -x[1])
        picked = []
        used = []  # (bar, slot)
        while len(picked) < quota and cands:
            best_j, best_s = 0, -1e18
            for j, (n, pri) in enumerate(cands):
                (k, s), ch, wid = n
                t = k + s / slots
                space = min((abs(t - (uk + us / slots)) for uk, us in used), default=99.0)
                # prefer high priority; when thinning a lot, also prefer isolation
                score = pri * 10 + min(space, 4.0)
                if score > best_s:
                    best_s, best_j = score, j
            n, pri = cands.pop(best_j)
            picked.append(n)
            (k, s), _, _ = n
            used.append((k, s))
        kept.extend(picked)
    # stable order
    kept.sort(key=lambda n: (n[0][0], n[1], n[0][1]))
    return kept


# ---- levels: groove-based thinning for BASIC / ADVANCED (no backing drums any more) ----
# The BGM of every level is drumless, so a lower level must still carry a playable groove by
# itself: BD/SD backbone + a steady main pulse (closed/open hi-hat on the beat, crashes on the
# bar downbeat).  Only the chips that are in a level's chart will ever be heard on that level.
GROOVE_ROLES = {
    # BASIC: kick on 1+3, snare on 2+4, hi-hat on 1+3, crash on the bar downbeat; no toms
    "basic": {"BD": {"down", "beat"}, "SD": {"backbeat"}, "HH": {"down", "beat"},
              "CY": {"down"}, "TT": set()},
    # ADVANCED: quarter-note pulse on every instrument (hi-hat on all 4 beats) + tom fills
    "advanced": {"BD": {"down", "beat", "backbeat"}, "SD": {"down", "beat", "backbeat"},
                 "HH": {"down", "beat", "backbeat"}, "CY": {"down", "beat", "backbeat"},
                 "TT": {"down", "beat", "backbeat", "8th"}},
}


def thin_groove(notes, diff, slots, meter):
    """BASIC / ADVANCED: keep notes by role (grid position) so the level plays as a clean,
    regular groove.  Master/EXTREME are not touched here."""
    roles = {c: set(r) for c, r in GROOVE_ROLES[diff].items()}
    if meter != 4:  # no 2/4 backbeat concept: snare on every non-down beat, kick on the downbeat only
        roles["SD"] = {"beat", "backbeat"} if diff == "basic" else roles["SD"]
        roles["BD"] = {"down"} if diff == "basic" else roles["BD"]
    kept = []
    for i, n in enumerate(notes):
        (k, s), ch, wid = n
        cls = CH_TO_CLS.get(ch)
        if not cls:
            continue
        role = _role(s, slots, meter)
        if cls == "TT":
            # only real fills (another tom within an 8th), and only on ADVANCED
            if diff == "advanced" and role in roles["TT"] and _is_fill_tom(notes, i, slots):
                kept.append(n)
            continue
        if role in roles.get(cls, ()):
            kept.append(n)
    kept.sort(key=lambda n: (n[0][0], n[1], n[0][1]))
    return kept


# ---- physical limits: at one instant at most 2 hands + 2 feet ----
HAND_CH = ("11", "12", "14", "15", "16", "17", "18")   # HH, SD, HT, LT, CY, FT, HO  (LC/RD if ever present)
FOOT_CH = ("13", "1B")                                  # BD, left pedal
# keep-priority among hands (higher survives): snare backbone > accent cymbal/crash > toms > open hat > closed hat
HAND_PRI = {"12": 100, "16": 90, "1A": 90, "19": 60, "14": 76, "15": 75, "17": 74, "18": 72, "11": 70}
FOOT_PRI = {"13": 100, "1B": 50}
MAX_HANDS, MAX_FEET, CHORD_WINDOW_S = 2, 2, 0.030


def limit_chords(notes, bounds, slots, max_hands=MAX_HANDS, max_feet=MAX_FEET, window=CHORD_WINDOW_S):
    """Drop the lowest-priority notes of every instant that needs more than max_hands hand lanes
    or max_feet foot lanes (notes within `window` seconds count as one instant).
    Returns (kept_notes, report) where report = {chords, removed, removed_by_lane}."""
    hands, feet = set(HAND_CH) | {"1A", "19"}, set(FOOT_CH)
    tm = dequantise([n[0] for n in notes], bounds, slots)
    order = sorted(range(len(notes)), key=lambda i: tm[i])
    groups, cur, t0 = [], [], None
    for i in order:
        if cur and tm[i] - t0 > window:
            groups.append(cur); cur = []
        if not cur:
            t0 = tm[i]
        cur.append(i)
    if cur:
        groups.append(cur)
    drop, chords, by_lane = set(), 0, {}
    for g in groups:
        bad = False
        for lanes, cap, pri in ((hands, max_hands, HAND_PRI), (feet, max_feet, FOOT_PRI)):
            in_g = sorted({notes[i][1] for i in g if notes[i][1] in lanes}, key=lambda c: (-pri.get(c, 0), c))
            if len(in_g) > cap:
                bad = True
                lose = set(in_g[cap:])
                for i in g:
                    if notes[i][1] in lose:
                        drop.add(i); by_lane[notes[i][1]] = by_lane.get(notes[i][1], 0) + 1
        chords += bad
    kept = [n for i, n in enumerate(notes) if i not in drop]
    return kept, dict(chords=chords, removed=len(drop), removed_by_lane=by_lane)


def max_simultaneous(notes, bounds, slots, window=CHORD_WINDOW_S):
    """(max hand lanes, max foot lanes) over all instants (same ±window clustering as limit_chords)."""
    hands, feet = set(HAND_CH) | {"1A", "19"}, set(FOOT_CH)
    tm = dequantise([n[0] for n in notes], bounds, slots)
    order = sorted(range(len(notes)), key=lambda i: tm[i])
    mh = mf = 0; cur, t0 = [], None
    def flush(c):
        nonlocal mh, mf
        mh = max(mh, len({notes[i][1] for i in c if notes[i][1] in hands}))
        mf = max(mf, len({notes[i][1] for i in c if notes[i][1] in feet}))
    for i in order:
        if cur and tm[i] - t0 > window:
            flush(cur); cur = []
        if not cur:
            t0 = tm[i]
        cur.append(i)
    if cur:
        flush(cur)
    return mh, mf


def count_by_class(notes):
    c = {k: 0 for k in ("BD", "SD", "HH", "TT", "CY")}
    for (k, s), ch, wid in notes:
        if ch in CH_TO_CLS:
            c[CH_TO_CLS[ch]] += 1
    c["ALL"] = sum(c.values())
    return c


def dlevel_of(n_notes, n_music_bars):
    """DLEVEL 1–99 from notes per sounding bar.

    Fitted to Zankyo Sanka Full: 3.89→31, 7.55→52, 9.98→67, 13.75→79
    ≈ 5 * npb + 12.
    """
    npb = n_notes / max(1, n_music_bars)
    return int(min(99, max(1, round(5.0 * npb + 12))))


# ---------------------------------------------------------------- sounds
# ---------------------------------------------------------------- writers
def _encode_text(s):
    """Return bytes for a .dtx text file: always UTF-8 with BOM (read natively by DTXManiaNX)."""
    return s.encode("utf-8-sig")


def write_dtx(path, title, artist, bpms, meter, notes, slots, bgm_file, comment, dlevel,
              preview=None, preimage=None, wavs=None, auto_notes=()):
    """wavs: list of (wid, filename, volume).  auto_notes: optional [((bar, slot), wid)] written
    on the BGM lane (ch 01).  Since the level fix it is NOT used: thinned/dropped hits are never
    mixed back, so a level only sounds the chips that are in its own chart."""
    L = [f"#TITLE: {title}", f"#ARTIST: {artist}", f"#COMMENT: {comment}", f"#GENRE: {APP_NAME}",
         f"#BPM: {bpms[0]:.3f}", f"#DLEVEL: {dlevel}"]
    L += ([f"#PREVIEW: {preview}"] if preview else []) + ([f"#PREIMAGE: {preimage}"] if preimage else [])
    L += ["", f"#WAV01: {bgm_file}", "#VOLUME01: 100", "#BGMWAV: 01"]
    for wid, fname, vol in (wavs or []):
        L.append(f"#WAV{wid}: {fname}")
        if vol != 100:
            L.append(f"#VOLUME{wid}: {vol}")
    L.append("")
    uniq = []
    for b in bpms:
        if b not in uniq:
            uniq.append(b)
    if len(uniq) > 1295:
        raise SystemExit("too many BPM values")
    bpm_id = {b: b36(i + 1) for i, b in enumerate(uniq)}
    if len(uniq) > 1:
        L += [f"#BPM{bpm_id[b]}: {b:.3f}" for b in uniq] + [""]
    nbars = len(bpms)
    grid = {}
    for (k, s), ch, wid in notes:
        if 0 <= k < nbars:
            grid.setdefault((k, ch), {})[s] = wid
    layers = {}  # bar -> [ {slot: wid}, ... ]
    for (k, s), wid in auto_notes:
        if 0 <= k < nbars:
            ls = layers.setdefault(k, [])
            for lay in ls:
                if s not in lay:
                    lay[s] = wid; break
            else:
                ls.append({s: wid})
    for k in range(nbars):
        if meter != 4:
            L.append(f"#{k:03d}02: {meter / 4:.6g}")
        if k == 0:
            L.append("#00001: 01")
        for lay in layers.get(k, []):
            L.append(f"#{k:03d}01: " + "".join(lay.get(i, "00") for i in range(slots)))
        if len(uniq) > 1 and (k == 0 or bpms[k] != bpms[k - 1]):
            L.append(f"#{k:03d}08: {bpm_id[bpms[k]]}")
        for ch in PLAY_CH:
            cells = grid.get((k, ch))
            if cells:
                L.append(f"#{k:03d}{ch}: " + "".join(cells.get(i, "00") for i in range(slots)))
    path.write_bytes(_encode_text("\r\n".join(L) + "\r\n"))


# ---------------------------------------------------------------- V4 studio kits
# Public edition: the only kit is kits/public (*.wav + kit.json), NOT slices of the song. hh/hho/bd/tt/lt/ft/cy are
# one-shots synthesised by DTXify; sd_pub.wav is a CC0 1.0 TR-808 snare one-shot (TidalCycles repackage of the
# Michael Fischer recording) plus a DTXify-synthesised body and wire tail. See kits/public/kit.json and NOTICE.txt.
# Per hit: sample = kit sample of the class (HH split closed/half/open, toms split HT/LT/FT),
# velocity = several #WAV ids that reuse one sample file with different #VOLUME.
TOM_CH = ("14", "15", "17")
KIT_DEFAULT = "public"   # public edition: the only kit
LEVELS = {"bd": 5, "sd": 5, "hhc": 4, "hhh": 3, "hho": 3, "ht": 3, "lt": 3, "ft": 3, "crash": 3}
TOM_KEY = {"14": "ht", "15": "lt", "17": "ft"}
OPEN_DB, HALF_DB = -6.0, -12.0   # hat sustain (min HF envelope before the next hit, rel. to peak)
CY_AS_HAT_DB = -14.0             # a "cymbal" that dies this fast is really an open hat


LANES = ("bd", "sd", "hhc", "hhh", "hho", "ht", "lt", "ft", "crash", "rd")
LANE_ALIAS = {"cy": "crash", "ride": "rd", "hh_closed": "hhc", "hh_half": "hhh", "hh_open": "hho",
              "closed": "hhc", "half": "hhh", "open": "hho", "kick": "bd", "snare": "sd"}
LEVELS = {**LEVELS, "rd": 3}


def _to_stereo_44k(x, sr):
    if x.ndim == 1:
        x = np.stack([x, x], 1)
    elif x.shape[1] == 1:
        x = np.repeat(x, 2, 1)
    else:
        x = x[:, :2]
    if int(sr) != 44100 and len(x) > 1:
        n = int(round(len(x) * 44100 / sr))
        t = np.linspace(0, 1, len(x), endpoint=False)
        t2 = np.linspace(0, 1, max(n, 1), endpoint=False)
        x = np.stack([np.interp(t2, t, x[:, c]) for c in range(2)], 1)
    return x.astype("float32")


def _read_sample(path, gain=1.0):
    x, sr = sf.read(path, dtype="float32", always_2d=True)
    x = _to_stereo_44k(x, sr) * float(gain)
    return x


def install_public_chips(song_dir, cstats):
    """Copy the static public-kit wavs into the song folder (no re-encode, so sha256 matches kits/public)."""
    for src, name in cstats["static_files"]:
        shutil.copy2(src, Path(song_dir) / name)


# ---- public kit: the only kit in the public edition; C/D is sd_pub.wav ----
PUBLIC_KIT_DIR = APP_DIR / "kits" / "public"
PUBLIC_KIT_FILES = ("hh.wav", "hho.wav", "bd.wav", "tt.wav", "lt.wav", "ft.wav", "cy.wav", "sd_pub.wav")


def public_available():
    return all((PUBLIC_KIT_DIR / f).is_file() for f in PUBLIC_KIT_FILES)


def public_file_table():
    """Ordered (stem, volume, src_path) copied bit-exactly into the song folder."""
    d = PUBLIC_KIT_DIR
    return [
        ("hh", 70, d / "hh.wav"),
        ("sd_pub", 100, d / "sd_pub.wav"),
        ("bd", 100, d / "bd.wav"),
        ("tt", 85, d / "tt.wav"),
        ("cy", 50, d / "cy.wav"),   # cymbal lowered vs snare (was 70)
        ("hho", 100, d / "hho.wav"),
        ("lt", 100, d / "lt.wav"),
        ("ft", 100, d / "ft.wav"),
    ]


def public_of_lane():
    return {"bd": "bd", "sd": "sd_pub", "hhc": "hh", "hhh": "hh", "hho": "hho",
            "ht": "tt", "lt": "lt", "ft": "ft", "crash": "cy", "rd": "cy"}


def _spec(x, sr, pre=0.002, dur=0.15):
    m = x.mean(axis=1) if x.ndim == 2 else x
    m = m[:int(dur * sr)]
    if len(m) < 128:
        return None
    sp = np.abs(np.fft.rfft(m * np.hanning(len(m)), n=16384)); f = np.fft.rfftfreq(16384, 1 / sr)
    sel = (f >= 60) & (f <= 16000); w = sp[sel] ** 1.0; cs = np.cumsum(w)
    cen = float((f[sel] * w).sum() / max(w.sum(), 1e-12)); roll = float(f[sel][np.searchsorted(cs, 0.85 * cs[-1])])
    return np.log2(cen), np.log2(roll)


def _band_peaks_db(drums, sr, hits):
    from scipy.signal import butter, sosfilt
    m = drums.mean(axis=1)
    bands = {"BD": ("lowpass", 200), "SD": ("bandpass", (180, 3500)), "TT": ("lowpass", 700),
             "HH": ("highpass", 5000), "CY": ("highpass", 4000)}
    filt = {c: sosfilt(butter(4, f, b, fs=sr, output="sos"), m) for c, (b, f) in bands.items()}
    out = []
    for h in hits:
        a = int(max(0, h["t"] - 0.003) * sr); y = filt[h["cls"]][a:a + int(0.04 * sr)]
        out.append(20 * np.log10(float(np.abs(y).max()) + 1e-6) if len(y) else -120.0)
    return np.array(out)


def classify_hats(drums, sr, hits):
    """For HH / CY hits: closed 'c', half 'h', open 'o' (or a fast-dying 'CY' -> 'o' hat) from how long the
    high-frequency tail stays up before the next hit of ANY class.  Too-close hits count as closed."""
    from scipy.signal import butter, sosfilt
    hp = sosfilt(butter(4, 3000, "highpass", fs=sr, output="sos"), drums.mean(axis=1))
    hop = int(0.005 * sr)
    env = np.array([np.abs(hp[i:i + hop]).max() for i in range(0, len(hp) - hop, hop)]) + 1e-9
    allt = np.sort([h["t"] for h in hits])
    res = {}
    for i, h in enumerate(hits):
        if h["cls"] not in ("HH", "CY"):
            continue
        j = np.searchsorted(allt, h["t"] + 0.02); gap = (allt[j] - h["t"]) if j < len(allt) else 1.0
        look = min(0.45, gap - 0.01)
        k = int(h["t"] / 0.005); pk = env[k:k + 6].max() if k < len(env) else 1.0
        if look < 0.11 or k >= len(env):
            res[i] = "c" if h["cls"] == "HH" else "CY"; continue
        a, b = int((h["t"] + 0.05) / 0.005), int((h["t"] + look) / 0.005)
        m = 20 * np.log10(env[a:b + 1].min() / pk)
        if h["cls"] == "HH":
            res[i] = "o" if m > OPEN_DB and look >= 0.2 else "h" if m > HALF_DB and look >= 0.14 else "c"
        else:
            res[i] = "o" if (m < CY_AS_HAT_DB and look >= 0.3) else "CY"
    return res



class PublicKitError(RuntimeError):
    """The bundled public drum kit (kits/public) is missing or incomplete."""


def build_chips(drums, sr, hits, max_wav=1294, log_fn=None):
    """-> (chips, chip_of, chan_of, stats).  Public edition: always the public kit (kits/public),
    C/D = sd_pub.wav.  No other drum-sound synthesis and no fallback: if the public kit files are missing,
    PublicKitError is raised."""
    note = log_fn or log
    if not public_available():
        missing = [f for f in PUBLIC_KIT_FILES if not (PUBLIC_KIT_DIR / f).is_file()]
        raise PublicKitError("The public drum kit is missing or incomplete (kits/public: "
                             + ", ".join(missing) + "). Please re-extract the " + APP_NAME + " package.")
    static_mode = True   # static public-kit wavs

    n = len(hits); T = np.array([h["t"] for h in hits])
    pdb = _band_peaks_db(drums, sr, hits)
    hat = classify_hats(drums, sr, hits)
    tom_idx = [i for i, h in enumerate(hits) if h["cls"] == "TT"]
    tom_ch = {}
    if tom_idx:
        cen = np.array([(_spec(drums[int(max(0, T[i] - 0.002) * sr):int((T[i] + 0.1) * sr)], sr) or (0, 0))[0] for i in tom_idx])
        if len(tom_idx) >= 3:
            lo, hi = np.percentile(cen, [100 / 3, 200 / 3])
            for i, cv in zip(tom_idx, cen):
                tom_ch[i] = "14" if cv > hi else ("15" if cv > lo else "17")
        else:
            tom_ch = {i: "14" for i in tom_idx}
    key_of, chan_of = [None] * n, {}
    for i, h in enumerate(hits):
        c = h["cls"]
        if c == "BD":
            key_of[i] = "bd"
        elif c == "SD":
            key_of[i] = "sd"
        elif c == "TT":
            key_of[i] = TOM_KEY[tom_ch[i]]; chan_of[i] = tom_ch[i]
        elif c == "HH" or (hat.get(i) == "o" and not static_mode):
            t = hat.get(i, "c")
            key_of[i] = {"c": "hhc", "h": "hhh", "o": "hho"}[t]
            if t == "o":
                chan_of[i] = "18"
        else:
            key_of[i] = "crash"
    # public kit
    table = public_file_table()
    arrays = {stem: _read_sample(src, 1.0) for stem, vol, src in table}
    of_lane = public_of_lane()
    chips = [(arrays[stem] * (vol / 100.0)).astype("float32") for stem, vol, _ in table]
    fidx = {stem: j for j, (stem, _, _) in enumerate(table)}
    chip_of = [fidx[of_lane[k]] for k in key_of]
    per = {}
    for k in sorted(set(key_of), key=lambda k: list(LEVELS).index(k) if k in LEVELS else 99):
        per[k] = dict(hits=sum(1 for x in key_of if x == k), levels=1, vol=[v for st, v, _ in table if st == of_lane[k]][:1] or [100])
    hc = sum(1 for k in key_of if k == "hhc"); hh_ = sum(1 for k in key_of if k == "hhh"); ho = sum(1 for k in key_of if k == "hho")
    note(f"C/D snare: sd_pub.wav (CC0 TR-808 + {APP_NAME} synthesis)")
    stats = dict(kit="public", public=True, ext="wav", kit_distance={}, overlay=[], wav=len(chips),
                 files=[st for st, _, _ in table], vols=[v for _, v, _ in table], per=per,
                 samples={st: arrays[st] for st, _, _ in table},
                 static_files=[(src, f"{st}.wav") for st, _, src in table],
                 local_snare=False, hat={"closed": hc, "half": hh_, "open": ho, "cy_to_open": 0}, kit_meta={})
    return chips, chip_of, chan_of, stats


def _kmeans_merge(feats, k, iters=25):  # kept: unused in V3, reserved if a song ever exceeds the #WAV cap
    n = len(feats)
    if k >= n:
        return np.arange(n)
    f = (feats - feats.mean(0)) / (feats.std(0) + 1e-9)
    order = np.argsort(f[:, 0]); cen = f[order[np.linspace(0, n - 1, k).astype(int)]].copy()
    for _ in range(iters):
        lab = np.argmin(((f[:, None, :] - cen[None]) ** 2).sum(-1), 1)
        for j in range(k):
            if np.any(lab == j):
                cen[j] = f[lab == j].mean(0)
    lab = np.argmin(((f[:, None, :] - cen[None]) ** 2).sum(-1), 1)
    rep_of = np.arange(n)
    for j in np.unique(lab):
        idx = np.where(lab == j)[0]
        med = idx[np.argmin(((f[idx] - cen[j]) ** 2).sum(-1))]
        rep_of[idx] = med
    return rep_of


def _lufs(x, sr):
    import pyloudnorm as pyln
    return float(pyln.Meter(sr).integrated_loudness(x if x.ndim == 2 else x[:, None]))


def _crest_db(x):
    return float(20 * np.log10(np.abs(x).max() / (np.sqrt((x ** 2).mean()) + 1e-12) + 1e-12))


def soft_limit(x, sr, thr=0.93):
    """Peak limiter (5 ms look-around, 60 ms smoothing) so the loudness-matched BGM/chips
    do not clip; only touches the rare peaks above ~-1 dBFS."""
    from scipy.ndimage import maximum_filter1d, minimum_filter1d, uniform_filter1d
    pk = maximum_filter1d(np.abs(x).max(axis=1), int(0.005 * sr) + 1)
    g = np.minimum(1.0, thr / np.maximum(pk, 1e-9))
    if g.min() >= 1.0:
        return x
    w = int(0.06 * sr)
    g = uniform_filter1d(minimum_filter1d(g, 2 * w + 1), w + 1)
    return (x * g[:, None]).astype("float32")


# ---------------------------------------------------------------- v1.0.2 backing-track loudness (quiet vocals fix)
# Old behaviour: the gain matched the simulated mix (accompaniment + public drum chips) to the original song, but only
# the accompaniment was scaled.  The public chips are loud, so for quiet originals the accompaniment (and the vocals in
# it) was cut by up to ~11 dB.  Now:
#   * the accompaniment gain is never negative (the accompaniment is never turned down);
#   * if the accompaniment is quieter than BGM_TARGET_LUFS it is raised towards that target, limited by a true-peak
#     ceiling (BGM_TP_CEIL_DBTP) and by BGM_MAX_BOOST_DB (a look-ahead limiter is used only if the ceiling is exceeded);
#   * if the public drum chips are then louder, relative to the accompaniment, than the original drums were relative to
#     the original accompaniment (plus DRUM_KIT_ALLOW_DB for the deliberately punchy public kit), the drum chips are
#     lowered through the .dtx #VOLUMExx values (never below DRUM_VOL_MIN_PCT of their normal value); the accompaniment
#     is not touched again.  The kit wav files stay bit-exact copies of kits/public.
#   * pre.ogg (song preview) gets the same gain as bgm.ogg.
BGM_TARGET_LUFS = -14.0     # unified accompaniment loudness target
BGM_TP_CEIL_DBTP = -1.0     # true-peak ceiling
BGM_MAX_BOOST_DB = 12.0     # never boost more than this
DRUM_BALANCE = True         # False = keep the normal drum #VOLUME values
DRUM_KIT_ALLOW_DB = 6.0     # public kit may be this much louder (rel. to accompaniment) than the original drums
DRUM_TRIM_MAX_DB = 12.0     # largest drum reduction
DRUM_VOL_MIN_PCT = 25       # a drum #VOLUME never goes below this percentage of its normal value


def _true_peak_db(x):
    from scipy.signal import resample_poly
    if len(x) == 0:
        return -120.0
    up = resample_poly(np.asarray(x, dtype="float64"), 4, 1, axis=0)
    return float(20 * np.log10(np.abs(up).max() + 1e-12))


def plan_bgm_gain(bgm, sr):
    """-> (gain, info).  gain >= 1 always; bgm * gain aims at BGM_TARGET_LUFS with true peak <= ceiling."""
    l_b = _lufs(bgm, sr)
    tp_b = _true_peak_db(bgm)
    info = dict(lufs_bgm_before=round(l_b, 2), tp_bgm_before=round(tp_b, 2), target_lufs=BGM_TARGET_LUFS)
    if not np.isfinite(l_b) or l_b >= BGM_TARGET_LUFS:
        info.update(boost_db=0.0, limited_by="none" if np.isfinite(l_b) else "silent")
        return 1.0, info
    want = BGM_TARGET_LUFS - l_b
    head = BGM_TP_CEIL_DBTP - tp_b          # boost allowed by the true-peak ceiling
    boost = max(0.0, min(want, head, BGM_MAX_BOOST_DB))
    lim = "target" if boost >= want - 1e-6 else ("true_peak" if head <= BGM_MAX_BOOST_DB else "max_boost")
    info.update(boost_db=round(boost, 2), limited_by=lim)
    return float(10 ** (boost / 20)), info


def limit_true_peak(x, sr, ceil_db=None):
    """Look-ahead peak limiter (uses soft_limit) that also holds the 4x true peak at ceil_db."""
    ceil_db = BGM_TP_CEIL_DBTP if ceil_db is None else ceil_db
    y = x
    for margin in (0.2, 0.5, 1.0):
        if _true_peak_db(y) <= ceil_db + 0.05:
            break
        y = soft_limit(y, sr, thr=float(10 ** ((ceil_db - margin) / 20)))
    tp = _true_peak_db(y)
    if tp > ceil_db + 0.05:
        y = (y * float(10 ** ((ceil_db - tp) / 20))).astype("float32")
    return y


def drum_bus(n, ch, chips, place, sr):
    out = np.zeros((n, ch), dtype="float32")
    for t, ci in place:
        a = int(round(t * sr)); x = chips[ci]
        if a < 0 or a >= n:
            continue
        m = min(len(x), n - a); out[a:a + m] += x[:m]
    return out


def plan_drum_trim(drums_orig, nodrums_orig, chips, place, bgm_after, sr):
    """-> (trim_db <= 0, info): kit drums vs new accompaniment, compared with original drums vs original accompaniment."""
    info = {}
    try:
        db = drum_bus(len(bgm_after), bgm_after.shape[1], chips, place, sr)
        n = min(len(drums_orig), len(db), len(nodrums_orig))
        l_kit, l_bgm = _lufs(db[:n], sr), _lufs(bgm_after[:n], sr)
        l_dr, l_nd = _lufs(drums_orig[:n], sr), _lufs(nodrums_orig[:n], sr)
        info.update(lufs_kit_drums=round(l_kit, 2), lufs_bgm_after=round(l_bgm, 2),
                    lufs_orig_drums=round(l_dr, 2), lufs_nodrums=round(l_nd, 2))
        if not DRUM_BALANCE or not all(np.isfinite(v) for v in (l_kit, l_bgm, l_dr, l_nd)):
            info.update(drum_trim_db=0.0)
            return 0.0, info
        rel_kit = l_kit - l_bgm
        rel_allowed = (l_dr - l_nd) + DRUM_KIT_ALLOW_DB
        trim = min(0.0, max(-DRUM_TRIM_MAX_DB, rel_allowed - rel_kit))
        info.update(rel_kit_db=round(rel_kit, 2), rel_allowed_db=round(rel_allowed, 2), drum_trim_db=round(trim, 2))
        return float(trim), info
    except Exception as e:  # never fail a chart because of the balance check
        info.update(drum_trim_db=0.0, drum_balance_error=str(e))
        return 0.0, info


# ---------------------------------------------------------------- backing-track repair (no-note stretches)
# Demucs sometimes files drum-like non-drum instruments (an intro, a synth riser...) under "drums".  The chart has
# no notes there, so the drumless backing track would be missing them.  In every stretch longer than
# BGM_GAP_MIN_S seconds where NO difficulty has a note (including the intro and the outro) the backing track is
# swapped for the original mix, with BGM_GAP_FADE_S cross-fades placed INSIDE the stretch.  Outside the stretches the
# backing is untouched, and no drums are ever restored where any chart has a note.
BGM_GAP_RESTORE = True    # False = old behaviour (plain drumless backing)
BGM_GAP_MIN_S = 1.0       # shortest note-free stretch that gets the original mix (seconds)
BGM_GAP_FADE_S = 0.08     # cross-fade length, inside the stretch, finishing before the next note (seconds)
BGM_GAP_ALIGN_MAX_DB = -12.0  # residual of original vs (drumless + drums) must be below this, else the repair is skipped


def backing_alignment_db(mix, bgm, drums):
    """Residual of  mix - (drumless + drums)  relative to mix, in dB (very negative when the stems are sample-aligned)."""
    n = min(len(mix), len(bgm), len(drums))
    if n < 1 or mix.shape[1] != bgm.shape[1] or drums.shape[1] != bgm.shape[1]:
        return 0.0
    m = mix[:n].astype("float64")
    r = m - (bgm[:n].astype("float64") + drums[:n].astype("float64"))
    return float(20 * np.log10((np.sqrt(np.mean(r * r)) + 1e-12) / (np.sqrt(np.mean(m * m)) + 1e-12)))


def backing_gap_regions(note_lo, note_hi, total_s, min_gap=None):
    """Note-free stretches [(start_s, end_s)] longer than min_gap.  note_lo/note_hi = earliest/latest time of each
    note over ALL difficulties (detected and quantised time), so a stretch never touches a drum hit."""
    min_gap = BGM_GAP_MIN_S if min_gap is None else min_gap
    regs, cur = [], 0.0
    for lo, hi in sorted(zip(map(float, note_lo), map(float, note_hi))):
        if lo - cur > min_gap:
            regs.append((cur, lo))
        cur = max(cur, hi)
    if total_s - cur > min_gap:
        regs.append((cur, float(total_s)))
    return regs


def restore_backing_gaps(bgm, src, sr, regions, fade_s=None):
    """Copy of bgm with each region replaced by src (same layout and gain), cross-fading inside the region.
    Samples outside the regions are returned bit-identical."""
    fade_s = BGM_GAP_FADE_S if fade_s is None else fade_s
    out = bgm.copy()
    total = len(bgm)
    F = int(round(fade_s * sr))
    for a, c in regions:
        ia, ic = max(0, int(round(a * sr))), min(total, int(round(c * sr)))
        L = ic - ia
        if L <= 2:
            continue
        f = max(0, min(F, L // 2))
        w = np.ones(L, dtype="float32")
        if f > 0 and ia > 0:
            w[:f] = 0.5 - 0.5 * np.cos(np.pi * np.arange(f) / f)
        if f > 0 and ic < total:
            w[L - f:] = 0.5 + 0.5 * np.cos(np.pi * np.arange(f) / f)
        out[ia:ic] = bgm[ia:ic] * (1 - w)[:, None] + src[ia:ic] * w[:, None]
    return out


def render_mix(bgm, chips, placements, sr):
    """bgm in audio time; placements: [(audio_time, chip_index)]."""
    out = bgm.copy()
    for t, ci in placements:
        a = int(round(t * sr)); x = chips[ci]
        if a < 0 or a >= len(out):
            continue
        m = min(len(x), len(out) - a); out[a:a + m] += x[:m]
    return out


def write_setdef(path, title, diffs):
    """Write SET.def in the Zankyo Sanka reference style: UTF-16 LE with BOM,
    space (not colon) after the tag, CRLF, blank line between entries,
    labels BASIC/ADVANCED/EXTREME/MASTER, files bscfull.dtx etc.

    Official docs also allow Shift-JIS or UTF-8 and a `#TITLE:` colon form;
    we follow a reference chart.
    """
    lines = [f"#TITLE {title}"]
    for d in diffs:
        label, fname, _ = DIFF_META[d]
        lines += ["", f"#L{DIFF_META[d][2]}LABEL {label}", f"#L{DIFF_META[d][2]}FILE {fname}"]
    # The L-number should be 1..n in order of the diffs list (easiest first).
    # Rebuild properly in case the caller skipped a level.
    lines = [f"#TITLE {title}"]
    for i, d in enumerate(diffs, 1):
        label, fname, _ = DIFF_META[d]
        lines += ["", f"#L{i}LABEL {label}", f"#L{i}FILE {fname}"]
    path.write_bytes(("\r\n".join(lines) + "\r\n").encode("utf-16"))  # LE + BOM


# ---------------------------------------------------------------- main
def parse_diffs(s):
    if s is None or s.strip().lower() in ("on", "auto", "all", "default"):
        return list(DEFAULT_DIFFS)
    if s.strip().lower() in ("off", "none", "master"):
        # off = single full chart, still written as mstrfull + SET.def with one level
        if s.strip().lower() == "master" or s.strip().lower() in ("off", "none"):
            if s.strip().lower() in ("off", "none"):
                return ["master"]
            return ["master"]
    parts = [p.strip().lower() for p in s.split(",") if p.strip()]
    aliases = {"bsc": "basic", "bas": "basic", "adv": "advanced", "ext": "extreme",
               "mstr": "master", "mas": "master"}
    out = []
    for p in parts:
        p = aliases.get(p, p)
        if p not in DIFF_META:
            raise SystemExit(f"unknown difficulty {p!r}; use basic,advanced,extreme,master")
        if p not in out:
            out.append(p)
    # easiest-first like the reference (L1=BASIC ... L4=MASTER)
    order = {d: i for i, d in enumerate(DEFAULT_DIFFS)}
    out.sort(key=lambda d: order[d])
    return out or list(DEFAULT_DIFFS)


def folder_name(title):
    s = "".join(c if c.isalnum() or c in "-_ " else "_" for c in title).strip()
    return s or "song"


# ---------------------------------------------------------------- Windows-version additions
def pick_preview(mono, sr, bar_times=None, length=18.0):
    """Pick the loudest ~18 s window (chorus heuristic) in the 12%..85% part of the song,
    snapped to the nearest bar line.  Returns (start_s, end_s)."""
    dur = len(mono) / sr
    if dur <= length + 4:
        return 0.0, dur
    hop = int(0.05 * sr)
    nfr = len(mono) // hop
    rms = np.sqrt((mono[:nfr * hop].reshape(nfr, hop) ** 2).mean(axis=1))
    w = int(length / 0.05)
    cs = np.concatenate([[0.0], np.cumsum(rms)])
    score = (cs[w:] - cs[:-w]) / w
    starts = np.arange(len(score)) * 0.05
    mask = (starts >= 0.12 * dur) & (starts <= max(0.12 * dur, dur - length - 0.05 * dur))
    if not mask.any():
        mask = np.ones(len(score), bool)
    t0 = float(starts[np.where(mask)[0][np.argmax(score[mask])]])
    if bar_times is not None and len(bar_times):
        bt = np.asarray(bar_times)
        t0 = float(bt[np.argmin(np.abs(bt - t0))])
    t0 = min(max(0.0, t0), max(0.0, dur - length))
    return t0, min(dur, t0 + length)


def make_zip(song_dir, zip_path):
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(song_dir.rglob("*")):
            if p.is_file():
                z.write(p, Path(song_dir.name) / p.relative_to(song_dir))



# ---------------------------------------------------------------------------
# DTXManiaNX direct install: settings, folder detection, collision-safe move, song-list cache refresh
# ---------------------------------------------------------------------------
SETTINGS_FILE = APP_DIR / "settings.json"          # next to the app, UTF-8 JSON
CACHE_FILES = ("songlist.db", "songs.db")          # in the DTXManiaNX exe folder (CEnumSongs.cs:82-83)


class DTXRootError(Exception):
    """The DTXManiaNX folder is missing or invalid (user-facing message)."""


def _child_dir(folder, name):
    try:
        for p in Path(folder).iterdir():
            if p.is_dir() and p.name.lower() == name.lower():
                return p
    except OSError:
        pass
    return None


def _has_nx_exe(folder):
    try:
        for p in Path(folder).iterdir():
            n = p.name.lower()
            if p.is_file() and n.endswith(".exe") and (n.startswith("dtxmanianx") or n.startswith("dtxmaniagr")):
                return True
    except OSError:
        pass
    return False


def detect_dtx(picked):
    """Accept the DTXManiaNX folder (exe and/or DTXFiles inside) or the DTXFiles folder itself.
    Returns (nx_root, dtxfiles) or raises DTXRootError."""
    p = Path(str(picked).strip().strip('"')).expanduser()
    if not p.is_dir():
        raise DTXRootError(f"The folder does not exist:\n{p}")
    if p.name.lower() == "dtxfiles":
        return p.parent.resolve(), p.resolve()
    df = _child_dir(p, "DTXFiles")
    if df is not None:
        return p.resolve(), df.resolve()
    if _has_nx_exe(p):
        raise DTXRootError("A DTXManiaNX program was found here, but there is no DTXFiles folder inside:\n"
                           f"{p}\nPlease choose the DTXManiaNX folder that contains the DTXFiles folder.")
    raise DTXRootError("This does not look like a DTXManiaNX folder:\n"
                       f"{p}\nPlease choose the DTXManiaNX folder (it contains DTXManiaNX*.exe / DTXManiaGR.exe and a "
                       "DTXFiles folder), or choose the DTXFiles folder itself.")


def load_settings():
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8-sig"))
    except Exception:
        return {}


def save_dtx_root(picked):
    root, dtxfiles = detect_dtx(picked)
    s = load_settings(); s["dtx_root"] = str(root)
    SETTINGS_FILE.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    return root, dtxfiles


def get_saved_dtx():
    """(nx_root, dtxfiles) from settings.json, or None if not set / no longer valid."""
    v = load_settings().get("dtx_root")
    if not v:
        return None
    try:
        return detect_dtx(v)
    except DTXRootError:
        return None


def resolve_dtx_root(cli_value=None):
    """CLI --dtx-root wins (and is remembered); otherwise the saved folder. Raises DTXRootError if none."""
    if cli_value:
        return save_dtx_root(cli_value)
    saved = get_saved_dtx()
    if saved:
        return saved
    raise DTXRootError("No DTXManiaNX folder is set yet. Start the app once and pick your DTXManiaNX folder, "
                       "or pass --dtx-root \"<DTXManiaNX folder>\".")


def staging_dir():
    d = APP_DIR / "_work" / "staging"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _free_name(parent, name):
    cand, i = parent / name, 2
    while cand.exists():
        cand = parent / f"{name} ({i})"; i += 1
    return cand


def install_song(stage_song_dir, dtxfiles):
    """Move the finished song folder into DTXFiles without ever overwriting or deleting an existing song."""
    dtxfiles = Path(dtxfiles)
    for _ in range(50):
        dest = _free_name(dtxfiles, Path(stage_song_dir).name)
        try:
            dest.mkdir()                      # reserve the name atomically
        except FileExistsError:
            continue
        try:
            for item in sorted(Path(stage_song_dir).iterdir()):
                shutil.move(str(item), str(dest / item.name))
        except Exception:
            raise
        shutil.rmtree(stage_song_dir, ignore_errors=True)
        return dest
    raise DTXRootError(f"Could not find a free song folder name in {dtxfiles}")


def nx_running():
    """True if a DTXManiaNX / DTXManiaGR process is running (Windows tasklist)."""
    if os.name != "nt":
        return False
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=15,
                             creationflags=0x08000000).stdout.lower()
    except Exception:
        return False
    return any(l.lstrip('"').startswith(("dtxmanianx", "dtxmaniagr")) for l in out.splitlines())


def refresh_song_cache(nx_root):
    """Rename songlist.db / songs.db in the NX root to *.bak (never delete) so NX rebuilds its song list."""
    notes = []
    for name in CACHE_FILES:
        p = Path(nx_root) / name
        if not p.is_file():
            continue
        bak = _free_name(Path(nx_root), name + ".bak")
        try:
            p.rename(bak)
            notes.append(f"Renamed {name} -> {bak.name} (DTXManiaNX will rebuild its song list on the next start)")
        except OSError as e:
            notes.append(f"Could not rename {name} ({e}). Close DTXManiaNX and rename/delete it manually so the new song appears.")
    return notes


def finish_install(stage_song_dir, dtx_root_arg):
    """Returns dict(song_dir, nx_root, dtxfiles, cache_notes, nx_running)."""
    root, dtxfiles = resolve_dtx_root(dtx_root_arg)
    dest = install_song(stage_song_dir, dtxfiles)
    running = nx_running()
    notes = refresh_song_cache(root)
    log(f"Installed into DTXFiles: {dest}")
    for n in notes:
        log(n)
    if running:
        log("DTXManiaNX is running: please close and restart it so the new song appears.")
    return {"song_dir": str(dest), "nx_root": str(root), "dtxfiles": str(dtxfiles), "cache_notes": notes, "nx_running": running}

def _safe_folder(name):
    s = "".join(c for c in name if c not in '<>:"/\\|?*' and ord(c) >= 32).strip().rstrip(". ")
    return s or "song"


def run(audio, out_dir=None, title=None, artist="", banner=None,
        difficulties="basic,advanced,extreme,master", grid=16, bpm_mode="auto",
        lufs=-8.0, lead_bars=1, no_refine=False, thresholds="0.22,0.24,0.32,0.22,0.30",
        make_zip_file=True, work_dir=None, log_fn=None, progress_fn=None,
        loudness_match=True, max_wav=1294, preimage_default="banner.jpg",
        dtx_root=None, cleanup_work=None):
    """GUI-independent core.  Returns dict(song_dir, zip, meta)."""
    if log_fn:
        set_logger(log_fn)
    TOTAL = 8

    def P(i, text):
        log(text)
        if progress_fn:
            progress_fn(i, TOTAL, text)

    if not public_available():   # public edition: fail early, no fallback kit
        missing = [f for f in PUBLIC_KIT_FILES if not (PUBLIC_KIT_DIR / f).is_file()]
        raise PublicKitError("The public drum kit is missing or incomplete (kits/public: "
                             + ", ".join(missing) + "). Please re-extract the " + APP_NAME + " package.")
    inp = Path(audio).resolve()
    if not inp.exists():
        raise FileNotFoundError(str(inp))
    staging = out_dir is None
    out = staging_dir() if staging else Path(out_dir).resolve(); out.mkdir(parents=True, exist_ok=True)
    if work_dir:
        work = Path(work_dir)
    else:
        key = hashlib.md5(f"{inp.name}|{inp.stat().st_size}".encode()).hexdigest()[:8]
        work = APP_DIR / "_work" / f"{_safe_folder(inp.stem)[:40]}_{key}"
    work.mkdir(parents=True, exist_ok=True)
    # titles / artists are written as typed, UTF-8 with BOM (.dtx) / UTF-16 LE with BOM (SET.def)
    native_title = (title or "").strip() or inp.stem
    native_artist = (artist or "").strip() or "Unknown"
    title_w, artist_w = native_title, native_artist
    diffs = parse_diffs(difficulties)
    timings = json.loads((work / "timings.json").read_text(encoding="utf-8")) if (work / "timings.json").exists() else {}

    def timed(name, fn, *args):
        t0 = time.time(); r = fn(*args); dt = time.time() - t0
        if dt > 0.5 or name not in timings:
            timings[name] = round(dt, 2)
        (work / "timings.json").write_text(json.dumps(timings, indent=1), encoding="utf-8")
        return r

    P(1, "1/8 Separating drums and accompaniment (Demucs, slowest step; the first run takes a few minutes)...")
    timed("1_demucs", step_separate, inp, work)
    P(2, "2/8 Normalising the drum-track loudness...")
    drum_in = work / "drums.wav" if lufs == 0 else timed("2_lufs", step_normalise, work, lufs)
    P(3, "3/8 Detecting drum hits (ADTOF)...")
    th = [float(x) for x in thresholds.split(",")]
    onsets = timed("3_adtof", step_transcribe, drum_in, work, th)
    for lab in CLASS_MAP:
        onsets.setdefault(lab, [])
    if sum(len(v) for v in onsets.values()) == 0:
        raise NoDrumsError("No drum hits were detected in this song (no kick, snare, hi-hat, toms or cymbals), so no drum chart can be made.\n"
                           "It may be a vocal-only or instrument-only song, or the drums may be too quiet. Please try another song with clearly audible drums.")
    P(4, "4/8 Detecting beats and BPM (beat_this)...")
    beats, downbeats = timed("4_beat_this", step_beats, work / "mix_decoded.wav", work)
    beats_raw, down_raw = beats.copy(), downbeats.copy()
    beats, downbeats = clean_beats(beats, downbeats)

    P(5, "5/8 Computing the tempo map and quantising notes...")
    t0 = time.time()
    duration = sf.info(work / "no_drums.wav").duration
    bounds, meter = build_bars(beats, downbeats, duration)
    bounds, bpms, mode = tempo_plan(bounds, meter, bpm_mode, beats)
    slots = grid * meter // 4
    if not no_refine:
        bounds, bpms = refine_grid(bounds, bpms, meter, mode, onsets, slots)
    lead_dur = sum(60.0 * meter / bpms[0] for _ in range(lead_bars))
    shift = lead_dur - bounds[0]
    bounds_c = np.concatenate([bounds[0] - lead_dur + np.cumsum([0] + [60.0 * meter / bpms[0]] * lead_bars)[:-1], bounds])
    bpms_c = np.concatenate([[bpms[0]] * lead_bars, bpms])
    chart, hits, seen = {}, [], set()
    for lab, ts in onsets.items():
        ch, wid, name = CLASS_MAP[lab]
        for t, (k, s) in zip(ts, quantise(ts, bounds_c, slots)):
            if k >= 0 and (k, s, ch) not in seen:
                seen.add((k, s, ch)); hits.append(dict(t=float(t), cls=name, ks=(k, s), ch=ch))
        chart[name] = dequantise(sorted({h["ks"] for h in hits if h["ch"] == ch}), bounds_c, slots)

    folder = _safe_folder(native_title)
    song_dir = _free_name(out, folder) if staging else out / folder   # staging: never reuse an old folder
    song_dir.mkdir(exist_ok=True)
    for pat in ("c[0-9][0-9][0-9][0-9]_*.wav", "*.ogg", "bd.wav", "sd*.wav",
                "hh.wav", "hho.wav", "tt.wav", "lt.wav", "ft.wav", "cy.wav"):
        for old in song_dir.glob(pat):
            if old.name.lower() not in ("bgm.ogg", "pre.ogg"):
                old.unlink()
    drums, dsr = sf.read(work / "drums.wav", dtype="float32", always_2d=True)
    chips, chip_of, tier, cstats = build_chips(drums, dsr, hits, max_wav=max_wav)
    notes, ext = [], {}
    for i, h in enumerate(hits):
        ch = tier.get(i, h["ch"]); wid = b36(chip_of[i] + 2)
        notes.append((h["ks"], ch, wid)); ext[(h["ks"], ch)] = h["t"]
    notes.sort(key=lambda n: (n[0][0], n[1], n[0][1]))
    det_t = ext   # detected audio time of each note (kept for the backing-track repair; "ext" is reused below)
    detail = ", ".join(f"{k}×{v['levels']}" for k, v in cstats["per"].items())
    log(f"Drum kit: {cstats['kit']}; {len(cstats['samples'])} sample files, velocity layers {detail}, {cstats['wav']} drum #WAV in total; "
        f"hi-hat closed/half/open = {cstats['hat']['closed']}/{cstats['hat']['half']}/{cstats['hat']['open']} (cymbals turned into open hi-hat: {cstats['hat']['cy_to_open']})")

    P(6, "6/8 Writing the backing track bgm.ogg, preview pre.ogg and cover image...")
    ogg = song_dir / "bgm.ogg"
    mix, msr = sf.read(work / "mix_decoded.wav", dtype="float32", always_2d=True)
    p0, p1 = pick_preview(mix.mean(axis=1), msr, bounds, 18.0)
    bgm, sr = sf.read(work / "no_drums.wav", dtype="float32", always_2d=True)
    n = min(len(bgm), len(drums))
    bgm = bgm[:n].copy()          # drumless stem: the BGM of every difficulty, MASTER included
    _al = backing_alignment_db(mix[:n], bgm, drums[:n]) if (BGM_GAP_RESTORE and msr == sr) else 0.0   # stems sample-aligned with the original?
    # chips play at the quantised chart time (dequantised back to audio time)
    notes, lim_master = limit_chords(notes, bounds_c, slots)   # max 2 hands + 2 feet, also on MASTER
    qt = {}
    for (ks, ch, wid) in notes:
        qt[(ks, ch)] = float(dequantise([ks], bounds_c, slots)[0])
    place = [(qt[(ks, ch)], int(wid_to_int(wid)) - 2) for ks, ch, wid in notes]
    gain, rep = 1.0, {}
    rend = render_mix(bgm, chips, place, sr)
    m_n = min(len(mix), len(rend))
    nd_orig = bgm.copy()          # drumless stem before any gain (reference for the drum balance)
    if loudness_match:
        # v1.0.2: never turn the accompaniment down; raise a quiet accompaniment towards BGM_TARGET_LUFS
        c0, c1 = int(p0 * sr), min(int(p1 * sr), m_n)
        rep.update(lufs_orig=round(_lufs(mix[c0:c1], sr), 2), lufs_render_before=round(_lufs(rend[c0:c1], sr), 2))
        gain, ginfo = plan_bgm_gain(bgm, sr)
        rep.update(ginfo)
    bgm = bgm * gain
    if not loudness_match:
        bgm = soft_limit(bgm, sr)
    elif _true_peak_db(bgm) > BGM_TP_CEIL_DBTP:
        bgm = limit_true_peak(bgm, sr)
    if not cstats.get("public"):  # public-kit static wavs stay bit-exact (no gain on the chips)
        chips = [soft_limit(c * gain, sr) if np.abs(c).max() * gain > 0.93 else c * gain for c in chips]
    rend = render_mix(bgm, chips, place, sr)
    drum_trim_db = 0.0
    if loudness_match and DRUM_BALANCE and cstats.get("public") and gain > 1.0 + 1e-6:   # only after a boost
        drum_trim_db, dinfo = plan_drum_trim(drums[:n], nd_orig[:n], chips, place, bgm, sr)
        rep.update(dinfo)
    a0, a1 = int(p0 * sr), min(int(p1 * sr), m_n)
    rep.update(gain_db=round(20 * np.log10(gain), 2),
               climax_lufs_orig=round(_lufs(mix[a0:a1], sr), 2), climax_lufs_render=round(_lufs(rend[a0:a1], sr), 2),
               climax_crest_orig=round(_crest_db(mix[a0:a1]), 2), climax_crest_render=round(_crest_db(rend[a0:a1]), 2),
               song_lufs_render=round(_lufs(rend[:m_n], sr), 2))
    log(f"BGM: all difficulties (MASTER included) use the drumless backing track bgm.ogg; "
        f"overall gain {rep['gain_db']} dB"
        + (f" (accompaniment {rep.get('lufs_bgm_before')} LUFS, target {BGM_TARGET_LUFS} LUFS, limited by {rep.get('limited_by')})" if loudness_match else "")
        + f"; climax loudness: original {rep['climax_lufs_orig']} / output {rep['climax_lufs_render']} LUFS")
    pad = np.zeros((int(round(shift * sr)), bgm.shape[1]), dtype="float32")
    # repair source = the original mix at the same gain; applied in step 7 once the notes of every difficulty are known
    bgm_fix_src = None
    if BGM_GAP_RESTORE:
        if msr == sr and len(mix) >= n and mix.shape[1] == bgm.shape[1] and _al <= BGM_GAP_ALIGN_MAX_DB:
            bgm_fix_src = mix[:n] * gain
            if not loudness_match:
                bgm_fix_src = soft_limit(bgm_fix_src, sr)
            elif _true_peak_db(bgm_fix_src) > BGM_TP_CEIL_DBTP:
                bgm_fix_src = limit_true_peak(bgm_fix_src, sr)
        else:
            log(f"BGM repair skipped: the original and the stems are not aligned (residual {_al:.1f} dB)")
    (work / "bgm_shift.txt").write_text(f"{float(shift):.10f}", encoding="utf-8")
    wav_table = []
    install_public_chips(song_dir, cstats)  # static public wavs, sha256-identical to kits/public
    drum_vol_scale = 10 ** (drum_trim_db / 20)
    drum_vols_written = []
    for j in range(len(chips)):
        v = int(cstats["vols"][j])
        if drum_trim_db < -0.05:
            v = max(int(round(v * DRUM_VOL_MIN_PCT / 100.0)), int(round(v * drum_vol_scale)), 1)
        drum_vols_written.append(v)
        wav_table.append((b36(j + 2), f"{cstats['files'][j]}.{cstats['ext']}", v))
    rep.update(drum_trim_db=round(float(drum_trim_db), 2), drum_volumes=drum_vols_written,
               drum_volumes_default=[int(v) for v in cstats["vols"][:len(chips)]])
    if drum_trim_db < -0.05:
        log(f"Drum balance: public drum chips lowered by {-drum_trim_db:.2f} dB via #VOLUME "
            f"({rep['drum_volumes_default']} -> {drum_vols_written})")
    seg = mix[int(p0 * msr):int(p1 * msr)].copy()
    nin, nout = min(len(seg), int(0.3 * msr)), min(len(seg), int(1.2 * msr))
    seg[:nin] *= np.linspace(0, 1, nin)[:, None]; seg[-nout:] *= np.linspace(1, 0, nout)[:, None]
    if loudness_match and gain > 1.0:   # preview at the same gain as bgm.ogg
        seg = seg * gain
        if _true_peak_db(seg) > BGM_TP_CEIL_DBTP:
            seg = limit_true_peak(seg, msr)
    rep.update(pre_gain_db=round(20 * float(np.log10(gain)), 2) if loudness_match else 0.0)
    write_ogg(song_dir / "pre.ogg", seg, msr)
    preimage = None
    if banner and Path(banner).exists():
        for old in song_dir.glob("banner.*"):
            old.unlink()
        ext = Path(banner).suffix.lower()
        if ext in (".jpg", ".jpeg", ".png", ".bmp"):
            preimage = "banner" + ext
            shutil.copyfile(banner, song_dir / preimage)
        else:
            try:
                from PIL import Image
                Image.open(banner).convert("RGB").save(song_dir / "banner.png")
                preimage = "banner.png"
            except Exception as e:
                log(f"Cover image format not usable ({ext}): {e}")

    if not preimage:
        have = sorted(song_dir.glob("banner.*"))
        preimage = have[0].name if have else preimage_default
    P(7, "7/8 Writing the .dtx files and SET.def...")
    n_music_bars = max(1, len(bpms_c) - lead_bars)
    # Levels: every level is derived from the (chord-limited) MASTER notes, then limited again.
    # BASIC/ADVANCED are groove-based (BD/SD backbone + hi-hat/cymbal pulse); EXTREME keeps the
    # calibrated quota thinning.  No dropped hit is ever mixed into a BGM.
    raw = {"master": list(notes)}
    raw["extreme"] = thin_notes(notes, "extreme", slots, meter, master_notes=notes)
    raw["advanced"] = thin_groove(notes, "advanced", slots, meter)
    raw["basic"] = thin_groove(notes, "basic", slots, meter)
    charts, limiter = {}, {"master": dict(lim_master)}
    for d in ("extreme", "advanced", "basic"):
        charts[d], limiter[d] = limit_chords(raw[d], bounds_c, slots)
    charts["master"] = notes
    # backing-track repair: no-note stretches get the original mix (see BGM_GAP_*), then write the backing track(s)
    gap_regions = []
    if bgm_fix_src is not None:
        _lo, _hi = [], []
        for _d in ("master", "extreme", "advanced", "basic"):
            for _ks, _ch, _w in charts[_d]:
                _t = [x for x in (det_t.get((_ks, _ch)), qt.get((_ks, _ch))) if x is not None]
                if not _t:
                    _t = [float(dequantise([_ks], bounds_c, slots)[0])]
                _lo.append(min(_t)); _hi.append(max(_t))
        gap_regions = backing_gap_regions(_lo, _hi, len(bgm) / sr)
        if gap_regions:
            bgm = restore_backing_gaps(bgm, bgm_fix_src, sr, gap_regions)
        log(f"BGM repair: {len(gap_regions)} note-free stretch(es) ({sum(c - a for a, c in gap_regions):.1f} s, each > {BGM_GAP_MIN_S:g} s) use the original mix" if gap_regions else "BGM repair: no note-free stretch longer than " + f"{BGM_GAP_MIN_S:g} s")
    write_ogg(ogg, np.concatenate([pad, bgm]), sr)
    levels, counts, prev_lv = {}, {}, 0
    for d in diffs:
        subset = charts[d]
        lv = dlevel_of(count_by_class(subset)["ALL"], n_music_bars)
        if lv <= prev_lv:
            lv = prev_lv + 8
        lv = min(99, lv); prev_lv = lv
        levels[d] = lv; counts[d] = count_by_class(subset)
        mh, mf = max_simultaneous(subset, bounds_c, slots)
        limiter[d].update(max_hands=mh, max_feet=mf, bgm="bgm.ogg")
        write_dtx(song_dir / DIFF_META[d][1], title_w, artist_w, list(bpms_c), meter, subset, slots,
                  limiter[d]["bgm"], BRAND, lv, preview="pre.ogg", preimage=preimage, wavs=wav_table)
        log(f"{DIFF_META[d][0]}: DLEVEL {lv}, notes {counts[d]['ALL']}; max simultaneous: {mh} hands, {mf} feet; "
            f"over-limit instants {limiter[d]['chords']}, removed {limiter[d]['removed']} notes {limiter[d]['removed_by_lane']}; BGM {limiter[d]['bgm']}")
    write_setdef(song_dir / "SET.def", native_title, diffs)
    leftover = song_dir / "score.dtx"
    if leftover.exists():
        leftover.unlink()
    chart_end = float(bounds_c[len(bpms_c)]) if len(bounds_c) > len(bpms_c) else float(bounds_c[-1])
    meta = {"meter": meter, "bpm_mode": mode, "bpm_first": float(bpms_c[0]), "bpm_min": float(np.min(bpms)),
            "bpm_max": float(np.max(bpms)), "bars": int(len(bpms_c)), "bgm_shift_s": float(shift), "bgm_gap_regions": [[round(a, 3), round(c, 3)] for a, c in gap_regions],
            "audio_duration_s": float(duration), "chart_span_s": float(chart_end - bounds_c[0]),
            "preview_s": [round(p0, 2), round(p1, 2)], "difficulties": diffs, "dlevel": levels, "counts": counts,
            "title": title_w, "artist": artist_w, "native_title": native_title, "preimage": preimage,
            "beats_cleaned": [int(len(beats_raw)), int(len(beats)), int(len(down_raw)), int(len(downbeats))],
            "chips": {k: v for k, v in cstats.items() if k not in ("samples", "static_files")}, "mix": {k_: (float(v_) if isinstance(v_, (np.floating, float)) else v_) for k_, v_ in rep.items()},
            "toms": {c: sum(1 for n_ in notes if n_[1] == c) for c in TOM_CH}, "limiter": limiter,
            "hh_open_notes": sum(1 for n_ in notes if n_[1] == "18")}
    (work / "chart_meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    (work / "raw_onsets.json").write_text(json.dumps({CLASS_MAP[k][2]: v for k, v in onsets.items()}), encoding="utf-8")
    (work / "chart_onsets_audio_time.json").write_text(json.dumps(chart), encoding="utf-8")
    timings["5_dtx_write"] = round(time.time() - t0, 2)
    (work / "timings.json").write_text(json.dumps(timings, indent=1), encoding="utf-8")

    zpath = None
    install = None
    if staging:
        P(8, "8/8 Copying the song into DTXManiaNX's DTXFiles folder...")
        install = finish_install(song_dir, dtx_root)
        song_dir = Path(install["song_dir"])
    elif make_zip_file:
        make_zip(song_dir, out / f"{folder}.zip")
        zpath = out / f"{folder}.zip"
    if progress_fn:
        progress_fn(TOTAL, TOTAL, "Done")
    log(f"Done: {song_dir}")
    # v1.0.2: the song is written (and installed / zipped) successfully -> remove this song's _work subfolder.
    # Any error before this point raises, so a failed or unfinished song keeps its folder.
    if (cleanup_work_enabled() if cleanup_work is None else bool(cleanup_work)):
        cleanup_song_work(work)
    res = {"song_dir": str(song_dir), "zip": str(zpath) if zpath else None, "meta": meta}
    if install:
        res.update(install)
    return res



# ---------------------------------------------------------------- v1.0.2: remove a song's own _work subfolder after success
CLEANUP_WORK_KEY = "cleanup_work_after_success"   # settings.json, default on (a missing key means on)


def cleanup_work_enabled():
    """settings.json "cleanup_work_after_success": missing, unreadable or not a bool/recognised string = on."""
    try:
        v = load_settings().get(CLEANUP_WORK_KEY, True)
    except Exception:
        return True
    if isinstance(v, str):
        return v.strip().lower() not in ("0", "false", "off", "no")
    if v is None:
        return True
    return bool(v)


def cleanup_song_work(work, log_fn=None):
    """Delete this song's own subfolder of _work after a successful run.  Never raises.
    Only a folder strictly inside <app>/_work is deleted: never _work itself, never _work/staging,
    never anything outside _work (e.g. a --work-dir elsewhere), never settings.json."""
    note = log_fn or log
    try:
        root = (APP_DIR / "_work").resolve()
        w = Path(work)
        target = w.resolve()
        if target == root or root not in target.parents:
            return False
        if target.parent == root and target.name.lower() == "staging":
            return False
        if w.is_symlink() or not target.is_dir():
            return False
        errors = []

        def _onerror(func, path, exc_info):
            errors.append(f"{path}: {exc_info[1]}")

        shutil.rmtree(target, onerror=_onerror)
        if target.exists() or errors:
            note(f"Cleanup: could not fully delete the temporary folder {target.name} ({errors[0] if errors else 'still present'}); it was kept.")
            return False
        note(f"Cleanup: removed the temporary folder _work/{target.relative_to(root)}")
        return True
    except Exception as e:
        try:
            note(f"Cleanup: could not delete the temporary folder ({e}); it was kept.")
        except Exception:
            pass
        return False

def wid_to_int(w):
    return int(w, 36)


def selftest(log_fn=print):
    """Offline check: models load from the bundled cache, codecs present."""
    import torch
    log_fn(f"torch {torch.__version__}")
    from demucs.pretrained import get_model
    m = get_model("htdemucs"); log_fn(f"demucs htdemucs OK, samplerate {m.samplerate}")
    from beat_this.inference import Audio2Frames
    Audio2Frames(checkpoint_path="final0", device="cpu"); log_fn("beat_this final0 OK")
    from adtof_pytorch import create_frame_rnn_model, calculate_n_bins, load_pytorch_weights, get_default_weights_path
    load_pytorch_weights(create_frame_rnn_model(calculate_n_bins()), get_default_weights_path()); log_fn("ADTOF weights OK")
    fm = sf.available_formats(); log_fn(f"soundfile OGG={'OGG' in fm} MP3={'MP3' in fm}")
    assert "OGG" in fm
    log_fn("SELFTEST PASS")


def main():
    ap = argparse.ArgumentParser(description=f"mp3 -> DTXmania chart folder ({APP_NAME}, offline)")
    ap.add_argument("audio", nargs="?")
    ap.add_argument("-o", "--out", help="(legacy) write the song folder here instead of DTXManiaNX's DTXFiles")
    ap.add_argument("--dtx-root", help="DTXManiaNX folder (or its DTXFiles folder); remembered in settings.json next to the app")
    ap.add_argument("--title"); ap.add_argument("--artist", default="")
    ap.add_argument("--banner"); ap.add_argument("--work-dir")
    ap.add_argument("--difficulties", default="basic,advanced,extreme,master")
    ap.add_argument("--no-loudness-match", action="store_true")
    ap.add_argument("--max-wav", type=int, default=1294)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest(); return
    if not a.audio:
        ap.error("audio is required")
    try:
        _run_cli(a)
    except (NoDrumsError, PublicKitError, DTXRootError) as e:
        print(f"[{APP_NAME}] ERROR: {e}", file=sys.stderr); sys.exit(2)


def _run_cli(a):
    if not a.out:
        resolve_dtx_root(a.dtx_root)   # fail early with a clear message if no DTXManiaNX folder is known
    run(a.audio, a.out, a.title, a.artist, a.banner, a.difficulties,
        work_dir=a.work_dir, loudness_match=not a.no_loudness_match, max_wav=a.max_wav,
        dtx_root=(None if a.out else a.dtx_root))


if __name__ == "__main__":
    main()
