# Pulse

Feel Spotify music through the left and right grips of a USB DualSense controller. Pulse uses Windows playback capture and processes audio locally.

## Start

1. Install 64-bit Python 3.12 on Windows 11 with Python on PATH.
2. Connect your DualSense over USB. Keep its four-channel audio device enabled and use your normal headphones or speakers for playback.
3. Double-click **Pulse.bat**. The launcher creates a local virtual environment and installs dependencies on first use.
4. Play a song in Spotify for Windows. For browser playback, select **Use system audio** to capture the default output.

## Mix

Start with Balanced, Deep bass or Silk. Adjust strength, bassline, kick, snare, hi-hats and build/drop. These layers are estimates from the stereo mix and can overlap.

- Slide across the touchpad to blend bass and detail.
- Hold L2 for rhythm or R2 for higher frequencies. Release to restore the mix.
- Press Space to pause haptics. Esc closes Pulse.
- Select **Save song mix** to recall settings by title, artist and album from Spotify's Windows media session. Pulse stores presets locally in the ignored file `pulse_mixes.json`.

## Checks

Run `.venv\Scripts\python.exe test_pulse.py` with a connected controller. The test plays short stereo tones and checks output and silence. Add `system` to test the default audio output with other playback paused.
