"""Tests andopy_noise (procibattle's 3D noise in native code) against the real C library, built here with the system's
C compiler: the same numbers as procibattle's own, for any shape of points, on planets too, and quicker.

Run: python tests/noise/test_noise.py  (exits nonzero on failure; needs numpy)
"""
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CPP = os.path.join(ROOT, "app", "src", "main", "cpp")
LIB = os.path.join(tempfile.mkdtemp(prefix="andopy-noise-"), "libandopy_voxel.so")
subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-O2", "-w", "-fvisibility=hidden",
                os.path.join(CPP, "andopy_noise.c"), "-o", LIB, "-lm"], check=True)
os.environ["ANDOPY_VOXEL_LIB"] = LIB
sys.path.insert(0, os.path.join(ROOT, "app", "src", "main", "python"))

import andopy_noise  # noqa: E402
import numpy as np  # noqa: E402
from procibattle import space, worldground  # noqa: E402

nz = space.Noise3(7)
rng = np.random.default_rng(1)
points = [rng.normal(size=(9, 40, 3)) * 300, rng.normal(size=(500, 3)) * 1e6, np.arange(-6.0, 6.0).reshape(4, 3),
          np.array([0.3, -4.7, 1e5 + 0.25]), np.zeros((0, 3)), (rng.normal(size=(8, 6)) * 9)[::2, ::2]]
own = [nz.noise(p) for p in points]
big = rng.normal(size=(60000, 3)) * 50
t = time.perf_counter()
nz.noise(big)
slow = time.perf_counter() - t
planet = space.planet("terran", seed=3)
ground = worldground.Ground(planet)
key = (2, 9, 100, 200)
before = ground.arrays(key)

assert andopy_noise.use(), "the library loads"
for p, a in zip(points, own):
    b = nz.noise(p)
    assert np.shape(a) == np.shape(b), (np.shape(a), np.shape(b))
    assert np.allclose(a, b, rtol=0, atol=1e-12), np.abs(np.asarray(a) - b).max()
after = ground.arrays(key)
for name in ("pos", "nor", "col", "mix", "idx"):
    assert np.allclose(before[name], after[name], atol=1e-5), name
t = time.perf_counter()
nz.noise(big)
quick = time.perf_counter() - t
assert quick < slow, (quick, slow)
assert not andopy_noise.use(False) and space.Noise3.native is None
print(f"all noise tests passed (60 000 points: {slow * 1000:.1f} ms, natively {quick * 1000:.1f})")
