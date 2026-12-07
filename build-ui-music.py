#!/usr/bin/env python3
"""Render the original UI score with FluidSynth and GeneralUser GS.

Usage: python3 build-ui-music.py /path/to/GeneralUser-GS.sf2

GeneralUser GS is by S. Christian Collins (https://www.schristiancollins.com).
Only the rendered recordings are included in the game.
"""

import argparse
import ctypes as ct
from ctypes.util import find_library
import math
import random
import sys
import wave
from array import array
from pathlib import Path


RATE = 32000
KEYS, GUITAR, BASS, VIBES, STRINGS, FLUTE, PIANO, HORN, HARP, DRUMS, CELLO = (
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10
)
# Channel: General MIDI program, pan, volume, reverb send.
INSTRUMENTS = {
    KEYS: (4, 51, 94, 31),
    GUITAR: (24, 84, 94, 23),
    BASS: (33, 64, 98, 7),
    VIBES: (11, 86, 80, 34),
    STRINGS: (48, 65, 73, 39),
    FLUTE: (73, 45, 77, 31),
    PIANO: (0, 54, 101, 29),
    HORN: (60, 78, 91, 35),
    HARP: (46, 43, 80, 35),
    DRUMS: (40, 64, 91, 17),  # Brushes kit in bank 128.
    CELLO: (42, 75, 83, 36),
}


class Score:
    def __init__(self, bpm, bars, seed):
        self.seconds_per_beat = 60 / bpm
        self.beats = bars * 4
        self.random = random.Random(seed)
        self.events = []

    def note(self, channel, at, pitch, length, velocity):
        time = max(0, at * self.seconds_per_beat + self.random.uniform(-.008, .008))
        strength = max(1, min(127, velocity + self.random.randint(-4, 4)))
        end = time + length * self.seconds_per_beat
        self.events.append((round(time * RATE), channel, pitch, strength))
        self.events.append((round(end * RATE), channel, pitch, 0))

    def chord(self, channel, at, pitches, length, velocity, spread=.026):
        for i, pitch in enumerate(pitches):
            self.note(channel, at + spread * i, pitch, length, velocity - i)

    def phrase(self, channel, at, notes, velocity):
        for offset, pitch, length in notes:
            self.note(channel, at + offset, pitch, length, velocity)


def brushes(score, bar, variation, energy):
    for i, offset in enumerate((0, .55, 1, 1.55, 2, 2.55, 3, 3.55)):
        tick = 46 if i == 7 and variation % 4 == 2 else 42
        score.note(DRUMS, bar + offset, tick, .08, energy - (i % 2) * 11)
    for offset in ((0, 1.55, 2.55) if variation % 2 else (0, 2.55)):
        score.note(DRUMS, bar + offset, 36, .17, energy + 17)
    for offset in (1.02, 3.02):
        score.note(DRUMS, bar + offset, 38, .13, energy + 5)
    if variation % 4 == 3:
        score.note(DRUMS, bar + 2.78, 38, .10, energy - 12)
        score.note(DRUMS, bar + 3.60, 45, .13, energy + 3)


