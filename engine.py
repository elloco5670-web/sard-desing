"""Conversión local a 48 kHz estéreo. Todos los tiempos se calculan en muestras."""
import base64
import math
import wave
import os
from pathlib import Path
import shutil
import subprocess
import sys
from functools import lru_cache

import numpy as np
import imageio_ffmpeg
from mutagen import File as read_tags

RATE = 48000
LIMIT_SEC = 480
LIMIT_MB = 50
TEMPO = 1.0
PLAY_RATE = RATE
PITCH_ST = round(12 * math.log2(PLAY_RATE / RATE), 2)
GAIN_DB = -5


class InvalidAudio(ValueError):
    pass


class MotorError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def motor():
    if sys.version_info < (3, 12):
        raise MotorError("SARD DESING necesita Python 3.12 o posterior.")
    candidates = [os.environ.get("NOX_FFMPEG")]
    if not candidates[0]:
        candidates = [shutil.which("ffmpeg")]
        try:
            candidates.append(imageio_ffmpeg.get_ffmpeg_exe())
        except RuntimeError:
            pass
    for program in filter(None, candidates):
        try:
            def supports(mode, names):
                out = subprocess.check_output(
                    [program, "-hide_banner", mode], stderr=subprocess.STDOUT,
                    timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                )
                return all(word in out for word in names)
            if supports("-filters", [b"asetrate", b"aresample", b"alimiter"]) and supports("-encoders", [b"pcm_s24le", b"libvorbis"]):
                return program
        except (OSError, subprocess.SubprocessError):
            continue
    raise MotorError("Instala FFmpeg con asetrate, aresample, alimiter y libvorbis. Revisa la guía.")


def run_ffmpeg(*args, decoding=False):
    try:
        result = subprocess.run(
            [motor(), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
             "-filter_threads", "2", "-threads", "2", "-protocol_whitelist", "file", *args],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=180, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
    except subprocess.TimeoutExpired:
        raise MotorError("Se agotó el tiempo de procesamiento. Prueba una pista más corta.") from None
    except OSError:
        raise MotorError("No se pudo iniciar FFmpeg.") from None
    if result.returncode:
        if decoding:
            raise InvalidAudio("No se pudo leer el audio. Comprueba que el MP3 o WAV sea válido.")
        raise MotorError("Falló la conversión. Revisa el espacio disponible y los códecs de FFmpeg.")


def decode(upload, folder):
    ext = Path(upload.filename or "").suffix.lower().lstrip(".")
    if ext not in ("wav", "mp3"):
        raise InvalidAudio("Selecciona un archivo MP3 o WAV.")
    src = folder / ("input." + ext)
    upload.save(src)
    if src.stat().st_size > LIMIT_MB * 1024**2:
        raise InvalidAudio(f"El máximo por pista es {LIMIT_MB} MiB.")
    with src.open("rb") as f:
        head = f.read(12)
    wave_header = head[:4] in (b"RIFF", b"RF64", b"BW64") and head[8:] == b"WAVE"
    mp3_header = head[:3] == b"ID3" or (len(head) >= 2 and head[0] == 255 and head[1] & 224 == 224)
    if not (wave_header if ext == "wav" else mp3_header):
        raise InvalidAudio("El contenido no coincide con la extensión MP3 o WAV.")
    raw = folder / "samples.f32"
    run_ffmpeg("-f", ext, "-i", str(src), "-map", "0:a:0", "-vn", "-sn", "-dn",
               "-t", str(LIMIT_SEC + 1), "-ac", "2", "-ar", str(RATE), "-f", "f32le", str(raw),
               decoding=True)
    n = raw.stat().st_size // 8
    if n > LIMIT_SEC * RATE:
        raise InvalidAudio("La duración máxima es de 8 minutos.")
    if n < RATE // 10:
        raise InvalidAudio("La pista debe durar al menos 0,1 segundos.")
    return raw, n, credits(src)


def credits(src):
    """Conserva únicamente créditos existentes, sin inventar etiquetas."""
    try:
        song = read_tags(src, easy=True)
        tags = song.tags if song else None
        result = {}
        for label, frame in (("artist", "TPE1"), ("album", "TALB"), ("title", "TIT2")):
            value = (tags.get(label) or tags.get(frame)) if tags else None
            if value:
                text = str(value[0]).replace("\0", "").strip()[:180]
                if text:
                    result[label] = text
        return result
    except Exception:
        return {}


def waveform(output):
    """Calcula una miniatura del WAV real en bloques de memoria acotada."""
    with wave.open(str(output), "rb") as wav:
        frames = wav.getnframes()
        if not frames or wav.getsampwidth() != 3 or wav.getnchannels() != 2:
            raise MotorError("El resultado no contiene PCM estéreo de 24 bits.")
        peaks = []
        for i in range(160):
            stop = (i + 1) * frames // 160
            data = np.frombuffer(wav.readframes(stop - wav.tell()), dtype=np.uint8).reshape(-1, 3)
            # Para la vista de 8 bits basta con los dos bytes más significativos.
            sample = data[:, 2].view(np.int8).astype(np.int32) * 256 + data[:, 1]
            peaks.append(int(np.abs(sample).max(initial=0)))
        normal = max(max(peaks), 1)
        envelope = bytes(round(255 * (p / normal) ** .72) for p in peaks)
        return frames, base64.b64encode(envelope).decode("ascii")


def render(raw, count, tags):
    """Una sola configuración de mezcla para todas las solicitudes."""
    with raw.open("rb") as stream:
        while buf := stream.read(1024 * 1024):
            samples = np.frombuffer(buf, dtype="<f4")
            if not np.isfinite(samples).all() or np.abs(samples).max() > 32:
                raise InvalidAudio("La pista contiene muestras fuera de rango.")
    total = round(count / TEMPO)
    output = raw.parent / "audio.wav"
    effects = [
        f"aresample={RATE}:filter_size=64:cutoff=0.96",
        f"volume={GAIN_DB}dB",
        "alimiter=limit=0.891251:attack=5:release=70:level=0:latency=1",
        f"apad=whole_len={total}", f"atrim=end_sample={total}",
    ]
    keep = []
    for key, val in tags.items():
        keep.extend(["-metadata", f"{key}={val}"])
    run_ffmpeg("-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", str(raw),
               "-map", "0:a:0", "-af", ",".join(effects), "-map_metadata", "-1",
               *keep, "-c:a", "pcm_s24le", str(output))
    try:
        frames, peaks = waveform(output)
    except (wave.Error, EOFError):
        raise MotorError("El WAV generado no se pudo verificar.") from None
    if frames != total:
        raise MotorError("No se pudo completar el WAV.")
    # Crear ambas descargas desde la misma mezcla; nunca acelerar dos veces.
    ogg = raw.parent / "audio.ogg"
    run_ffmpeg("-i", str(output), "-map", "0:a:0", "-map_metadata", "-1", *keep,
               "-c:a", "libvorbis", "-b:a", "256k", "-f", "ogg", str(ogg))
    return output, ogg, frames, peaks
