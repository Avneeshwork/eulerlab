"""What a film sounds like (ADR-257): the Mac's voice, soft music and small effects.

All of it is made on this computer. A line you have not recorded is read by one of
the voices built into macOS; your own take always wins. The music and the effects
are worked out from numbers here, so nobody else holds a right to them.
"""

from __future__ import annotations

import wave
from collections.abc import Callable
from functools import lru_cache, partial
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from eulerlab.film import store
from eulerlab.film.plan import Plan, Shot

RATE = store.RATE
Sound = NDArray[np.float32]

MUSIC = 0.05
"""How loud the music is beside a voice of about 0.2: heard, never in the way."""
DUCK = 0.5
"""What is left of the music while somebody speaks; it comes back up in the pauses."""
EFFECTS = 0.11
VOICE = 0.185
"""How loud the spoken parts of the finished film are, about -14 LUFS, as YouTube plays it."""
CEILING = 0.84
STEP = RATE // 200
"""Loudness is followed in steps of five milliseconds."""
BEAT_S = 60 / 84
CHORDS = ((57, 60, 64, 67), (53, 57, 60, 64), (48, 55, 60, 64), (55, 59, 62, 69))
"""A minor 7, F major 7, C, G with a ninth: one bar each, twice round."""
TUNE = (76, 0, 0, 74, 72, 0, 0, 0, 67, 0, 72, 0, 71, 0, 74, 0)


def _hz(note: int) -> float:
    return float(440.0 * 2 ** ((note - 69) / 12))


def _tone(hz: float, long: float, fade: float, parts: tuple[float, ...] = (1.0,)) -> Sound:
    """A struck note: its overtones, a soft start, and a fade of `fade` seconds.
    High overtones die first, as they do on a real string or bar."""
    t = np.arange(int(long * RATE)) / RATE
    note = sum(
        p * np.sin(2 * np.pi * hz * (k + 1) * t) * np.exp(-t * k / fade)
        for k, p in enumerate(parts)
    )
    shape = np.minimum(t / 0.012, 1) * np.exp(-t / fade) * np.minimum((long - t) / 0.02, 1)
    return np.asarray(note * shape, dtype=np.float32)


def _shaped(x: Sound, gain: Callable[[Sound], Sound], size: int = 0) -> Sound:
    """`x` with every pitch made louder or softer by `gain` of its hertz."""
    n = size or len(x)
    hz = np.fft.rfftfreq(n, 1 / RATE).astype(np.float32)
    return np.asarray(np.fft.irfft(np.fft.rfft(x, n) * gain(hz), n), dtype=np.float32)


@lru_cache(maxsize=2)
def _room(seconds: float) -> Sound:
    """A small room's echo, one column for each ear, dark and dying away."""
    roll = np.random.default_rng(31)
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    fall = np.exp(-t * 6.9 / seconds) * np.minimum(t / 0.012, 1)
    ears = [
        _shaped(
            (roll.normal(size=n) * fall).astype(np.float32),
            lambda hz: np.asarray((hz > 180) / (1 + (hz / 3200) ** 2), dtype=np.float32),
        )
        for _ in range(2)
    ]
    out = np.stack(ears, axis=1)
    return np.asarray(out / np.sqrt((out**2).sum(axis=0)), dtype=np.float32)


ROOM_TONE = 0.008
"""A quiet hum under everything, so cuts between shots never go silent."""


@lru_cache(maxsize=1)
def _room_tone() -> Sound:
    """Four seconds of gentle room ambience, looped: air conditioning hum and a faint hiss."""
    roll = np.random.default_rng(77)
    n = 4 * RATE
    t = np.arange(n) / RATE
    hum = np.sin(2 * np.pi * 100 * t) * 0.15 + np.sin(2 * np.pi * 200 * t) * 0.06
    hiss = _shaped(
        roll.normal(size=n).astype(np.float32),
        lambda hz: np.asarray(
            np.exp(-((np.log2(np.maximum(hz, 1) / 2000) / 1.5) ** 2)), np.float32
        ),
    )
    mono = (hum + hiss * 0.3).astype(np.float32)
    fade = np.minimum(t / 0.1, 1) * np.minimum((4 - t) / 0.1, 1)
    mono = mono * fade.astype(np.float32)
    out = np.stack([mono, mono * 0.95], axis=1)
    return np.asarray(out / np.abs(out).max(), dtype=np.float32)