def menu_score():
    score = Score(bpm=96, bars=32, seed=740)
    # Dm9 / Bbmaj7 / Fadd9 / C6, a Gm bridge, and a return through A7.
    main = [
        (38, (53, 57, 60, 64)), (34, (53, 57, 62, 65)),
        (41, (53, 57, 60, 67)), (36, (52, 55, 57, 62)),
        (38, (53, 57, 60, 64)), (34, (53, 57, 60, 62)),
        (43, (55, 58, 62, 65)), (33, (55, 57, 61, 64)),
    ]
    bridge = [
        (43, (55, 58, 62, 69)), (36, (52, 55, 60, 62)),
        (41, (53, 57, 64, 67)), (40, (52, 57, 60, 65)),
        (43, (55, 58, 62, 69)), (34, (53, 57, 62, 69)),
        (42, (54, 57, 60, 64)), (33, (55, 57, 61, 64)),
    ]
    theme = [
        [(0, 69, .72), (1.10, 72, .37), (1.66, 74, .84), (3, 76, .65)],
        [(0, 74, 1.35), (2, 69, .70), (3.10, 65, .52)],
        [(.55, 67, .48), (1.56, 69, .48), (2.15, 72, 1.52)],
        [(0, 71, .55), (1.10, 69, .64), (2.35, 67, 1.23)],
        [(0, 69, .60), (.78, 72, .39), (1.50, 74, 1.08), (3.14, 77, .49)],
        [(0, 76, .65), (1.18, 74, .54), (2.1, 72, .57), (3.10, 69, .62)],
        [(.40, 70, .70), (1.46, 74, .48), (2, 77, 1.45)],
        [(0, 76, .62), (1, 73, .72), (2.25, 69, 1.31)],
    ]
    bridge_theme = [
        [(0, 74, 1.15), (1.55, 77, .74), (2.70, 79, .82)],
        [(.25, 76, 1.35), (2, 72, .49), (2.9, 74, .72)],
        [(0, 77, 1.75), (2.55, 76, .68)],
        [(.35, 72, 1.15), (2.05, 69, 1.3)],
        [(0, 70, .64), (1.1, 74, .64), (2.2, 77, 1.39)],
        [(0, 81, 1.00), (1.5, 77, .59), (2.52, 74, .90)],
        [(.25, 76, 1.6), (2.48, 72, 1.0)],
        [(0, 73, .96), (1.45, 76, .7), (2.85, 69, .72)],
    ]
    for i in range(32):
        at = i * 4
        section, local = divmod(i, 8)
        root, voicing = (bridge if section == 2 else main)[local]
        score.chord(KEYS, at, voicing, 2.62 if section == 2 else 1.9, 52)
        if section != 2:
            answer = (voicing[1], voicing[2], voicing[3])
            score.chord(KEYS, at + (2.34 if local % 2 else 2.58), answer, .85, 44)
        for j, pulse in enumerate((.51, 1.10, 1.65, 2.52, 3.05, 3.58)):
            pitch = voicing[(1, 3, 2, 0, 2, 3)[j]]
            score.note(GUITAR, at + pulse, pitch + (12 if j in (1, 5) else 0),
                       .39 if j == 5 else .58, 55 if section == 2 else 48)
        if section == 2 or i < 4 or i >= 30:
            score.note(BASS, at, root, 2.44, 72)
            score.note(BASS, at + 2.62, root + 12, .74, 56)
        else:
            score.note(BASS, at, root, 1.47, 74)
            score.note(BASS, at + 1.60, root + 7, .57, 64)
            score.note(BASS, at + 2.34, root + 12, .78, 66)
            score.note(BASS, at + 3.38, root + (7 if local % 2 else 3), .37, 63)
            brushes(score, at, local, 51 if section == 3 else 45)

        if section in (0, 3):
            score.phrase(PIANO if section == 0 else VIBES, at, theme[local], 70)
        elif section == 1:
            score.phrase(VIBES, at, theme[local] if local % 2 == 0 else [
                (.58, theme[local][0][1], .5), (2.05, voicing[-1] + 12, 1.16)
            ], 69)
        else:
            score.phrase(FLUTE, at, bridge_theme[local], 66)
        if (section == 2 and local >= 4) or (section == 3 and local <= 5):
            score.chord(STRINGS, at + .14, (voicing[0], voicing[-1]), 3.36, 50)
    return score


def defeat():
    score = Score(76, 2, 81)
    score.chord(PIANO, 0, (48, 55, 62, 63), 2.15, 56, .055)
    score.chord(PIANO, 4, (44, 51, 58, 60), 2.65, 46, .060)
    score.phrase(PIANO, 0, [(0, 75, .78), (1.22, 72, .54), (2.26, 67, 1.19),
                          (4.55, 70, .78), (5.85, 67, 1.65)], 62)
    score.phrase(CELLO, 0, [(.38, 55, 2.74), (3.95, 51, 3.37)], 53)
    return score


def low_result():
    score = Score(116, 3, 82)
    for i, (root, chord) in enumerate([(41, (53, 57, 60, 67)),
                                       (36, (52, 58, 62, 67)),
                                       (41, (53, 57, 62, 65))]):
        at = 4 * i
        score.note(BASS, at, root, 1.3, 65)
        score.note(BASS, at + 2.07, root + 7, .83, 52)
        score.chord(GUITAR, at + .51, chord, 1.3, 68, .05)
        score.chord(GUITAR, at + 2.65, chord[1:], .91, 57, .04)
        if i < 2:
            brushes(score, at, i, 44)
    score.phrase(VIBES, 0, [(0, 69, .61), (1.11, 72, .49), (2.03, 74, .83),
                            (4.51, 70, .47), (5.27, 67, .58), (6.62, 64, 1.1),
                            (8, 65, 2.64)], 73)
    return score


