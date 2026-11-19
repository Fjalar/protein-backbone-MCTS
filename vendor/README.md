# vendor/
Python code/data pulled out of `protein-backbone-MCTS.sif`


## Provenance of the source image

Everything here derives from one specific container build:

| property | value |
|---|---|
| source | <https://files.ipd.uw.edu/pub/protein-backbone-MCTS/protein-backbone-MCTS.sif> |
| size | 4,987,535,360 bytes (4.65 GiB) |
| SHA-256 | `e751b27f36cda217453edd141d396b025cff1e52c41dd28f70b40ba116609564` |
| HTTP `ETag` / `Last-Modified` at time of retrieval | `"6408b13b-12947c000"` / `2023-03-08 16:00:59 GMT` |
| build | Apptainer 1.1.3, `bootstrap: docker`, `from: ubuntu`, 2022-12-14 |
| base OS | Ubuntu 22.04.1 LTS (jammy) |


`protein-backbone-MCTS.sif` is too large for a free GitHub repo. Download it from the URL above instead, verify the SHA-256, and place it here:

```sh
curl -O https://files.ipd.uw.edu/pub/protein-backbone-MCTS/protein-backbone-MCTS.sif
mv protein-backbone-MCTS.sif vendor/
sha256sum vendor/protein-backbone-MCTS.sif        # e751b27f…609564
```

Nothing in this repository needs the image at run time — `vendor/env/` is
ordinary tracked files. The image
is only required to re-derive `vendor/env` (see below), which is why its digest
is recorded here rather than the bytes themselves.

## What is in here

The image's runscript is only

```sh
#!/bin/sh
        /opt/conda/envs/env/bin/python "$@"
```

with

```sh
export PYTHONPATH=/opt/conda/envs/env/silent_tools:/opt/conda/envs/env/getpy_motif:\
/opt/conda/envs/env/just_numba:/opt/conda/envs/env/npose:/opt/conda/envs/env/rl_tree_source
```

so everything the scripts need beyond PyPI packages is a source tree plus some
data files. Both were extracted (no Apptainer required) with
`vendor/sifsquash.py`, a minimal zlib-only SquashFS reader, from the squashfs
partition that starts at byte 36864 of the `.sif`.

```
vendor/env/site-packages/homog/   image's patched homog (2 guvectorize calls commented out;
                                  PyPI 0.1.14 raises TypeError under numba 0.52)
vendor/env/npose/                 github.com/bcov77/npose — npose_util/ + voxel_array/
vendor/env/rl_tree_source/        npose_util.py, voxel_array.py, motif_stuff2.py,
                                  sasa_util_eff.py, RL_tree_v*.py (the MCTS implementation),
                                  zero_ih_long.pdb, all_loops_bCov.npz, binned_loops_no0.pkl,
                                  new_binned_loops.pkl, *_matrices.pkl, icosa_xforms.pkl
vendor/env/getpy_motif/           future_motif_hash.py, motif_stuff.py, dict_to_keys_values.py,
                                  pdb_res_pair_data.nc and the 3 motif dumps that
                                  future_motif_hash.py loads at import (~110 MB)
vendor/env/silent_tools/          github.com/bcov77/silent_tools
vendor/env/site-packages/pymesh/  shim for PyMesh (see below)
```

`vendor/env/npose/` shadows `rl_tree_source/{npose_util,voxel_array}.py` because
npose comes earlier on PYTHONPATH — same as in the container.

## Deliberately not extracted

* `/opt/conda/envs/env/getpy_motif/*.dump` other than the three above — the image
  ships 11.9 GB of alternative loop-length/slope variants; only the
  `motif_dict_1.0_15_-1.0_H-H_{keys,values}.dump` and
  `motif_array_1.0_15_-1.0_H-H.dump` set is loaded by `future_motif_hash.py`.
  Add another variant with:

  ```fish
  python vendor/sifsquash.py scratch/img.sqfs extract --strip-prefix /opt/conda/envs/env \
      vendor/env /opt/conda/envs/env/getpy_motif/motif_array_1.0_7.5_-1.dump
  ```

* The 178 conda packages / 4.2 GB `env/lib` — not vendored; install the pinned
  PyPI dependencies instead.
