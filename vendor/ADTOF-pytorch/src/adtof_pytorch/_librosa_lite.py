"""Minimal, numba-free copy of the two librosa functions ADTOF uses (load, stft).

Public (DTXify) build only: lets the portable package drop librosa + numba + llvmlite (~130 MB)
without changing any result. The code paths below are copied from librosa 1.0.1
(core/audio.py: load, __soundfile_load, to_mono, resample[soxr]; core/spectrum.py: stft;
filters.py: get_window; util/utils.py: frame, valid_audio, pad_center, expand_to, dtype_r2c,
fix_length) with the numba / cache decorators removed. Charts were verified identical.

librosa is ISC licensed: Copyright (c) 2013--2023, librosa development team.
Permission to use, copy, modify, and/or distribute this software for any purpose with or without
fee is hereby granted, provided that the above copyright notice and this permission notice appear
in all copies. THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH REGARD
TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL
THE AUTHOR BE LIABLE FOR ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE
OR OTHER TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.
"""
import warnings

import numpy as np
import scipy.fft
import soundfile as sf
from numpy.lib.stride_tricks import as_strided

MAX_MEM_BLOCK = 2**8 * 2**10


class ParameterError(Exception):
    pass


# ---------------------------------------------------------------- util
def valid_audio(y):
    if not isinstance(y, np.ndarray):
        raise ParameterError("Audio data must be of type numpy.ndarray")
    if not np.issubdtype(y.dtype, np.floating):
        raise ParameterError("Audio data must be floating-point")
    if y.ndim == 0:
        raise ParameterError(f"Audio data must be at least one-dimensional, given y.shape={y.shape}")
    if not np.isfinite(y).all():
        raise ParameterError("Audio buffer is not finite everywhere")
    return True


def frame(x, *, frame_length, hop_length, axis=-1, writeable=False, subok=False):
    x = np.array(x, copy=False, subok=subok)
    if x.shape[axis] < frame_length:
        raise ParameterError(f"Input is too short (n={x.shape[axis]:d}) for frame_length={frame_length:d}")
    if hop_length < 1:
        raise ParameterError(f"Invalid hop_length: {hop_length:d}")
    out_strides = x.strides + tuple([x.strides[axis]])
    x_shape_trimmed = list(x.shape)
    x_shape_trimmed[axis] -= frame_length - 1
    out_shape = tuple(x_shape_trimmed) + tuple([frame_length])
    xw = as_strided(x, strides=out_strides, shape=out_shape, subok=subok, writeable=writeable)
    target_axis = axis - 1 if axis < 0 else axis + 1
    xw = np.moveaxis(xw, -1, target_axis)
    slices = [slice(None)] * xw.ndim
    slices[axis] = slice(0, None, hop_length)
    return xw[tuple(slices)]