@lru_cache(maxsize=1)
def music() -> Sound:
    """Eight bars, left and right, that join end to start without a seam: tails wrap round."""
    bar = int(BEAT_S * 4 * RATE)
    out = np.zeros((bar * 8, 2), dtype=np.float32)
    roll = np.random.default_rng(255)

    def add(at: float, sound: Sound, loud: float, side: float = 0.0) -> None:
        # A player is never exactly on the beat.
        start = int((at + roll.uniform(0, 0.012)) * RATE)
        places = (start + np.arange(len(sound))) % len(out)
        out[places, 0] += sound * loud * (1 - side)
        out[places, 1] += sound * loud * (1 + side)

    for b in range(8):
        start = b * BEAT_S * 4
        chord = CHORDS[b % 4]
        t = np.arange(int(BEAT_S * 5 * RATE)) / RATE
        swell = np.sin(np.pi * np.minimum(t / t[-1], 1)) ** 0.8
        for i, note in enumerate(chord):
            for turn in (-1, 1):  # a warm pad: two voices, a hair out of tune, one for each ear
                hum = np.sin(2 * np.pi * _hz(note) * (1 + turn * 0.0016) * t)
                hum += 0.25 * np.sin(4 * np.pi * _hz(note) * (1 - turn * 0.0012) * t)
                add(start, (hum * swell).astype(np.float32), 0.055, turn * 0.6)
            side = (i - 1.5) * 0.2
            add(start + i * 0.03, _tone(_hz(note), 3.4, 1.5, (1, 0.42, 0.16, 0.05)), 0.13, side)
            if b % 2:
                add(start + BEAT_S * 2.5, _tone(_hz(note), 1.8, 0.8, (1, 0.3)), 0.06, side)
        for beat, loud in ((0, 0.3), (2.5, 0.16)):
            add(start + beat * BEAT_S, _tone(_hz(chord[0] - 12), 1.6, 0.8, (1, 0.3, 0.08)), loud)
        for q in range(4):
            if note := TUNE[(b * 4 + q) % len(TUNE)]:
                add(start + q * BEAT_S, _tone(_hz(note), 2.2, 0.7, (1, 0.2, 0.06)), 0.09, 0.25)
    wrap = np.zeros_like(out)
    room = _room(1.8)
    wrap[: len(room)] = room
    wet = np.fft.irfft(np.fft.rfft(out, axis=0) * np.fft.rfft(wrap, axis=0), len(out), axis=0)
    out = out + wet.astype(np.float32) * 0.45
    return np.asarray(out / np.abs(out).max(), dtype=np.float32)


@lru_cache(maxsize=8)
def _effect(name: str) -> Sound:
    """A small sound with a little room round it, left and right."""
    roll = np.random.default_rng(len(name) * 7)
    dry = np.asarray(_dry(name, roll), dtype=np.float32)
    dry = dry / np.abs(dry).max()
    room = _room(0.7)
    n = len(dry) + len(room)
    ears = [
        np.pad(dry, (0, len(room)))
        + _shaped_by(dry, room[:, ear], n) * (0.5 if name != "low" else 0.25)
        for ear in range(2)
    ]
    out = np.stack(ears, axis=1)
    return np.asarray(out / np.abs(out).max(), dtype=np.float32)


def _shaped_by(x: Sound, echo: Sound, n: int) -> Sound:
    return np.asarray(np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(echo, n), n), dtype=np.float32)