* `__pycache__` (py3.6 bytecode), `.git` dirs, AppleDouble `._*` files.

## Local modification

`vendor/env/getpy_motif/future_motif_hash.py` had
`/opt/conda/envs/env/getpy_motif/...` hardcoded in three `np.load` calls; they
now resolve relative to the module's own directory (`vendor/vendor.patch`).

That patch and the `pymesh` shim are the **only** deviations from the image:
all 111 image-derived files and their 6 symlinks are byte-identical to a fresh
extraction (verified by sha256).

## Rebuilding `vendor/env` from the image

```fish
# requires the image downloaded and verified as described above
# scratch/img.sqfs is regenerated automatically if missing (4.6 GB)
sh vendor/vendor_env.sh
```

The script re-extracts the image-provided directories, applies
`vendor/vendor.patch`, and exits non-zero unless the result is byte-identical to
the committed tree. `site-packages/pymesh/` is left untouched because it is not
from the image. Tools: `vendor/sifsquash.py` (reader, override with
`SQUASH=…` if it moves) and `vendor/vendor.patch`.

## PyMesh shim

`C_sym.py` and `fill_shapes.py` `import pymesh`. The image's PyMesh 2.0.2.1 is
~247 MB of CGAL/Cork/TetGen C++ built for CPython 3.6, is not on PyPI, and
cannot be loaded by Python 3.8. The two scripts only use four calls, so
`vendor/env/site-packages/pymesh/` implements them on top of trimesh 3.9.12:

| call | implementation |
|---|---|
| `load_mesh(path)` | trimesh (obj/stl/ply/off), also accepts an existing Mesh |
| `form_mesh(vertices, faces)` | plain container |
| `save_mesh_raw(path, v, f)` | trimesh export |
| `compute_winding_number(mesh, q, engine=...)` | exact per-triangle solid angles instead of PyMesh's fast-multipole approximation |

Both return 1 inside and 0 outside a closed mesh; the scripts only test
`> 0.99`, so the results are equivalent (the exact version is, if anything,
closer to the true winding number). Cost: the `voxelize_mesh` pass in
`C_sym.py`/`fill_shapes.py` is O(queries x faces) but it caches its result to
`wnum_hash.pkl`, which is why those two scripts take ~1 min to reach sampling
the first time and are instant afterwards.

## Probe: the vendored tree imports and runs

Each script was started with the five module directories above on `PYTHONPATH`
and interrupted (SIGINT) after 120 s. Exit status 124 means it was still
sampling when the interrupt landed — it did not fail at import time.

| script | reached |
|---|---|
| `I_cages.py` | `I_cages.py:222 fast_pore_score` |
| `O_cages.py` | `check_clash` -> `scipy.spatial.distance.cdist` |
| `T_cages.py` | `check_clash` -> `scipy.spatial.distance.cdist` |
| `C_sym.py 8` | `C_sym.py:696 test_build` |
| `fill_shapes.py example_shapes/test_sphere.obj` | `nu.get_stubs_from_npose` (wrote 14 `outputs/build_test_sphere_*.pdb`) |
| `pore_closure.py example_pore_starts/sampled_HALC6_208.pdb_0_0_10.pdb` | `check_clash` -> `scipy.spatial.distance.cdist` |
| `quasisym_cages.py xforms/T2_7ncr.xforms` | `nu.xform_npose` |

## Using it

`vendor/env/` is ordinary tracked files, so no image download is needed: put
`site-packages`, `silent_tools`, `getpy_motif`, `npose` and `rl_tree_source` on
`PYTHONPATH` in that order and the modules resolve exactly as they did in the
container.

The sampler scripts in this repository still resolve their data through the
image's absolute `/opt/conda/envs/env/...` paths (and `future_motif_hash.py`
has already been patched to resolve its dumps relative to itself). Pointing the
scripts at `vendor/env/...` is left to a follow-up commit, as is the Python
environment itself (only the code and data are vendored here).

`vendor/check_env.py` does the same `sys.path` setup itself and then imports
the modules, builds a `getpy.Dict`, constructs an `xbin.XformBinner`, compiles
a numba kernel and loads the motif dumps and `rl_tree_source` data — the quick
way to confirm a tree is usable. It needs the third-party dependencies
installed (those pins come in a follow-up commit).