def pad_center(data, *, size, axis=-1, **kwargs):
    kwargs.setdefault("mode", "constant")
    n = data.shape[axis]
    lpad = int((size - n) // 2)
    lengths = [(0, 0)] * data.ndim
    lengths[axis] = (lpad, int(size - n - lpad))
    if lpad < 0:
        raise ParameterError(f"Target size ({size:d}) must be at least input size ({n:d})")
    return np.pad(data, lengths, **kwargs)


def fix_length(data, *, size, axis=-1, **kwargs):
    kwargs.setdefault("mode", "constant")
    n = data.shape[axis]
    if n > size:
        slices = [slice(None)] * data.ndim
        slices[axis] = slice(0, size)
        return data[tuple(slices)]
    elif n < size:
        lengths = [(0, 0)] * data.ndim
        lengths[axis] = (0, size - n)
        return np.pad(data, lengths, **kwargs)
    return data


def expand_to(x, *, ndim, axes):
    try:
        axes_tup = tuple(axes)
    except TypeError:
        axes_tup = tuple([axes])
    if len(axes_tup) != x.ndim:
        raise ParameterError(f"Shape mismatch between axes={axes_tup} and input x.shape={x.shape}")
    if ndim < x.ndim:
        raise ParameterError(f"Cannot expand x.shape={x.shape} to fewer dimensions ndim={ndim}")
    shape = [1] * ndim
    for i, axi in enumerate(axes_tup):
        shape[axi] = x.shape[i]
    return x.reshape(shape)


def dtype_r2c(d, *, default=np.complex64):
    mapping = {np.dtype(np.float32): np.complex64, np.dtype(np.float64): np.complex128}
    dt = np.dtype(d)
    if dt.kind == "c":
        return dt
    return np.dtype(mapping.get(dt, default))


def get_window(window, Nx, *, fftbins=True):
    if callable(window):
        return window(Nx)
    elif isinstance(window, (str, tuple)) or np.isscalar(window):
        import scipy.signal
        return scipy.signal.get_window(window, Nx, fftbins=fftbins)
    elif isinstance(window, (np.ndarray, list)):
        if len(window) == Nx:
            return np.asarray(window)
        raise ParameterError(f"Window size mismatch: {len(window):d} != {Nx:d}")
    raise ParameterError(f"Invalid window specification: {window!r}")


# ---------------------------------------------------------------- audio
def _soundfile_load(path, offset, duration, dtype):
    context = path if isinstance(path, sf.SoundFile) else sf.SoundFile(path)
    with context as sf_desc:
        sr_native = sf_desc.samplerate
        if offset != 0:
            if offset > 0:
                sf_desc.seek(int(offset * sr_native))
            else:
                sf_desc.seek(-int(abs(offset) * sr_native), whence=sf.SEEK_END)
        frame_duration = int(duration * sr_native) if duration is not None else -1
        y = sf_desc.read(frames=frame_duration, dtype=dtype, always_2d=False).T
    return y, sr_native


def to_mono(*signals, pad=True, norm=True):
    n_min, n_max = signals[0].shape[-1], signals[0].shape[-1]
    dtype = signals[0].dtype
    for y in signals:
        valid_audio(y)
        n_min = min(n_min, y.shape[-1]); n_max = max(n_max, y.shape[-1])
        dtype = np.promote_types(dtype, y.dtype)
    size = n_max if pad else n_min
    output = np.zeros((size,), dtype=dtype)
    combine = np.mean if norm else np.sum
    for y in signals:
        output += fix_length(combine(y, axis=tuple(range(y.ndim - 1))), size=output.shape[-1], axis=-1)
    if norm:
        output /= len(signals)
    return output


def resample(y, *, orig_sr, target_sr, res_type="soxr_hq", fix=True, scale=False, axis=-1, **kwargs):
    valid_audio(y)
    if orig_sr == target_sr:
        return y
    if not res_type.startswith("soxr"):
        raise ParameterError(f"res_type={res_type} not available in the lite build")
    import soxr
    ratio = float(target_sr) / orig_sr
    n_samples = int(np.ceil(y.shape[axis] * ratio))
    y_hat = np.apply_along_axis(soxr.resample, axis=axis, arr=y, in_rate=orig_sr, out_rate=target_sr,
                                quality=res_type)
    if fix:
        y_hat = fix_length(y_hat, size=n_samples, axis=axis, **kwargs)
    if scale:
        y_hat /= np.sqrt(ratio)
    return np.asarray(y_hat, dtype=y.dtype)


def load(path, *, sr=22050, mono=True, offset=0.0, duration=None, dtype=np.float32, res_type="soxr_hq"):
    y, sr_native = _soundfile_load(path, offset, duration, dtype)
    if mono:
        y = to_mono(y)
    if sr is not None:
        y = resample(y, orig_sr=sr_native, target_sr=sr, res_type=res_type)
    else:
        sr = sr_native
    return y, sr


# ---------------------------------------------------------------- stft
def stft(y, *, n_fft=2048, hop_length=None, win_length=None, window="hann", center=True, dtype=None,
         pad_mode="constant", out=None):
    if win_length is None:
        win_length = n_fft
    if hop_length is None:
        hop_length = int(win_length // 4)
    elif not (isinstance(hop_length, (int, np.integer)) and hop_length > 0):
        raise ParameterError(f"hop_length={hop_length} must be a positive integer")
    valid_audio(y)
    fft_window = get_window(window, win_length, fftbins=True)
    fft_window = pad_center(fft_window, size=n_fft)
    fft_window = expand_to(fft_window, ndim=1 + y.ndim, axes=-2)
    if center:
        if pad_mode in ("wrap", "maximum", "mean", "median", "minimum"):
            raise ParameterError(f"pad_mode='{pad_mode}' is not supported by librosa.stft")
        if n_fft > y.shape[-1]:
            warnings.warn(f"n_fft={n_fft} is too large for input signal of length={y.shape[-1]}", stacklevel=2)
        padding = [(0, 0) for _ in range(y.ndim)]
        start_k = int(np.ceil(n_fft // 2 / hop_length))
        tail_k = (y.shape[-1] + n_fft // 2 - n_fft) // hop_length + 1
        if tail_k <= start_k:
            start = 0
            extra = 0
            padding[-1] = (n_fft // 2, n_fft // 2)
            y = np.pad(y, padding, mode=pad_mode)
        else:
            start = start_k * hop_length - n_fft // 2
            padding[-1] = (n_fft // 2, 0)
            y_pre = np.pad(y[..., : (start_k - 1) * hop_length - n_fft // 2 + n_fft + 1], padding, mode=pad_mode)
            y_frames_pre = frame(y_pre, frame_length=n_fft, hop_length=hop_length)
            y_frames_pre = y_frames_pre[..., :start_k]
            extra = y_frames_pre.shape[-1]
            if tail_k * hop_length - n_fft // 2 + n_fft <= y.shape[-1] + n_fft // 2:
                padding[-1] = (0, n_fft // 2)
                y_post = np.pad(y[..., (tail_k) * hop_length - n_fft // 2:], padding, mode=pad_mode)
                y_frames_post = frame(y_post, frame_length=n_fft, hop_length=hop_length)
                extra += y_frames_post.shape[-1]
            else:
                post_shape = list(y_frames_pre.shape)
                post_shape[-1] = 0
                y_frames_post = np.empty_like(y_frames_pre, shape=post_shape)
    else:
        if n_fft > y.shape[-1]:
            raise ParameterError(f"n_fft={n_fft} is too large for uncentered analysis of input signal of length={y.shape[-1]}")
        start = 0
        extra = 0
    if dtype is None:
        dtype = dtype_r2c(y.dtype)
    y_frames = frame(y[..., start:], frame_length=n_fft, hop_length=hop_length)
    shape = list(y_frames.shape)
    shape[-2] = 1 + n_fft // 2
    shape[-1] += extra
    if out is None:
        stft_matrix = np.zeros(shape, dtype=dtype, order="F")
    else:
        raise ParameterError("out= is not supported in the lite build")
    if center and extra > 0:
        off_start = y_frames_pre.shape[-1]
        stft_matrix[..., :off_start] = scipy.fft.rfft(fft_window * y_frames_pre, axis=-2)
        off_end = y_frames_post.shape[-1]
        if off_end > 0:
            stft_matrix[..., -off_end:] = scipy.fft.rfft(fft_window * y_frames_post, axis=-2)
    else:
        off_start = 0
    n_columns = int(MAX_MEM_BLOCK // (np.prod(y_frames.shape[:-1]) * y_frames.itemsize))
    n_columns = max(n_columns, 1)
    for bl_s in range(0, y_frames.shape[-1], n_columns):
        bl_t = min(bl_s + n_columns, y_frames.shape[-1])
        stft_matrix[..., bl_s + off_start: bl_t + off_start] = scipy.fft.rfft(fft_window * y_frames[..., bl_s:bl_t], axis=-2)
    return stft_matrix