def mid_result():
    score = Score(112, 3, 83)
    for i, (root, chord) in enumerate([(43, (55, 59, 64, 67)),
                                       (38, (54, 57, 60, 64)),
                                       (43, (55, 59, 62, 69))]):
        at = i * 4
        score.chord(PIANO, at, chord, 1.0 if i < 2 else 2.8, 62)
        if i < 2:
            score.chord(PIANO, at + 1.53, chord[::-1], .59, 55)
            score.chord(GUITAR, at + 2.55, chord, .74, 51)
            brushes(score, at, i, 49)
        score.phrase(BASS, at, [(0, root, 1.5), (2, root + 7, .74)], 69)
    score.phrase(PIANO, 0, [(0, 71, .46), (.57, 74, .60), (1.55, 81, .76),
                            (2.60, 79, .75), (4, 78, .65), (5.05, 76, .48),
                            (6.16, 74, .72), (8, 79, 2.60)], 76)
    score.phrase(VIBES, 0, [(2.1, 86, .5), (3.16, 83, .49), (7.10, 81, .42), (8.10, 83, 2.5)], 61)
    return score


def high_result():
    score = Score(130, 4, 84)
    chords = [(41, (53, 60, 64, 69)), (46, (53, 58, 62, 69)),
              (48, (55, 58, 62, 67)), (41, (53, 57, 60, 67))]
    for i, (root, chord) in enumerate(chords):
        at = i * 4
        score.chord(PIANO, at, chord, 1.32 if i < 3 else 2.65, 78)
        score.note(BASS, at, root, 1.46 if i < 3 else 2.4, 75)
        score.chord(STRINGS, at + .28, chord[1:], 3.15 if i < 3 else 2.5, 55)
        if i < 3:
            score.chord(PIANO, at + 2.15, chord[1:], .79, 67)
            brushes(score, at, i, 58)
    score.phrase(HORN, 0, [(0, 65, .75), (1.05, 69, .7), (2, 72, 1.24),
                           (4, 74, 1.36), (6, 77, .70), (7.1, 76, .65),
                           (8, 74, .74), (9, 72, .72), (10.15, 67, 1.43),
                           (12, 77, 2.8)], 82)
    score.note(DRUMS, 12, 49, 1.2, 80)
    return score


def ideal_result():
    score = Score(118, 4, 85)
    chords = [(38, (54, 57, 61, 64)), (43, (55, 59, 62, 69)),
              (45, (55, 57, 61, 64)), (38, (54, 57, 61, 64))]
    for i, (root, chord) in enumerate(chords):
        at = i * 4
        score.chord(PIANO, at, (root + 12, *chord), 1.6 if i < 3 else 2.9, 76, .04)
        score.chord(STRINGS, at, chord, 3.55 if i < 3 else 3.1, 59)
        score.note(BASS, at, root, 2.5, 72)
        arpeggio = (*chord, chord[0]+12, chord[1]+12, chord[2]+12, chord[3]+12)
        for j, pitch in enumerate(arpeggio if i < 3 else arpeggio[:6]):
            score.note(HARP, at + .12 + j * .32, pitch, .65, 65 + j)
    score.phrase(HORN, 0, [(0, 69, .60), (.75, 74, .67), (1.5, 78, 1.6),
                           (4, 76, .67), (4.75, 74, .65), (5.5, 71, 1.47),
                           (8, 73, .70), (9, 76, .75), (10, 81, 1.54),
                           (12, 78, 2.7)], 85)
    score.phrase(VIBES, 0, [(1.52, 86, .95), (6.05, 81, .85),
                            (10.06, 85, 1.11), (12.07, 90, 2.71)], 69)
    for beat, velocity in [(0, 72), (8, 74), (10.75, 55), (11.12, 65), (12, 87)]:
        score.note(DRUMS, beat, 36, .22, velocity)
    score.note(DRUMS, 12, 49, 1.2, 85)
    return score


def load_fluidsynth():
    lib = ct.CDLL(find_library('fluidsynth') or 'libfluidsynth.so.3')
    pointer, integer, real, string = ct.c_void_p, ct.c_int, ct.c_double, ct.c_char_p
    signatures = {
        'new_fluid_settings': (pointer,),
        'delete_fluid_settings': (None, pointer),
        'fluid_settings_setnum': (integer, pointer, string, real),
        'new_fluid_synth': (pointer, pointer),
        'delete_fluid_synth': (None, pointer),
        'fluid_synth_sfload': (integer, pointer, string, integer),
        'fluid_synth_program_select': (integer, pointer, integer, integer, integer, integer),
        'fluid_synth_cc': (integer, pointer, integer, integer, integer),
        'fluid_synth_noteon': (integer, pointer, integer, integer, integer),
        'fluid_synth_noteoff': (integer, pointer, integer, integer),
        'fluid_synth_write_float': (integer, pointer, integer, pointer, integer, integer,
                                    pointer, integer, integer),
        'fluid_synth_set_reverb_group_level': (integer, pointer, integer, real),
        'fluid_synth_set_reverb_group_roomsize': (integer, pointer, integer, real),
    }
    for name, (result, *arguments) in signatures.items():
        function = getattr(lib, name)
        function.argtypes, function.restype = arguments, result
    return lib