def _dry(name: str, roll: np.random.Generator) -> Sound:
    if name == "whoosh":
        # Air going past: the hiss climbs in pitch and falls again.
        t = np.linspace(0, 1, int(0.5 * RATE))
        hiss = roll.normal(size=len(t)).astype(np.float32)
        out = np.zeros(len(t), dtype=np.float32)
        for i, middle in enumerate((300, 550, 950, 1600)):
            band = _shaped(hiss, partial(_bell, middle=middle, wide=0.45))
            out += band * np.exp(-(((t - 0.3 - i * 0.09) / 0.17) ** 2)).astype(np.float32)
        return np.asarray(out * np.sin(np.pi * t), dtype=np.float32)
    if name == "pop":
        # A soft wooden note, like a finger on a marimba.
        return _tone(587, 0.4, 0.09, (1, 0, 0, 0.22)) + _tone(880, 0.4, 0.05) * 0.3
    if name == "knock":
        return _tone(196, 0.3, 0.05, (1, 0.6, 0.3, 0.15)) + _tone(523, 0.3, 0.02) * 0.4
    if name == "coin":
        return _tone(2093, 0.7, 0.16) + _tone(2093 * 1.51, 0.7, 0.1) * 0.4
    if name == "tick":
        return _tone(784, 0.5, 0.12, (1, 0, 0, 0.18)) + _tone(1175, 0.5, 0.1) * 0.3
    if name == "cloth":
        hiss = roll.normal(size=int(0.25 * RATE)).astype(np.float32)
        env = np.linspace(0, 1, len(hiss)) ** 0.5 * np.exp(-np.linspace(0, 1, len(hiss)) * 4)
        return np.asarray(
            _shaped(
                hiss,
                lambda hz: np.asarray(
                    np.exp(-((np.log2(np.maximum(hz, 1) / 1200) / 1.2) ** 2)), np.float32
                ),
            )
            * env.astype(np.float32),
            dtype=np.float32,
        )
    return _tone(110, 0.9, 0.32, (1, 0.7, 0.5, 0.3))  # "low", for a warning


def _bell(hz: Sound, middle: float, wide: float) -> Sound:
    """1 at `middle` hertz, falling away `wide` octaves to each side."""
    return np.asarray(np.exp(-((np.log2(np.maximum(hz, 1) / middle) / wide) ** 2)), np.float32)


def _follow(x: Sound, up_s: float, down_s: float) -> Sound:
    """How loud `x` is at each step, quick to rise and slow to fall."""
    steps = np.sqrt((np.pad(x, (0, -len(x) % STEP)).reshape(-1, STEP) ** 2).mean(axis=1))
    rise, fall = (1 - np.exp(-STEP / RATE / s) for s in (up_s, down_s))
    out = np.empty_like(steps)
    now = 0.0
    for i, level in enumerate(steps.tolist()):
        now += (level - now) * (rise if level > now else fall)
        out[i] = now
    return out


def _spread(steps: Sound, n: int) -> Sound:
    """A value for each step, as one for each sample."""
    out: Sound = np.asarray(
        np.interp(np.arange(n) / STEP, np.arange(len(steps)) + 0.5, steps), np.float32
    )
    return out


def polished(voice: Sound) -> Sound:
    """A recorded line, made easier to listen to: less boom and box, clearer consonants,
    softer s sounds, and quiet words brought up to the loud ones."""
    if not len(voice) or not np.abs(voice).max():
        return voice

    def tone(hz: Sound) -> Sound:
        db = (
            -4.5 * _bell(hz, 330, 0.75)
            + 2 * _bell(hz, 150, 0.5)
            + 3.5 * _bell(hz, 2800, 0.9)
            + 4 * _bell(hz, 6000, 0.7)
        )
        return np.asarray(10 ** (db / 20) / np.sqrt(1 + (75 / np.maximum(hz, 1)) ** 6), np.float32)

    x = _shaped(voice, tone)
    # A phone or a chat app cuts everything over 8 kHz. Its upper half, folded up, fills that in.
    edge = _shaped(x, lambda hz: np.asarray(_bell(hz, 5000, 0.5), np.float32))
    air = _shaped(np.abs(edge), lambda hz: np.asarray(_bell(hz, 10000, 0.4), np.float32))
    x = x + air * 0.7
    harsh = _shaped(x, lambda hz: np.asarray(1 / (1 + (5200 / np.maximum(hz, 1)) ** 8), np.float32))
    loud, hiss = _follow(x, 0.01, 0.08), _follow(harsh, 0.002, 0.04)
    middle = float(np.sqrt((loud[loud > loud.max() * 0.2] ** 2).mean()))
    over: Sound = np.asarray(np.minimum(1, 0.4 * middle / np.maximum(hiss, 1e-6)) - 1, np.float32)
    x = x + harsh * _spread(over, len(x))
    # Three to one over a level a little under the usual one; under it, nothing changes.
    level = _follow(x, 0.006, 0.12)
    bar = middle * 0.6
    gain = np.where(level > bar, (np.maximum(level, 1e-6) / bar) ** (1 / 3 - 1), 1)
    return np.asarray(x * _spread(gain, len(x)), dtype=np.float32)


