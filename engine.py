"""engine.py -- a tiny generative-music engine (Python standard library only).

Building blocks:
  * wavetable oscillators (sine / saw / triangle / square)
  * FM bell & pluck voices, a harmonic "piano-ish" voice
  * a pad voice (detuned saws through a one-pole lowpass)
  * a bass voice, plus noise-based percussion (kick / hat / shaker)
  * ADSR envelopes, scales, chord progressions, seeded randomness
  * note-event rendering into float arrays (event by event, never one
    giant per-sample loop over the whole song)
  * stereo mixing with gentle soft limiting, WAV export via `wave`

Everything renders at 44 100 Hz.  No third-party packages are used.
"""

import math
import random
import struct
import wave
import zlib
from array import array

SR = 44100
TABLE_N = 2048
_MASK = TABLE_N - 1


# --------------------------------------------------------------------------
# wavetables
# --------------------------------------------------------------------------
def _build_tables():
    sine = array('f', (math.sin(2.0 * math.pi * i / TABLE_N)
                       for i in range(TABLE_N)))
    saw = array('f', (2.0 * (i / TABLE_N) - 1.0 for i in range(TABLE_N)))
    tri_vals = []
    for i in range(TABLE_N):
        x = i / TABLE_N
        tri_vals.append(2.0 * abs(2.0 * (x - math.floor(x + 0.5))) - 1.0)
    tri = array('f', tri_vals)
    square = array('f', (1.0 if i < TABLE_N // 2 else -1.0
                         for i in range(TABLE_N)))
    return {'sine': sine, 'saw': saw, 'tri': tri, 'square': square}


TABLES = _build_tables()


# --------------------------------------------------------------------------
# music theory helpers
# --------------------------------------------------------------------------
def midi_freq(m):
    """Frequency (Hz) of a MIDI note number."""
    return 440.0 * (2.0 ** ((m - 69) / 12.0))


SCALES = {
    'major':      [0, 2, 4, 5, 7, 9, 11],
    'minor':      [0, 2, 3, 5, 7, 8, 10],
    'lydian':     [0, 2, 4, 6, 7, 9, 11],
    'dorian':     [0, 2, 3, 5, 7, 9, 10],
    'mixolydian': [0, 2, 4, 5, 7, 9, 10],
    'pent_major': [0, 2, 4, 7, 9],
    'pent_minor': [0, 3, 5, 7, 10],
}

CHORDS = {
    'maj':  [0, 4, 7],
    'min':  [0, 3, 7],
    'maj7': [0, 4, 7, 11],
    'min7': [0, 3, 7, 10],
    'dom7': [0, 4, 7, 10],
    'add9': [0, 4, 7, 14],
    'min9': [0, 3, 7, 14],
    'sus4': [0, 5, 7],
    'dim':  [0, 3, 6],
    '5':    [0, 7],
}


def scale_notes(root_midi, scale, octaves=2):
    """All MIDI notes of `scale` above `root_midi`, spanning `octaves`."""
    steps = SCALES[scale]
    out = []
    for oct_ in range(octaves):
        for s in steps:
            out.append(root_midi + 12 * oct_ + s)
    out.append(root_midi + 12 * octaves)
    return out


def chord_notes(root_midi, quality):
    """MIDI notes of a chord built on `root_midi`."""
    return [root_midi + i for i in CHORDS[quality]]


