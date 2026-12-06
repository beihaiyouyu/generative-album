"""album.py -- compose and render the album "Second Sky" with engine.py.

Run:  python3 album.py
Out:  tracks/01-....mp3 ... tracks/08-....mp3  and  cover.png

Every track is built from a seeded RNG, so re-running reproduces the
exact same album.  WAV renders are temporary: each is encoded to MP3
with ffmpeg (libmp3lame, 192 kbps) and then deleted.
"""

import math
import os
import random
import subprocess
import sys
import time

from engine import (SR, Track, chord_notes, midi_freq, scale_notes,
                    write_png)

HERE = os.path.dirname(os.path.abspath(__file__))
TRACK_DIR = os.path.join(HERE, 'tracks')

BEAT = 60.0  # helper: seconds per beat at a given bpm -> use bpm() below


def bpm(v):
    return 60.0 / v


# ---------------------------------------------------------------------------
# track builders -- each returns a finished engine.Track
# ---------------------------------------------------------------------------
def build_first_light():
    """Ambient dawn: slow maj7 pads, a low drone, sparse FM bells."""
    dur = 84.0
    tr = Track(dur, seed=101)
    prog = [(48, 'maj7'), (52, 'min7'), (41, 'maj7'), (43, 'maj7'),
            (45, 'min7'), (41, 'maj7'), (48, 'maj7'), (43, 'add9')]
    step = dur / len(prog)
    for i, (root, q) in enumerate(prog):
        t = i * step
        tr.pad_chord(t, step + 2.0,
                     [midi_freq(m) for m in chord_notes(root + 12, q)],
                     gain=0.16, bright=0.13, attack=2.5, release=3.0)
        tr.tone(t, step + 1.0, midi_freq(root), kind='sine', gain=0.10,
                attack=1.5, decay=0.5, sustain=0.9, release=2.0)
    rng = tr.rng
    scale = scale_notes(72, 'lydian')
    t = 3.0
    while t < dur - 6:
        m = rng.choice(scale)
        tr.fm(t, 4.0, midi_freq(m), gain=rng.uniform(0.07, 0.13),
              pan=rng.uniform(-0.6, 0.6), ratio=2.0, index=2.4, tau=1.9)
        t += rng.uniform(4.5, 9.0)
    # a gentle triad melody in the last third
    for i, m in enumerate([76, 79, 83, 79, 76, 74, 72]):
        tr.tone(56.0 + i * 3.4, 3.0, midi_freq(m), kind='tri', gain=0.07,
                attack=0.4, decay=0.4, sustain=0.6, release=1.2,
                pan=0.15 if i % 2 else -0.15)
    return tr


