"""Headless Adaptive Arena simulator.

Runs the game's arena generation, player physics and weapons without a window
or OpenGL, so thousands of matches can be simulated for experiments.
"""
import os

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
for _var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_var, "1")
