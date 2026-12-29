---
name: andopy-audio
summary: Sound in Andopy programs with the built-in andopy_audio module (pygame.mixer, winsound, simpleaudio don't exist here): sound effects and music from WAV/MP3/FLAC/Ogg files, beeps, and generated audio streamed from numpy. Read before adding any sound.
---
# Sound: `andopy_audio`

Andopy has its own audio module, built on miniaudio. It's always available (no install). Desktop
options — pygame.mixer, winsound, simpleaudio, playsound, pyaudio, sounddevice — don't work on Andopy.
`andopy_audio` is Andopy-only, so mention that when code must also run on a desktop
(e.g. `try: import andopy_audio as audio except ImportError: audio = None`).

```python
import andopy_audio as audio
```

## Sound effects and music
- `snd = audio.Sound("jump.wav")` loads and decodes a file once: WAV, MP3, FLAC or Ogg Vorbis.
  Paths are relative to the script's folder. Load sounds at startup, not every time they play.
- `snd.play(volume=1.0, pan=0.0, pitch=1.0, loop=False)` starts a new **Voice** and returns it.
  The same Sound can play many times at once (overlapping shots, footsteps…).
- `audio.play("music.ogg", loop=True, volume=0.5)` — load-and-play in one call. Big compressed files
  (over 2 MB) are streamed from the file automatically; `Sound(path, stream=True)` forces that
  (a streamed Sound has only one voice: play() restarts it).
- `pan`: -1 left … 1 right. `pitch`: 2 = an octave up and twice as fast; 0.5 = an octave down.

## Voices (what play() returns)
- Properties, changeable while playing: `volume`, `pan`, `pitch`, `loop`, `position` (seconds, set to seek).
  Read-only: `playing`, `length`.
- Methods: `stop()` (stops and rewinds), `pause()`, `resume()`, `play()` (again from the start),
  `fade(volume, seconds)` (e.g. `v.fade(0, 1.5)` for a fade-out), `wait(timeout=None)`, `close()`.
- `v.place(x, y, z, gain=1.0, ears=True)` puts it somewhere round the listener's head, in metres: right, up and behind
  (`z=-2` is two metres ahead), heard with two ears in headphones. Call it as often as it or the listener moves; fading
  with distance is `gain`, up to you. `snd.play(place=(2, 0, -1))` starts it there. In 3D games `procgen.play(name,
  at=pos, camera=cam)` does all of it (andopy-procgen).
- You don't have to keep a Voice: one you drop keeps playing until it ends.
- `audio.stop_all()`, `audio.set_volume(0.8)` (master volume), `audio.sample_rate()`.

## Beeps and generated sounds
- `audio.tone(freq=880, duration=0.15, volume=0.5, wave="sine", pan=0.0)` — waves: sine, square,
  saw, triangle, noise. Good for retro effects: `audio.tone(120, 0.3, wave="noise")` is an explosion-ish hiss.
- `audio.samples(freq, duration, wave, rate, volume)` returns `array('f')` samples to build on.
- `audio.Sound.from_samples(data, rate=44100, channels=1)` makes a reusable Sound from samples:
  a numpy array (float -1..1, or int16), `array('f')`/`array('h')`, a list of floats, or float32 bytes.
  Stereo is interleaved, or a numpy array shaped (frames, 2).
  Pre-generate effects at startup this way, then `.play()` them — cheaper than generating each time.
- `tkinter`'s `bell()` beeps (and buzzes).

## Streaming audio you generate as you go (synths, music trackers, engine hum)
```python
st = audio.Stream(rate=22050, channels=1, buffer=0.25)   # up to 0.25 s queued
t = 0
def feed():
    global t
    while st.queued < 0.08:                        # keep ~80 ms queued
        n = 512
        x = np.arange(t, t + n) / 22050
        st.write((0.3 * np.sin(2 * np.pi * 220 * x)).astype(np.float32))
        t += n
    root.after(20, feed)                           # in tkinter; or once per frame of your loop
```
- `write(data, block=True)` waits for room when the queue is full; `block=False` queues what fits and
  returns the frame count. `queued` / `free` are in seconds. `clear()` drops the queue, `close()` ends it.
- When the queue runs dry the stream plays silence (no error); write more and it continues.
- Keep the phase continuous between chunks (as above), or you'll hear clicks.
- Python never runs on the audio thread (this keeps the game loop and audio independent — the GIL
  is still present in Andopy's Python), so you push samples; there are no audio callbacks.

## Lifetime
- All sound stops when the program ends (or the user stops it). `audio.shutdown()` stops it early.
- Errors: `audio.AudioError` (e.g. an unreadable file), `FileNotFoundError` for a missing one.