def build_paper_moon():
    """Piano-ish ballad in A minor, 76 BPM."""
    b = bpm(76)
    bar = 4 * b
    bars = 24
    tr = Track(bars * bar + 2.0, seed=202)
    cycle = [(45, 'min'), (41, 'maj'), (48, 'maj'), (43, 'maj')]  # Am F C G
    rng = tr.rng
    for bar_i in range(bars):
        root, q = cycle[(bar_i // 2) % 4]
        t0 = bar_i * bar
        tones = chord_notes(root + 12, q)
        # arpeggiated piano chord, eighth notes
        pattern = [0, 1, 2, 1, 0, 2, 1, 2]
        for e in range(8):
            m = tones[pattern[e] % len(tones)]
            tr.piano(t0 + e * b / 2, b * 0.9, midi_freq(m),
                     gain=0.13 if e % 2 == 0 else 0.10,
                     pan=-0.1 if e % 2 == 0 else 0.1)
        # bass on beats 1 and 3
        tr.bass(t0, b * 0.9, midi_freq(root - 12), gain=0.30)
        tr.bass(t0 + 2 * b, b * 0.9, midi_freq(root - 12), gain=0.24)
        # soft pad under the 2nd and 3rd cycles
        if bar_i >= 8 and bar_i % 2 == 0:
            tr.pad_chord(t0, bar * 2,
                         [midi_freq(m) for m in chord_notes(root + 12, q)],
                         gain=0.045, bright=0.10, attack=1.2, release=1.5)
    # melody: one phrase per 2 bars, from bar 2 on
    scale = scale_notes(69, 'minor')
    for phrase in range(2, bars, 2):
        t0 = phrase * bar
        idx = rng.randrange(3, len(scale) - 2)
        pos = 0.0
        while pos < 7.0:
            step_beats = rng.choice([0.5, 1.0, 1.0, 1.5, 2.0])
            if rng.random() > 0.18:  # occasional rest
                m = scale[idx]
                tr.piano(t0 + pos * b, step_beats * b * 0.95,
                         midi_freq(m), gain=0.20, pan=0.05)
            idx = max(0, min(len(scale) - 1,
                             idx + rng.choice([-2, -1, -1, 0, 1, 1, 2])))
            pos += step_beats
    return tr


def build_pulse_garden():
    """Electronic pulse in D minor, 112 BPM."""
    b = bpm(112)
    bar = 4 * b
    bars = 32
    tr = Track(bars * bar + 2.0, seed=303)
    prog = [(50, 'min', 38), (50, 'min', 38), (46, 'maj', 34),
            (48, 'maj', 36)]  # Dm Dm Bb C (chord root, quality, bass root)
    rng = tr.rng
    for bar_i in range(bars):
        root, q, bass_root = prog[(bar_i // 2) % 4]
        t0 = bar_i * bar
        if bar_i % 2 == 0:
            tr.pad_chord(t0, bar * 2,
                         [midi_freq(m) for m in chord_notes(root + 12, q)],
                         gain=0.06, bright=0.10, attack=0.8, release=1.0)
        # driving eighth-note bass
        for e in range(8):
            m = bass_root + (12 if e == 7 and rng.random() < 0.5 else 0)
            tr.bass(t0 + e * b / 2, b * 0.42, midi_freq(m), gain=0.30,
                    kind='square')
        # 16th-note arpeggio
        tones = chord_notes(root + 24, q)
        seq = tones + tones[-2::-1]
        for s in range(16):
            m = seq[s % len(seq)]
            tr.tone(t0 + s * b / 4, b * 0.22, midi_freq(m), kind='saw',
                    gain=0.055, attack=0.004, decay=0.05, sustain=0.3,
                    release=0.04, pan=-0.25 if s % 2 else 0.25)
        # drums
        for beat_i in range(4):
            tr.kick(t0 + beat_i * b, gain=0.75)
            if bar_i >= 4:
                tr.hat(t0 + beat_i * b + b / 2, gain=0.16, dur=0.05)
    # sparse lead in the second half
    scale = scale_notes(62, 'dorian')
    idx = 5
    for bar_i in range(16, bars):
        t0 = bar_i * bar
        if rng.random() < 0.75:
            m = scale[idx]
            tr.tone(t0, b * 1.8, midi_freq(m), kind='tri', gain=0.13,
                    attack=0.02, decay=0.2, sustain=0.6, release=0.4)
            idx = max(0, min(len(scale) - 1,
                             idx + rng.choice([-3, -1, 0, 2, 3])))
    return tr


def build_music_box_waltz():
    """Music-box waltz in F major, 3/4 at 92 BPM."""
    b = bpm(92)
    bar = 3 * b
    bars = 34
    tr = Track(bars * bar + 1.5, seed=404)
    cycle = [(53, 'maj'), (58, 'maj'), (53, 'maj'), (48, 'maj'),
             (50, 'min'), (58, 'maj'), (53, 'maj'), (48, 'dom7')]
    rng = tr.rng
    scale = scale_notes(77, 'major')
    idx = 4
    for bar_i in range(bars):
        root, q = cycle[bar_i % len(cycle)]
        t0 = bar_i * bar
        # bass on beat 1
        tr.tone(t0, b * 0.8, midi_freq(root - 12), kind='sine', gain=0.16,
                attack=0.01, decay=0.2, sustain=0.5, release=0.2)
        # chord sparkle on beats 2 and 3
        tones = chord_notes(root + 24, q)
        for beat_i in (1, 2):
            m = tones[(beat_i + bar_i) % len(tones)]
            tr.fm(t0 + beat_i * b, 0.5, midi_freq(m), gain=0.05,
                  ratio=2.0, index=1.6, tau=0.22)
        # melody: 1-3 music-box notes per bar
        n_notes = rng.choice([1, 2, 2, 3])
        slots = rng.sample([0.0, 0.5, 1.0, 1.5, 2.0, 2.5], n_notes)
        for s in sorted(slots):
            m = scale[idx]
            tr.fm(t0 + s * b, 1.1, midi_freq(m), gain=0.16,
                  pan=rng.uniform(-0.2, 0.2), ratio=2.76, index=2.0,
                  tau=0.38)
            idx = max(0, min(len(scale) - 1,
                             idx + rng.choice([-2, -1, 0, 1, 2])))
    return tr


def build_deep_field():
    """Deep drone meditation, ~96 s."""
    dur = 96.0
    tr = Track(dur, seed=505)
    # sub drone for the whole piece
    tr.tone(0.0, dur, midi_freq(33), kind='sine', gain=0.20,
            attack=6.0, decay=1.0, sustain=1.0, release=8.0)
    tr.tone(0.0, dur, midi_freq(45), kind='tri', gain=0.05,
            attack=8.0, decay=1.0, sustain=1.0, release=8.0)
    prog = [(45, 'add9'), (41, 'maj7'), (48, 'maj7'), (40, 'min7'),
            (45, 'add9'), (41, 'maj7')]
    step = dur / len(prog)
    for i, (root, q) in enumerate(prog):
        tr.pad_chord(i * step, step + 3.0,
                     [midi_freq(m) for m in chord_notes(root + 12, q)],
                     gain=0.15, bright=0.09, attack=4.0, release=5.0)
    rng = tr.rng
    scale = scale_notes(81, 'pent_minor')
    t = 6.0
    while t < dur - 8:
        m = rng.choice(scale)
        tr.fm(t, 6.0, midi_freq(m), gain=rng.uniform(0.05, 0.09),
              pan=rng.uniform(-0.7, 0.7), ratio=2.0, index=2.0, tau=2.6)
        t += rng.uniform(8.0, 14.0)
    return tr


def build_sun_arcade():
    """Upbeat arpeggio pop in G major, 124 BPM."""
    b = bpm(124)
    bar = 4 * b
    bars = 36
    tr = Track(bars * bar + 1.5, seed=606)
    cycle = [(55, 'maj'), (48, 'maj'), (52, 'min'), (50, 'maj')]  # G C Em D
    rng = tr.rng
    for bar_i in range(bars):
        root, q = cycle[bar_i % 4]
        t0 = bar_i * bar
        tones = chord_notes(root + 12, q)
        # plucky eighth-note arpeggio
        for e in range(8):
            m = tones[[0, 1, 2, 1][e % 4]] + (12 if e >= 6 else 0)
            tr.fm(t0 + e * b / 2, 0.30, midi_freq(m), gain=0.11,
                  ratio=2.0, index=1.4, tau=0.16,
                  pan=-0.15 if e % 2 else 0.15)
        # bouncy bass
        for e in range(8):
            if e % 2 == 0:
                m = (root - 12) + (12 if e == 6 else 0)
                tr.bass(t0 + e * b / 2, b * 0.4, midi_freq(m), gain=0.28)
        if bar_i >= 2:
            for beat_i in range(4):
                tr.kick(t0 + beat_i * b, gain=0.7)
                tr.hat(t0 + beat_i * b + b / 2, gain=0.14, dur=0.045)
        if bar_i >= 8:
            for beat_i in (1, 3):
                tr.hat(t0 + beat_i * b, gain=0.20, dur=0.10)  # accent "clap"
    # chiptune-ish lead, second half
    scale = scale_notes(67, 'pent_major')
    idx = 3
    for bar_i in range(8, bars):
        t0 = bar_i * bar
        pos = 0.0
        while pos < 3.5:
            step_beats = rng.choice([0.5, 0.5, 1.0, 1.0, 2.0])
            if rng.random() > 0.25:
                tr.tone(t0 + pos * b, step_beats * b * 0.9,
                        midi_freq(scale[idx] + 12), kind='square',
                        gain=0.055, attack=0.005, decay=0.06, sustain=0.7,
                        release=0.05)
            idx = max(0, min(len(scale) - 1,
                             idx + rng.choice([-2, -1, 1, 2])))
            pos += step_beats
    return tr


def build_rain_over_old_town():
    """Melancholy strings-pad in E minor."""
    dur = 82.0
    tr = Track(dur, seed=707)
    prog = [(40, 'min7'), (48, 'maj7'), (43, 'maj7'), (50, 'maj7'),
            (40, 'min7'), (48, 'maj7'), (45, 'min7'), (47, 'dom7')]
    step = dur / len(prog)
    rng = tr.rng
    scale = scale_notes(64, 'minor')
    idx = 6
    for i, (root, q) in enumerate(prog):
        t0 = i * step
        tr.pad_chord(t0, step + 2.5,
                     [midi_freq(m) for m in chord_notes(root + 12, q)],
                     gain=0.155, bright=0.20, attack=2.5, release=3.0)
        tr.tone(t0, step, midi_freq(root), kind='sine', gain=0.09,
                attack=1.0, decay=0.5, sustain=0.9, release=2.0)
        # one or two long legato melody tones per chord
        for k in range(rng.choice([1, 2])):
            m = scale[idx]
            start = t0 + k * step / 2 + rng.uniform(0.0, 0.8)
            tr.tone(start, rng.uniform(3.0, 5.0), midi_freq(m + 12),
                    kind='tri', gain=0.11, attack=0.5, decay=0.6,
                    sustain=0.65, release=1.6,
                    pan=rng.uniform(-0.3, 0.3))
            idx = max(0, min(len(scale) - 1,
                             idx + rng.choice([-2, -1, 0, 1, 2])))
    # sparse piano echoes in the second half
    for i, m in enumerate([76, 74, 71, 69, 71, 74]):
        tr.piano(44.0 + i * 5.5, 2.5, midi_freq(m), gain=0.10, pan=-0.2)
    return tr


def build_night_drive():
    """Synthwave-lite in A minor, 100 BPM."""
    b = bpm(100)
    bar = 4 * b
    bars = 35
    tr = Track(bars * bar + 1.5, seed=808)
    prog = [(45, 'min'), (45, 'min'), (41, 'maj'), (43, 'maj')]  # Am Am F G
    rng = tr.rng
    for bar_i in range(bars):
        root, q = prog[(bar_i // 2) % 4] if bar_i < 32 else (45, 'min')
        t0 = bar_i * bar
        if bar_i % 2 == 0:
            tr.pad_chord(t0, bar * 2,
                         [midi_freq(m) for m in chord_notes(root + 12, q)],
                         gain=0.075, bright=0.13, attack=0.6, release=1.2)
        # driving eighth-note bass
        for e in range(8):
            m = (root - 12) + (12 if e == 7 and bar_i % 4 == 3 else 0)
            tr.bass(t0 + e * b / 2, b * 0.40, midi_freq(m), gain=0.30,
                    kind='saw')
        for beat_i in range(4):
            tr.kick(t0 + beat_i * b, gain=0.8)
            tr.hat(t0 + beat_i * b + b / 2, gain=0.15, dur=0.06)
        if bar_i % 4 == 3:
            tr.hat(t0 + bar - b / 4, gain=0.18, dur=0.22)  # open hat pickup
    # saw lead with a walking motif, bars 8..31
    scale = scale_notes(57, 'minor')
    idx = 7
    for bar_i in range(8, 32):
        t0 = bar_i * bar
        pos = 0.0
        while pos < 3.6:
            step_beats = rng.choice([1.0, 1.0, 2.0, 0.5])
            if rng.random() > 0.2:
                tr.tone(t0 + pos * b, step_beats * b * 0.92,
                        midi_freq(scale[idx] + 12), kind='saw', gain=0.085,
                        attack=0.04, decay=0.25, sustain=0.55, release=0.3,
                        pan=0.05)
            idx = max(0, min(len(scale) - 1,
                             idx + rng.choice([-3, -2, -1, 1, 2, 4])))
            pos += step_beats
    # bell sparkle outro
    tones = chord_notes(69, 'min')
    for i in range(8):
        tr.fm(32 * bar + i * b * 0.75, 1.4,
              midi_freq(tones[i % len(tones)] + 12), gain=0.09,
              ratio=2.0, index=2.0, tau=0.7,
              pan=-0.4 + 0.1 * i)
    return tr


TRACKS = [
    ('first-light',         'First Light',         build_first_light),
    ('paper-moon',          'Paper Moon',          build_paper_moon),
    ('pulse-garden',        'Pulse Garden',        build_pulse_garden),
    ('music-box-waltz',     'Music Box Waltz',     build_music_box_waltz),
    ('deep-field',          'Deep Field',          build_deep_field),
    ('sun-arcade',          'Sun Arcade',          build_sun_arcade),
    ('rain-over-old-town',  'Rain Over Old Town',  build_rain_over_old_town),
    ('night-drive',         'Night Drive',         build_night_drive),
]


# ---------------------------------------------------------------------------
# album cover: procedural nebula + geometry, rendered at low res and
# upscaled, with a golden ring system and star field on top
# ---------------------------------------------------------------------------
def make_cover(path, size=1024):
    rng = random.Random(2026)
    low = 256
    palette = [(88, 60, 180), (40, 140, 200), (200, 70, 160),
               (240, 160, 70), (60, 200, 190)]
    blobs = []
    for _ in range(16):
        blobs.append((rng.uniform(0, low), rng.uniform(0, low),
                      rng.uniform(28, 115), rng.choice(palette),
                      rng.uniform(0.25, 0.75)))
    # low-res nebula field over a vertical gradient
    field = [[(0.0, 0.0, 0.0)] * low for _ in range(low)]
    for y in range(low):
        fy = y / low
        base = (10 + 14 * fy, 12 + 6 * fy, 34 + 26 * (1 - fy))
        for x in range(low):
            r, g, bl = base
            for bx, by, brad, col, amp in blobs:
                dx = x - bx
                dy = y - by
                d2 = dx * dx + dy * dy
                if d2 < brad * brad:
                    f = (1.0 - math.sqrt(d2) / brad) ** 2 * amp
                    r += col[0] * f
                    g += col[1] * f
                    bl += col[2] * f
            field[y][x] = (r, g, bl)
    # bilinear upscale to full size
    rgb = bytearray(size * size * 3)
    for y in range(size):
        fy = y * (low - 1) / (size - 1)
        y0 = int(fy)
        y1 = min(y0 + 1, low - 1)
        wy = fy - y0
        for x in range(size):
            fx = x * (low - 1) / (size - 1)
            x0 = int(fx)
            x1 = min(x0 + 1, low - 1)
            wx = fx - x0
            i = (y * size + x) * 3
            for c in range(3):
                v = (field[y0][x0][c] * (1 - wx) * (1 - wy) +
                     field[y0][x1][c] * wx * (1 - wy) +
                     field[y1][x0][c] * (1 - wx) * wy +
                     field[y1][x1][c] * wx * wy)
                rgb[i + c] = max(0, min(255, int(v)))
    # golden rings + glowing disc, centered slightly above middle
    cx, cy = size * 0.5, size * 0.44
    rings = [(150.0, 1.0), (225.0, 0.75), (318.0, 0.5)]
    for y in range(size):
        dy = y - cy
        for x in range(size):
            dx = x - cx
            d = math.sqrt(dx * dx + dy * dy)
            i = (y * size + x) * 3
            if d < 120.0:  # the "second sky" disc
                f = (1.0 - d / 120.0) ** 1.5
                rgb[i] = min(255, int(rgb[i] + 235 * f))
                rgb[i + 1] = min(255, int(rgb[i + 1] + 205 * f))
                rgb[i + 2] = min(255, int(rgb[i + 2] + 140 * f))
            for rad, amp in rings:
                if abs(d - rad) < 2.2:
                    rgb[i] = min(255, int(rgb[i] + 200 * amp))
                    rgb[i + 1] = min(255, int(rgb[i + 1] + 160 * amp))
                    rgb[i + 2] = min(255, int(rgb[i + 2] + 60 * amp))
    # stars
    for _ in range(750):
        x = rng.randrange(size)
        y = rng.randrange(size)
        b = rng.uniform(90, 255)
        i = (y * size + x) * 3
        rgb[i] = min(255, int(rgb[i] + b))
        rgb[i + 1] = min(255, int(rgb[i + 1] + b))
        rgb[i + 2] = min(255, int(rgb[i + 2] + b * 0.95))
    write_png(path, size, size, bytes(rgb))


# ---------------------------------------------------------------------------
# render pipeline
# ---------------------------------------------------------------------------
def main():
    os.makedirs(TRACK_DIR, exist_ok=True)
    total0 = time.time()
    for i, (slug, title, builder) in enumerate(TRACKS, 1):
        t0 = time.time()
        tr = builder()
        wav = os.path.join(TRACK_DIR, f'{i:02d}-{slug}.wav')
        mp3 = os.path.join(TRACK_DIR, f'{i:02d}-{slug}.mp3')
        tr.save_wav(wav)
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', wav,
                        '-codec:a', 'libmp3lame', '-b:a', '192k', mp3],
                       check=True)
        os.remove(wav)
        print(f'[{i:02d}] {title:<20} {tr.duration:6.1f}s audio   '
              f'rendered in {time.time() - t0:6.1f}s', flush=True)
    cover = os.path.join(HERE, 'cover.png')
    t0 = time.time()
    make_cover(cover)
    print(f'cover.png written in {time.time() - t0:.1f}s')
    print(f'ALL DONE in {time.time() - total0:.1f}s')


if __name__ == '__main__':
    sys.exit(main())