def render(lib, soundfont, score, target, loop=False):
    settings = lib.new_fluid_settings()
    lib.fluid_settings_setnum(settings, b'synth.sample-rate', RATE)
    lib.fluid_settings_setnum(settings, b'synth.gain', .6)
    synth = lib.new_fluid_synth(settings)
    try:
        bank = lib.fluid_synth_sfload(synth, bytes(soundfont), 0)
        if bank < 0:
            raise ValueError(f'Cannot load {soundfont}')
        for channel, (preset, pan, volume, reverb) in INSTRUMENTS.items():
            if lib.fluid_synth_program_select(synth, channel, bank, 128 if channel == DRUMS else 0, preset):
                raise ValueError(f'SoundFont missing preset {preset} for channel {channel}')
            for controller, value in [(7, volume), (10, pan), (91, reverb)]:
                lib.fluid_synth_cc(synth, channel, controller, value)
        lib.fluid_synth_set_reverb_group_level(synth, -1, .43)
        lib.fluid_synth_set_reverb_group_roomsize(synth, -1, .37)

        frames = round(score.beats * score.seconds_per_beat * RATE)
        copies = 2 if loop else 1
        end = frames * copies + (0 if loop else round(.85 * RATE))
        out = (ct.c_float * (end * 2))()
        # Pre-roll the loop so instrument releases and room reflections cross its boundary.
        events = sorted((sample + cycle * frames, channel, pitch, velocity)
                        for cycle in range(copies)
                        for sample, channel, pitch, velocity in score.events
                        if sample + cycle * frames < end)
        cursor = 0
        for sample, channel, pitch, velocity in [*events, (end, 0, 0, 0)]:
            if sample > cursor:
                lib.fluid_synth_write_float(synth, sample - cursor,
                                            out, cursor * 2, 2, out, cursor * 2 + 1, 2)
                cursor = sample
            if sample != end:
                if velocity:
                    lib.fluid_synth_noteon(synth, channel, pitch, velocity)
                else:
                    lib.fluid_synth_noteoff(synth, channel, pitch)
    finally:
        lib.delete_fluid_synth(synth)
        lib.delete_fluid_settings(settings)

    samples = memoryview(out).cast('B').cast('f')[frames * (copies - 1) * 2:]
    peak = max(abs(sample) for sample in samples)
    rms = math.sqrt(sum(sample * sample for sample in samples) / len(samples))
    if peak < 1e-5:
        raise ValueError(f'{target.name} rendered as silence')
    gain = min(.86 / peak, (.094 if loop else .125) / rms)
    fade_samples = int(RATE * .30) * 2 if not loop else 0
    body = len(samples) - fade_samples
    pcm = array('h', (round(sample * gain * 32767) for sample in samples[:body]))
    if fade_samples:
        pcm.extend(round(sample * gain * 32767 * (1 - i / fade_samples))
                   for i, sample in enumerate(samples[body:]))
    if sys.byteorder == 'big':
        pcm.byteswap()
    with wave.open(str(target), 'wb') as wav:
        wav.setparams((2, 2, RATE, 0, 'NONE', 'not compressed'))
        wav.writeframes(pcm.tobytes())
    print(f'{target.name}: {len(pcm) / (RATE * 2):.2f} s, stereo')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('soundfont', type=Path)
    parser.add_argument('--output', type=Path, default=Path(__file__).resolve().parent / 'music')
    options = parser.parse_args()
    options.output.mkdir(parents=True, exist_ok=True)
    lib = load_fluidsynth()
    render(lib, options.soundfont, menu_score(), options.output / 'menu.wav', loop=True)
    for rank, compose in [('defeat', defeat), ('low', low_result), ('mid', mid_result),
                          ('high', high_result), ('ideal', ideal_result)]:
        render(lib, options.soundfont, compose(), options.output / f'result-{rank}.wav')


if __name__ == '__main__':
    main()
