"""What a film sounds like (ADR-257): the Mac's voice, soft music and small effects.

All of it is made on this computer. A line you have not recorded is read by one of
the voices built into macOS; your own take always wins. The music and the effects
are worked out from numbers here, so nobody else holds a right to them.
"""

from __future__ import annotations

import wave
from functools import lru_cache
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from eulerlab.film import store
from eulerlab.film.plan import Plan, Shot

RATE = store.RATE
Sound = NDArray[np.float32]

MUSIC = 0.085
"""How loud the music is beside a voice of about 0.2: heard, never in the way."""
EFFECTS = 0.2
BEAT_S = 60 / 92
CHORDS = ((57, 60, 64, 67), (53, 57, 60, 64), (48, 55, 60, 64), (55, 59, 62, 69))
"""A minor 7, F major 7, C, G with a ninth: one bar each, twice round."""
TUNE = (76, 0, 79, 76, 72, 0, 74, 76, 67, 0, 72, 74, 71, 74, 0, 69)


def _hz(note: int) -> float:
    return float(440.0 * 2 ** ((note - 69) / 12))


def _tone(hz: float, long: float, fade: float, parts: tuple[float, ...] = (1.0,)) -> Sound:
    """A struck note: its overtones, a soft start, and a fade of `fade` seconds."""
    t = np.arange(int(long * RATE)) / RATE
    note = sum(p * np.sin(2 * np.pi * hz * (k + 1) * t) for k, p in enumerate(parts))
    shape = np.minimum(t / 0.006, 1) * np.exp(-t / fade) * np.minimum((long - t) / 0.02, 1)
    return np.asarray(note * shape, dtype=np.float32)


@lru_cache(maxsize=1)
def music() -> Sound:
    """Eight bars that join end to start without a seam: a note's tail wraps round."""
    bar = int(BEAT_S * 4 * RATE)
    out = np.zeros(bar * 8, dtype=np.float32)
    roll = np.random.default_rng(255)

    def add(at: float, sound: Sound, loud: float) -> None:
        places = (int(at * RATE) + np.arange(len(sound))) % len(out)
        out[places] += sound * loud

    for b in range(8):
        start = b * BEAT_S * 4
        chord = CHORDS[b % 4]
        for i, note in enumerate(chord):
            add(start + i * 0.018, _tone(_hz(note), 3.2, 1.5, (1, 0.32, 0.1)), 0.15)
            add(start + BEAT_S * 2.5, _tone(_hz(note), 1.4, 0.6, (1, 0.3)), 0.08)
        for beat, loud in ((0, 0.34), (1.5, 0.2), (2, 0.28)):
            add(start + beat * BEAT_S, _tone(_hz(chord[0] - 12), 0.9, 0.45, (1, 0.25)), loud)
        for beat in (0, 2):
            t = np.arange(int(0.22 * RATE)) / RATE
            thump = np.sin(2 * np.pi * (48 * t + 3.2 * (1 - np.exp(-t * 32)))) * np.exp(-t * 17)
            add(start + beat * BEAT_S, thump.astype(np.float32), 0.42)
        for half in range(8):
            hiss = np.diff(roll.normal(size=int(0.05 * RATE) + 1)).astype(np.float32)
            hiss *= np.exp(-np.arange(len(hiss)) / (0.011 * RATE)).astype(np.float32)
            add(start + half * BEAT_S / 2, hiss, 0.035 if half % 2 else 0.018)
        for q in range(4):
            if note := TUNE[(b * 4 + q) % len(TUNE)]:
                add(start + q * BEAT_S, _tone(_hz(note), 1.1, 0.38, (1, 0.12, 0.05)), 0.1)
    return np.asarray(out / np.abs(out).max(), dtype=np.float32)


@lru_cache(maxsize=8)
def _effect(name: str) -> Sound:
    roll = np.random.default_rng(len(name) * 7)
    if name == "whoosh":
        t = np.linspace(0, 1, int(0.42 * RATE))
        air = np.convolve(roll.normal(size=len(t)), np.ones(22) / 22, "same")
        return np.asarray(air * np.sin(np.pi * t) ** 2 * 2.2, dtype=np.float32)
    if name == "pop":
        t = np.arange(int(0.12 * RATE)) / RATE
        rise = np.sin(2 * np.pi * (320 * t + 1900 * t * t)) * np.exp(-t * 32)
        return np.asarray(rise, dtype=np.float32)
    if name == "knock":
        t = np.arange(int(0.09 * RATE)) / RATE
        wood = np.sin(2 * np.pi * 410 * t) + 0.6 * np.sin(2 * np.pi * 977 * t)
        return np.asarray(wood * np.exp(-t * 62), dtype=np.float32)
    if name == "coin":
        return _tone(2093, 0.5, 0.11, (1, 0, 0.5)) + _tone(2794, 0.5, 0.14) * 0.7
    if name == "tick":
        return _tone(1175, 0.35, 0.09, (1, 0.3)) + _tone(1568, 0.35, 0.12) * 0.6
    return _tone(110, 0.9, 0.32, (1, 0.7, 0.5, 0.3))  # "low", for a warning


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
    out: list[tuple[float, str, float]] = [] if first else [(0.0, "whoosh", 0.55)]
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


def mixed(shot: Shot, voice: Sound, begin: int, whole: int, first: bool) -> Sound:
    """One shot's sound: `voice` (already as long as the shot) over the music and its effects.

    `begin` is where the shot starts in a film of `whole` samples: the music runs on under
    the cuts, and fades in at the start of the film and out at its end."""
    n = len(voice)
    at = begin + np.arange(n)
    loop = music()
    level = np.minimum(at / (0.8 * RATE), 1) * np.clip((whole - at) / (2.0 * RATE), 0, 1)
    out = voice + loop[at % len(loop)] * level.astype(np.float32) * MUSIC
    for when, name, loud in cues(shot, n / RATE, first):
        start = int(when * RATE)
        sound = _effect(name)[: n - start]
        out[start : start + len(sound)] += sound * loud * EFFECTS
    return np.asarray(out, dtype=np.float32)


def soundtrack(plan: Plan, out: Path, root: Path | None = None) -> None:
    """The whole film's sound, as long as its pictures to the frame."""
    chosen = store.mac_voice(root)
    lengths = []
    for shot in plan.shots:
        path = store.heard(plan, shot, chosen, root)
        long = store.frames_of(shot, store.seconds(path) if path else None)
        lengths.append((path, long * RATE // store.FPS))
    whole = sum(n for _, n in lengths)
    begin = 0
    with wave.open(str(out), "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(RATE)
        for i, (shot, (path, n)) in enumerate(zip(plan.shots, lengths, strict=True)):
            voice = np.zeros(n, dtype=np.float32)
            if path is not None:
                said = np.frombuffer(store.samples(path).tobytes(), dtype=np.int16) / 32768
                start = int(store.LEAD_S * RATE)
                said = said[: n - start]
                voice[start : start + len(said)] = said
            row = mixed(shot, voice, begin, whole, first=i == 0)
            begin += n
            sound.writeframes((np.clip(row, -0.98, 0.98) * 32767).astype("<i2").tobytes())