def _speaking(voice: Sound) -> float:
    """How loud the spoken parts are, leaving the pauses out."""
    steps = _follow(voice, 0.01, 0.05)
    if not len(steps):
        return 0.0
    loud = steps[steps > max(float(steps.max()) * 0.15, 1e-4)]
    return float(np.sqrt((loud**2).mean())) if len(loud) else 0.0


def _held(x: Sound) -> Sound:
    """No peak over the ceiling: the level dips just before a peak and comes back after it."""
    peaks = np.abs(np.pad(x, ((0, -len(x) % STEP), (0, 0)))).max(axis=1).reshape(-1, STEP).max(1)
    need = np.minimum(1, CEILING / np.maximum(peaks, 1e-6))
    near = np.pad(need, 4, mode="edge")
    low = np.min([near[k : len(near) - 8 + k] for k in range(9)], axis=0)
    ease = np.convolve(np.pad(low, 2, mode="edge"), np.ones(5) / 5, "valid").astype(np.float32)
    return np.asarray(x * _spread(ease, len(x)).reshape(-1, 1), dtype=np.float32)


def _said(shot: Shot, long: float, words: str) -> float | None:
    """About when `words` are said in a shot, from where they stand in the line."""
    at = shot.say.lower().find(words.lower()) if words else -1
    if at < 0:
        return None
    return store.LEAD_S + at / len(shot.say) * max(long - store.LEAD_S - store.TAIL_S, 0)


OWN_CUES: dict[str, list[tuple[str, float, str, float]]] = {
    "farm": [("build", 0.1, "knock", 0.6), *[("crore", i * 0.18, "coin", 0.4) for i in range(4)]],
    "agents": [("AI", i * 0.4, "tick", 0.4) for i in range(3)],
    "live": [("theory", 0.8, "knock", 0.7)],
    "schedule": [("alternate", 0.1, "tick", 0.5), ("execution", 0.0, "pop", 0.6)],
    "subscribe": [
        ("subscribe", 0.55, "knock", 0.7),
        *[("subscribe", 0.9 + i * 0.37, "tick", 0.6) for i in range(2)],
    ],
}
"""(words, seconds after them, effect, loudness) in the creator's own scenes."""


def _own(shot: Shot, long: float) -> list[tuple[float, str, float]]:
    out = [
        (at + late, name, loud)
        for words, late, name, loud in OWN_CUES.get(shot.scene, [])
        if (at := _said(shot, long, words)) is not None
    ]
    if shot.scene in ("nametag", "office", "topics", "farm"):
        found = (_said(shot, long, label) for label in shot.labels)
        out += [(at, "pop", 0.6) for at in found if at is not None]
    elif shot.scene == "stairs":
        out += [(0.35 + i * 0.38, "pop", 0.35 + i * 0.05) for i in range(6)]
    elif shot.scene == "community":
        out += [(0.6 + i * 0.3, "pop", 0.45) for i in range(5)]
    return out


