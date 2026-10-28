"""Shared decision logic used by the simulator, the server and the clients.

Coordinates inside the brain are game units with y up and the ground plane on
x/z. Pygame world units are treated as meters (units_per_meter = 1.0).
"""
import os

# Small 29x29 linear algebra: multi-threaded BLAS only adds overhead, and with
# many simulator worker processes it oversubscribes the CPU badly.
for _var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_var, "1")
