"""Short synthesised PCM cues and phase-aligned engine loops. No audio files."""

from array import array
from math import sin, tau
from random import Random
import logging
import pygame

RATE = 22050


def tone(hz: float, seconds: float, noise: float = 0, loop: bool = False) -> pygame.mixer.Sound:
    samples = array("h")
    n = round(RATE * seconds)
    rng = Random(47)
    low = 0
    for i in range(n):
        t = i / n
        env = 1 if loop else min(1, t * 30) * (1 - t) ** 2
        low = 0.68 * low + 0.32 * rng.uniform(-1, 1)
        phase = tau * round(hz * seconds) * t
        wave = sin(phase) + 0.35 * sin(phase * 2) + 0.18 * sin(phase * 4)
        value = (1 - noise) * wave + noise * low * 2
        samples.append(round(11000 * value * env))
    return pygame.mixer.Sound(buffer=samples)


class Audio:
    def __init__(self, settings: dict, enabled: bool = True):
        self.settings = settings
        self.enabled = False
        if not enabled:
            return
        try:
            pygame.mixer.init(RATE, -16, 1, 512, allowedchanges=0)
        except pygame.error as error:
            logging.warning("Running without audio: %s", error)
            return
        self.enabled = True
        self.sounds = {
            "click": ("interface", tone(810, 0.07)),
            "crash": ("impacts", tone(62, 0.42, 0.75)),
            "checkpoint": ("race", tone(1180, 0.3)),
            "tick": ("race", tone(540, 0.15)),
            "go": ("race", tone(1080, 0.45)),
            "finish": ("race", tone(784, 1.4)),
        }
        self.loops = [tone(hz, 0.5, 0.08, True) for hz in range(52, 261, 16)]
        self.loops.extend([tone(250, 0.5, 1, True), tone(730, 0.5, 0.65, True)])
        pygame.mixer.set_num_channels(len(self.loops) + 8)
        pygame.mixer.set_reserved(len(self.loops))
        self.channels = []
        for i, sound in enumerate(self.loops):
            ch = pygame.mixer.Channel(i)
            ch.set_volume(0)
            ch.play(sound, -1)
            self.channels.append(ch)

    def play(self, name):
        if self.enabled:
            category, sound = self.sounds[name]
            sound.set_volume(self.settings[category] / 100)
            sound.play()

    def update(self, race, active):
        if not self.enabled:
            return
        car = race.car
        speed = abs(car.speed)
        throttle = race.controls.throttle
        rpm = min(13, speed * 0.155 + 1.6 * throttle + speed % 16 * 0.08)
        gain = self.settings["engine"] / 100 * (0.4 + 0.6 * throttle) if active else 0
        for i, ch in enumerate(self.channels[:-2]):
            ch.set_volume(gain * max(0, 1 - abs(i - rpm)))
        tire = self.settings["tires"] / 100 if active and car.grounded else 0
        self.channels[-2].set_volume(tire * min(0.45, speed / 140))
        self.channels[-1].set_volume(
            tire * min(1, abs(car.slip) / 10 + race.controls.drift * speed / 40)
        )

    def stop(self):
        if self.enabled:
            pygame.mixer.quit()