def cues(shot: Shot, long: float, first: bool) -> list[tuple[float, str, float]]:
    """(second, effect, loudness) in a shot. The seconds follow the moves in studio/props.ts."""
    out: list[tuple[float, str, float]] = (
        [] if first else [(0.0, "whoosh", 0.55), (0.08, "cloth", 0.25)]
    )
    if shot.scene != "presenter":
        out.append((0.12, "pop", 0.7))
    several = len(shot.labels)
    if shot.scene == "dice":
        for i in (0, 1):
            start = i * 0.14
            while start < long - 1.6:
                out += [(start + u * 1.5, "knock", (1 - u) ** 1.5 + 0.12) for u in (0.2, 0.6, 0.98)]
                start += 3.1
    elif shot.scene == "coins":
        groups = max(several, 3)
        pace = min(1.1, (long - 1.4) / groups)
        out += [(1 + i * pace, "coin", 0.5) for i in range(groups)]
    elif shot.scene == "board" and several:
        pace = min(1.2, (long - 1.2) / several)
        out += [(0.65 + i * pace, "tick", 0.55) for i in range(several)]
    elif shot.scene == "bars":
        out += [(0.35 + i * 0.35, "pop", 0.6) for i in range(several)]
    elif shot.scene == "scales":
        out += [(0.6, "knock", 0.6), (1.15, "knock", 0.45)]
    elif shot.scene == "warning":
        out.append((0.3, "low", 0.8))
    out += _own(shot, long)
    return [(at, name, loud) for at, name, loud in out if 0 <= at < long]


def mixed(shot: Shot, voice: Sound, begin: int, whole: int, first: bool, tail: Sound) -> Sound:
    """One shot's sound, left and right: `voice` (already as long as the shot) over the music
    and its effects. What runs past the shot's end comes back too, for the next one's `tail`.

    `begin` is where the shot starts in a film of `whole` samples: the music runs on under
    the cuts, and fades in at the start of the film and out at its end."""
    n = len(voice)
    at = begin + np.arange(n)
    loop = music()
    fade = np.minimum(at / (0.8 * RATE), 1) * np.clip((whole - at) / (2.0 * RATE), 0, 1)
    talk = np.clip(_follow(voice, 0.06, 0.45) / (VOICE * 0.35), 0, 1)
    under = 1 - (1 - DUCK) * _spread(talk, n)
    out = np.zeros((n + 2 * RATE, 2), dtype=np.float32)
    out[: len(tail)] += tail
    out[:n] += voice[:, None]
    out[:n] += loop[at % len(loop)] * (fade * under).astype(np.float32)[:, None] * MUSIC * 2
    tone_loop = _room_tone()
    out[:n] += tone_loop[at % len(tone_loop)] * ROOM_TONE
    for when, name, loud in cues(shot, n / RATE, first):
        start = int(when * RATE)
        sound = _effect(name)
        end = min(len(out), start + len(sound))
        out[start:end] += sound[: end - start] * loud * EFFECTS
    return out


def soundtrack(plan: Plan, out: Path, root: Path | None = None) -> None:
    """The whole film's sound, left and right, as long as its pictures to the frame."""
    chosen = store.mac_voice(root)
    lines: list[tuple[Sound, int]] = []
    for shot in plan.shots:
        path = store.heard(plan, shot, chosen, root)
        n = store.frames_of(shot, store.seconds(path) if path else None) * RATE // store.FPS
        said = np.zeros(0, dtype=np.float32)
        if path is not None:
            take = np.frombuffer(store.samples(path).tobytes(), dtype=np.int16)
            said = polished((take / 32768).astype(np.float32))
        lines.append((said, n))
    level = [(_speaking(said), len(said)) for said, _ in lines if len(said)]
    usual = sum(a * b for a, b in level) / max(sum(b for _, b in level), 1)
    whole = sum(n for _, n in lines)
    begin = 0
    tail = np.zeros((0, 2), dtype=np.float32)
    with wave.open(str(out), "wb") as sound:
        sound.setnchannels(2)
        sound.setsampwidth(2)
        sound.setframerate(RATE)
        for i, (shot, (said, n)) in enumerate(zip(plan.shots, lines, strict=True)):
            voice = np.zeros(n, dtype=np.float32)
            start = int(store.LEAD_S * RATE)
            said = said[: n - start]
            # Each line comes half way to the usual loudness, so none jumps out and none is lost.
            own = _speaking(said)
            if own > 0 and usual > 0:
                voice[start : start + len(said)] = said * (VOICE / usual * (usual / own) ** 0.5)
            row = mixed(shot, voice, begin, whole, first=i == 0, tail=tail)
            begin += n
            tail = row[n:]
            sound.writeframes((_held(row[:n]) * 32767).astype("<i2").tobytes())
