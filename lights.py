"""Beat-synchronised lighting for the DualSense RGB bar and five white LEDs."""
import colorsys
import math
import numpy as np

MODES = ("Ripple", "Spectrum", "Chase", "Off")
DARK = ((0, 0, 0), 0)


class LightShow:
    def __init__(self):
        self.average = np.zeros(5)
        self.peaks = np.zeros(5)
        self.lit = np.zeros(5)
        self.hue = .51
        self.beats = 0
        self.age = 1.
        self.strength = 0.
        self.frame = (0., 0., 1., 0, 0)

    def analyse(self, bands, kick, snap, seconds):
        # Normalise each band separately so the bass doesn't bury quieter treble.
        self.peaks = np.maximum(bands, self.peaks * math.exp(-seconds / 1.7))
        relative = bands / np.maximum(.045, self.peaks)
        onset = float(np.max(relative - self.average))
        self.average += (relative - self.average) * (1 - math.exp(-seconds / .36))
        self.lit = np.maximum(0, self.lit - seconds)
        self.lit[relative > np.maximum(.32, self.average * 1.22)] = .092
        mask = sum(1 << i for i, hold in enumerate(self.lit) if hold > 0)

        self.age += seconds
        attack = max(kick, .78 * snap)
        if self.age > .65:
            attack = max(attack, .74 * onset)
        if self.age >= .24 and attack > .36:
            self.age = 0.
            self.beats += 1
            self.strength = attack
        # Promote clear attacks while keeping the hue continuous between them.
        accent = self.strength * math.exp(-self.age / .105)
        energy = min(1., float(np.linalg.norm(bands)))
        self.hue = (self.hue + seconds * (.024 + .065 * relative[4] + accent * 1.4)) % 1
        brightness = min(1., .46 * energy ** .6 + .97 * accent + .17 * relative[3])
        self.frame = (self.hue, brightness, self.age, self.beats, mask)

    @staticmethod
    def display(frame, mode):
        if frame is None or mode == "Off":
            return DARK
        hue, brightness, age, beats, mask = frame
        if mode == "Ripple":
            wave = (0b00100, 0b01110, 0b11011, 0b10001, 0)
            mask = wave[min(4, int(age / .066))]
        elif mode == "Chase":
            step = min(4, int(age / .063))
            index = step if beats % 2 else 4 - step
            mask = 1 << index if age < .35 else 0
        rgb = colorsys.hsv_to_rgb(hue, .95, brightness)
        return tuple(round(c * 255) for c in rgb), mask
