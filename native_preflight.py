"""Confirm this endpoint still exposes native PCM while physically muted."""
import io
import threading
import time
import wave
import winsound

import numpy as np

from ap2 import audio


def confirm_muted_capture(capture, route, stop):
    # Use a quiet synthetic pair, captured before any packets reach the receivers.
    frequencies = (997, 1847)
    clock = np.arange(audio.RATE // 3) / audio.RATE
    tone = sum(np.sin(2 * np.pi * frequency * clock) for frequency in frequencies)
    payload = np.rint(tone * 48).astype("<i2").tobytes()
    recording = io.BytesIO()
    with wave.open(recording, "wb") as wav:
        wav.setparams((1, 2, audio.RATE, 0, "NONE", "not compressed"))
        wav.writeframes(payload)
    errors = []

    def play_probe():
        try:
            winsound.PlaySound(recording.getvalue(), winsound.SND_MEMORY | winsound.SND_NODEFAULT)
        except RuntimeError as exc:
            errors.append(exc)

    route.check()
    player = threading.Thread(target=play_probe, daemon=True, name="loopback-verification")
    player.start()
    chunks = []
    until = time.monotonic() + 1.15
    next_check = 0
    while not stop.is_set() and time.monotonic() < until:
        now = time.monotonic()
        if now >= next_check:
            route.check()
            next_check = now + .1
        pcm = capture.read()
        if pcm is None:
            time.sleep(.003)
        else:
            chunks.append(pcm[::audio.CHANNELS])
    player.join(.5)
    if stop.is_set():
        return
    route.check()
    if errors or player.is_alive() or not chunks:
        raise RuntimeError("无法验证此播放设备在静音时仍可采集，本次投放已停止。")

    signal = np.concatenate(chunks)
    width = 2048
    test_frequencies = [*frequencies, 1157, 2067]
    phase = 2j * np.pi * np.outer(test_frequencies, np.arange(width) / audio.RATE)
    basis = np.exp(-phase) * np.hanning(width)
    for i in range(0, len(signal) - width + 1, width // 2):
        wanted_a, wanted_b, other_a, other_b = np.abs(basis @ signal[i:i + width]) / (width / 4)
        if min(wanted_a, wanted_b) > max(5, 2 * other_a, 2 * other_b):
            return
    raise RuntimeError("此播放设备的静音回环信号未通过验证，本次投放已停止。")