# --------------------------------------------------------------------------
# the track: a stereo float mix you schedule note events onto
# --------------------------------------------------------------------------
class Track:
    def __init__(self, duration, seed=0):
        self.duration = float(duration)
        self.n = int(self.duration * SR)
        self.L = array('f', bytes(4 * self.n))
        self.R = array('f', bytes(4 * self.n))
        self.rng = random.Random(seed)
        # two seconds of white noise, reused by all percussion voices
        self.noise = array('f', (self.rng.uniform(-1.0, 1.0)
                                 for _ in range(2 * SR)))

    # -- low-level mixing --------------------------------------------------
    def _span(self, t, dur):
        start = int(t * SR)
        n = int(dur * SR)
        if start < 0:
            n += start
            start = 0
        if start + n > self.n:
            n = self.n - start
        return start, max(n, 0)

    @staticmethod
    def _pan_gains(gain, pan):
        ang = (pan + 1.0) * math.pi / 4.0
        return gain * math.cos(ang), gain * math.sin(ang)

    # -- oscillator tone with ADSR ----------------------------------------
    def tone(self, t, dur, freq, kind='sine', gain=0.3, pan=0.0,
             attack=0.01, decay=0.12, sustain=0.7, release=0.25,
             detune=0.0):
        """One wavetable note. `dur` includes the release tail."""
        table = TABLES[kind]
        start, n = self._span(t, dur)
        if n <= 0:
            return
        lg, rg = self._pan_gains(gain, pan)
        L, R = self.L, self.R
        inc = freq * (1.0 + detune) / SR * TABLE_N
        ph = 0.0
        ia = max(int(attack * SR), 1)
        idc = max(int(decay * SR), 1)
        ir = max(int(release * SR), 1)
        isus_start = ia + idc
        isus_end = n - ir
        if isus_end < isus_start:
            isus_end = isus_start
        for i in range(n):
            if i < ia:
                e = i / ia
            elif i < isus_start:
                e = 1.0 - (1.0 - sustain) * ((i - ia) / idc)
            elif i < isus_end:
                e = sustain
            else:
                e = sustain * (1.0 - (i - isus_end) / ir)
            v = table[int(ph) & _MASK] * e
            j = start + i
            L[j] += v * lg
            R[j] += v * rg
            ph += inc
            if ph >= TABLE_N:
                ph -= TABLE_N * int(ph / TABLE_N)

    # -- FM bell / pluck ----------------------------------------------------
    def fm(self, t, dur, freq, gain=0.3, pan=0.0, ratio=2.0, index=3.0,
           tau=0.6, mod_tau=None):
        """FM voice: bell-like for slow tau, music-box / pluck for fast."""
        start, n = self._span(t, dur)
        if n <= 0:
            return
        lg, rg = self._pan_gains(gain, pan)
        L, R = self.L, self.R
        if mod_tau is None:
            mod_tau = tau * 0.6
        wc = 2.0 * math.pi * freq / SR
        wm = wc * ratio
        pc = 0.0
        pm = 0.0
        for i in range(n):
            tt = i / SR
            e = math.exp(-tt / tau)
            em = math.exp(-tt / mod_tau)
            v = math.sin(pc + index * em * math.sin(pm)) * e
            j = start + i
            L[j] += v * lg
            R[j] += v * rg
            pc += wc
            pm += wm

    # -- piano-ish harmonic voice ------------------------------------------
    def piano(self, t, dur, freq, gain=0.3, pan=0.0, bright=1.0):
        """A few harmonics with individual exponential decays."""
        start, n = self._span(t, dur)
        if n <= 0:
            return
        lg, rg = self._pan_gains(gain, pan)
        L, R = self.L, self.R
        harms = [(1, 1.0, 1.6), (2, 0.55 * bright, 0.9),
                 (3, 0.28 * bright, 0.5), (4, 0.12 * bright, 0.28)]
        phases = [0.0, 0.0, 0.0, 0.0]
        incs = [2.0 * math.pi * freq * h / SR for h, _, _ in harms]
        for i in range(n):
            tt = i / SR
            v = 0.0
            for k in range(4):
                v += harms[k][1] * math.exp(-tt / harms[k][2]) \
                    * math.sin(phases[k])
                phases[k] += incs[k]
            # gentle overall fade at the very end to avoid clicks
            tail = 1.0
            remain = n - i
            if remain < 512:
                tail = remain / 512.0
            v *= tail
            j = start + i
            L[j] += v * lg
            R[j] += v * rg

    # -- pad: detuned saws -> one-pole lowpass ------------------------------
    def pad_chord(self, t, dur, freqs, gain=0.18, pan=0.0, bright=0.16,
                  attack=1.2, release=1.8):
        """A whole chord as one pad event (slow attack, lush detune)."""
        start, n = self._span(t, dur)
        if n <= 0:
            return
        table = TABLES['saw']
        buf = array('f', bytes(4 * n))
        voices = []
        for f in freqs:
            for det in (0.9977, 1.0023):
                voices.append(f * det / SR * TABLE_N)
        scale_v = 1.0 / max(len(voices), 1)
        for inc in voices:
            ph = self.rng.random() * TABLE_N
            for i in range(n):
                buf[i] += table[int(ph) & _MASK] * scale_v
                ph += inc
                if ph >= TABLE_N:
                    ph -= TABLE_N * int(ph / TABLE_N)
        lg, rg = self._pan_gains(gain, pan)
        L, R = self.L, self.R
        ia = max(int(attack * SR), 1)
        ir = max(int(release * SR), 1)
        y = 0.0
        for i in range(n):
            if i < ia:
                e = i / ia
            elif i > n - ir:
                e = (n - i) / ir
            else:
                e = 1.0
            y += bright * (buf[i] - y)
            v = y * e
            j = start + i
            L[j] += v * lg
            R[j] += v * rg

    # -- bass ----------------------------------------------------------------
    def bass(self, t, dur, freq, gain=0.35, pan=0.0, kind='tri'):
        self.tone(t, dur, freq, kind=kind, gain=gain * 0.55, pan=pan,
                  attack=0.008, decay=0.1, sustain=0.8, release=0.06)
        self.tone(t, dur, freq, kind='sine', gain=gain * 0.6, pan=pan,
                  attack=0.008, decay=0.1, sustain=0.85, release=0.06)

    # -- percussion ------------------------------------------------------------
    def kick(self, t, gain=0.9, pan=0.0):
        start, n = self._span(t, 0.30)
        if n <= 0:
            return
        lg, rg = self._pan_gains(gain, pan)
        L, R = self.L, self.R
        ph = 0.0
        for i in range(n):
            tt = i / SR
            f = 42.0 + 95.0 * math.exp(-tt / 0.045)
            ph += 2.0 * math.pi * f / SR
            v = math.sin(ph) * math.exp(-tt / 0.11)
            j = start + i
            L[j] += v * lg
            R[j] += v * rg

    def hat(self, t, gain=0.22, pan=0.0, dur=0.05):
        start, n = self._span(t, dur)
        if n <= 0:
            return
        lg, rg = self._pan_gains(gain, pan)
        L, R = self.L, self.R
        noise = self.noise
        off = self.rng.randrange(0, SR)
        tau = dur * 0.45
        prev = 0.0
        for i in range(n):
            raw = noise[(off + i) % len(noise)]
            hp = raw - prev
            prev = raw
            v = hp * math.exp(-(i / SR) / tau) * 0.8
            j = start + i
            L[j] += v * lg
            R[j] += v * rg

    def shaker(self, t, gain=0.12, pan=0.0, dur=0.18):
        self.hat(t, gain=gain, pan=pan, dur=dur)

    # -- export ------------------------------------------------------------------
    def _soft_limit(self, buf):
        peak = 0.0
        for v in buf:
            av = -v if v < 0.0 else v
            if av > peak:
                peak = av
        g = 1.0
        if peak > 0.89:
            g = 0.89 / peak
        out = array('f', bytes(4 * len(buf)))
        for i, v in enumerate(buf):
            x = v * g
            # fast tanh-like soft knee
            out[i] = x * (1.27 - 0.27 * x * x) if -1.0 < x < 1.0 else \
                (0.73 if x > 0 else -0.73)
        return out

    def save_wav(self, path):
        L = self._soft_limit(self.L)
        R = self._soft_limit(self.R)
        n = self.n
        pcm = array('h', bytes(4 * n))
        for i in range(n):
            pcm[2 * i] = int(max(-1.0, min(1.0, L[i])) * 32767)
            pcm[2 * i + 1] = int(max(-1.0, min(1.0, R[i])) * 32767)
        if struct.pack('=h', 1)[0] != 1:  # pragma: no cover - little-endian check
            pcm.byteswap()
        with wave.open(path, 'wb') as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(pcm.tobytes())


# --------------------------------------------------------------------------
# minimal PNG writer (used for the album cover)
# --------------------------------------------------------------------------
def write_png(path, width, height, rgb):
    """`rgb` is a bytes-like of width*height*3."""
    def chunk(tag, data):
        c = struct.pack('>I', len(data)) + tag + data
        c += struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
        return c

    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    png = b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', zlib.compress(bytes(raw), 6))
    png += chunk(b'IEND', b'')
    with open(path, 'wb') as f:
        f.write(png)
