#!/usr/bin/env python3
"""Loaded before the .blend (batch job key "register"): supplies the driver function.

bpy.app.driver_namespace is emptied when a file loads, and a driver that fails once stays
disabled, so the function is (re)installed by a persistent load_post handler.
"""
import math

import bpy
from bpy.app.handlers import persistent

PERIOD = 24  # frames per pulse


def pulse(frame: float, low: float, high: float) -> float:
    """Raised cosine: `low` at frame 1, `high` half a period later, seamless when looped."""
    return low + (high - low) * 0.5 * (1.0 - math.cos(2.0 * math.pi * (frame - 1) / PERIOD))


@persistent
def install(_filepath=""):
    bpy.app.driver_namespace["pulse"] = pulse


if __name__ == "__main__":
    install()
    bpy.app.handlers.load_post.append(install)
