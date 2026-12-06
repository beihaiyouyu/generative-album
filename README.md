# Second Sky — a generative album

![Album cover](cover.png)

**Second Sky** is an eight-track instrumental album composed and rendered
entirely by Python code. There are no samples, no recordings and no
third-party libraries: every note is synthesized from oscillators,
envelopes and seeded randomness by the engine in this repository, then
mixed to stereo and encoded to MP3. Re-running the build reproduces the
exact same album, note for note.

## Track list

| # | Track | Length | Mood |
|---|-------|--------|------|
| 1 | [First Light](tracks/01-first-light.mp3) | 1:24 | Ambient dawn — slow major-7 pads, a low drone and sparse FM bells over a Lydian sky |
| 2 | [Paper Moon](tracks/02-paper-moon.mp3) | 1:18 | Piano-ish ballad in A minor — arpeggiated chords and a wandering melody at 76 BPM |
| 3 | [Pulse Garden](tracks/03-pulse-garden.mp3) | 1:11 | Electronic pulse in D minor — driving bass, 16th-note arpeggios, four-on-the-floor at 112 BPM |
| 4 | [Music Box Waltz](tracks/04-music-box-waltz.mp3) | 1:08 | A music box in F major — FM bells dancing a 3/4 waltz at 92 BPM |
| 5 | [Deep Field](tracks/05-deep-field.mp3) | 1:36 | Drone meditation — a sub-bass anchor, slowly shifting pads, distant bells |
| 6 | [Sun Arcade](tracks/06-sun-arcade.mp3) | 1:11 | Upbeat arcade pop in G major — plucky arpeggios and a chiptune lead at 124 BPM |
| 7 | [Rain Over Old Town](tracks/07-rain-over-old-town.mp3) | 1:22 | Melancholy strings-pad in E minor — long legato tones and piano echoes |
| 8 | [Night Drive](tracks/08-night-drive.mp3) | 1:26 | Synthwave-lite — eighth-note saw bass, gated pads and a night-highway lead at 100 BPM |

Total running time: 10 minutes 35 seconds.

## How it works

- **`engine.py`** — the synth/composition library (standard library only):
  - Wavetable oscillators (sine, saw, triangle, square) with ADSR envelopes
  - An FM voice for bells, plucks and music-box tones
  - A harmonic "piano-ish" voice with per-harmonic decay
  - A pad voice: detuned saw chords through a one-pole lowpass
  - A bass voice, plus noise-based percussion (kick, hat, shaker)
  - Scales, chord progressions and seeded randomness
  - Note-event rendering into float arrays — each note is rendered into
    the stereo mix individually, never one giant per-sample loop over
    the whole song — with a gentle soft limiter on export
  - WAV writing via the stdlib `wave` module, plus a minimal PNG writer
- **`album.py`** — one builder function per track (key, tempo,
  progression, arrangement), the procedural cover art generator, and
  the render pipeline: render WAV → encode MP3 with ffmpeg → delete WAV.
- **`cover.png`** — the album cover, also generated in code: a nebula
  field rendered at low resolution and upscaled, a golden ring system,
  a glowing disc and 750 stars.

## Regenerate the album

Requirements: Python 3.9+ and `ffmpeg` (only for the MP3 encoding step).

```bash
python3 album.py
```

This re-renders all eight tracks into `tracks/` and rewrites `cover.png`.
A full build takes roughly 5–8 minutes on a typical machine — pure-Python
synthesis is honest work. Every track uses a fixed seed, so the output is
fully deterministic.

Want a different album? Change a seed, a progression or a tempo in
`album.py` — or write a new builder with the voices in `engine.py`.

## License

MIT — see [LICENSE](LICENSE). Copyright 2026 beihaiyouyu.
The code and the music it generates are both yours to use under the
MIT License.
