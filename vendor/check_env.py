"""Sanity-check a Python environment against the vendored image code/data.

    python vendor/check_env.py

Needs the container's third-party dependencies installed (numpy, pandas,
scipy, scikit-learn, matplotlib, seaborn, h5py, numba, getpy, xbin,
Localization/Shapely, trimesh); the pins are added in a follow-up commit.

Mirrors the container's PYTHONPATH order
(silent_tools, getpy_motif, just_numba, npose, rl_tree_source) and then does
what the cage scripts do at import time: load npose_util, motif_stuff2 (which
loads the ~110 MB motif dumps), getpy, xbin and the rl_tree_source data files.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ENV = os.path.join(HERE, 'env')
for sub in reversed(('site-packages', 'silent_tools', 'getpy_motif', 'just_numba', 'npose',
                     'rl_tree_source')):
    sys.path.insert(0, os.path.join(ENV, sub))

os.environ.setdefault('NUMBA_CACHE_DIR', os.path.join(HERE, '..', 'scratch', 'numba_cache'))
# uv's CPython links tkinter statically, which trips matplotlib's TkAgg probe.
os.environ.setdefault('MPLBACKEND', 'Agg')


def check(label, fn):
    try:
        out = fn()
    except Exception as exc:  # noqa: BLE001
        print('FAIL  %-28s %s: %s' % (label, type(exc).__name__, exc))
        return False
    print('ok    %-28s %s' % (label, out))
    return True


ok = True
import numpy as np                                     # noqa: E402
import pandas as pd                                    # noqa: E402
import scipy                                           # noqa: E402
from scipy.stats import norm                           # noqa: E402
import matplotlib                                      # noqa: E402
import matplotlib.pyplot as plt                        # noqa: F401,E402
import seaborn as sns                                  # noqa: F401,E402
import h5py                                            # noqa: F401,E402
from sklearn.cluster import KMeans                     # noqa: F401,E402
import localization as lx                              # noqa: F401,E402
import numba                                           # noqa: E402
from numba import njit                                 # noqa: E402

ok &= check('numpy / pandas / scipy', lambda: '%s / %s / %s' % (np.__version__, pd.__version__, scipy.__version__))
ok &= check('matplotlib / sklearn', lambda: '%s / %s' % (matplotlib.__version__,
                                                        __import__('sklearn').__version__))
ok &= check('numba njit (llvmlite)', lambda: '%s -> %s' % (numba.__version__,
                                                          njit(lambda a: a.sum())(np.arange(4))))
import getpy                                           # noqa: E402
import xbin                                            # noqa: E402
ok &= check('getpy.Dict', lambda: getpy.Dict(np.dtype('uint64'), np.dtype('uint64'), 0))
ok &= check('xbin.XformBinner', lambda: xbin.XformBinner(1.0, 15, 512).__class__.__name__)

import pymesh                                          # noqa: E402
_cube_v = np.array([[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1],
                    [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]], float)
_cube_f = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4],
                    [2, 3, 7], [2, 7, 6], [1, 2, 6], [1, 6, 5], [0, 4, 7], [0, 7, 3]])
ok &= check('pymesh shim (winding no.)', lambda: 'inside=%s outside=%s' % tuple(
    round(float(x), 3) for x in pymesh.compute_winding_number(
        pymesh.form_mesh(_cube_v, _cube_f), [[0, 0, 0], [3, 3, 3]],
        engine='fast_winding_number')))

import voxel_array                                     # noqa: E402
import npose_util as nu                                # noqa: E402
import motif_stuff2                                    # noqa: E402
ok &= check('voxel_array module', lambda: voxel_array.__file__)
ok &= check('npose_util module', lambda: nu.__file__)
ok &= check('motif_stuff2 module', lambda: motif_stuff2.__file__)
ok &= check('motif dumps (fmh)', lambda: 'motif_dict=%d masks=%s' % (
    len(motif_stuff2.fmh.motif_dict), motif_stuff2.fmh.motif_masks.shape))

ok &= check('zero_ih_long.pdb', lambda: nu.npose_from_file(
    os.path.join(ENV, 'rl_tree_source', 'zero_ih_long.pdb')).shape)
ok &= check('all_loops_bCov.npz', lambda: np.load(
    os.path.join(ENV, 'rl_tree_source', 'all_loops_bCov.npz'),
    allow_pickle=True)['all_loops'].shape)

print('\n%s' % ('ALL CHECKS PASSED' if ok else 'SOME CHECKS FAILED'))
sys.exit(0 if ok else 1)
