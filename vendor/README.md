# vendor/

Python code and data taken out of the `protein-backbone-MCTS.sif` container,
plus two small local packages that replace things the image had but PyPI
cannot provide. Everything here is installed as an editable local package (see
the `[tool.uv.sources]` table in the root `pyproject.toml`), so the scripts in
the repository root import it normally — there is no `PYTHONPATH` and no
`--env-file` involved.

## Provenance of the source image

| property | value |
|---|---|
| source | <https://files.ipd.uw.edu/pub/protein-backbone-MCTS/protein-backbone-MCTS.sif> |
| size | 4,987,535,360 bytes (4.65 GiB) |
| SHA-256 | `e751b27f36cda217453edd141d396b025cff1e52c41dd28f70b40ba116609564` |
| HTTP `ETag` / `Last-Modified` at time of retrieval | `"6408b13b-12947c000"` / `2023-03-08 16:00:59 GMT` |
| build | Apptainer 1.1.3, `bootstrap: docker`, `from: ubuntu`, 2022-12-14 |
| base OS | Ubuntu 22.04.1 LTS (jammy) |

The image itself is not tracked by git (4.65 GiB); `vendor/protein-backbone-MCTS.sif`
is in `.gitignore`. Download it from the URL above if you need it:

```sh
sha256sum vendor/protein-backbone-MCTS.sif   # must print the digest above
```

## Layout

| path | dist name | provides |
|---|---|---|
| `npose/` | `npose` | `npose_util`, `voxel_array` (github.com/bcov77/npose, v1.0) |
| `silent_tools/` | `silent-tools` | `silent_tools` (github.com/bcov77/silent_tools) |
| `getpy_motif/` | `getpy-motif` | `future_motif_hash`, plus `data/` with the three motif dumps it loads at import (~110 MB) |
| `rl_tree/` | `rl-tree` | `motif_stuff2`, `sasa_util_eff`, the `RL_tree_v*.py` reference implementations, and `data/` with `zero_ih_long.pdb`, `all_loops_bCov.npz`, `binned_loops_no0.pkl` |
| `homog/` | `homog` | the image's patched `homog`, kept as a local dist so it overrides PyPI's |
| `pymesh/` | `pymesh` | hand-written stand-in for PyMesh (`load_mesh`, `form_mesh`, `save_mesh_raw`, `compute_winding_number`) |

`pyproject.toml` for each of these declares the metadata the image got from
`setup.py` files or from conda; the code inside is unchanged except where noted
below.

## Running

```sh
uv sync
uv run scripts/I_cages.py               # or O_cages/T_cages/C_sym/fill_shapes/pore_closure/quasisym_cages
uv run check_env.py                     # smoke test: imports everything, loads the data
```

The sampler scripts live in `scripts/`; helpers that were byte-identical copies
in all of them are in the `protein_backbone_mcts` package under `src/`
(`protein_backbone_mcts.io`, `.geometry`, `.symmetry`).

`matplotlibrc` (`backend: Agg`) is required: uv's CPython links `tkinter`
statically, which makes matplotlib's TkAgg probe raise
`module '_tkinter' has no attribute '__file__'`. The scripts are headless
anyway. Run from the repository root — the scripts resolve `vendor/rl_tree/data/…`
and write to `outputs/` and `scratch/` relative to the working directory
(`uv run --directory <repo>` helps if you are elsewhere).

Do not run Python scripts from *inside* `vendor/`: it would become `sys.path[0]`
and the directories `npose/`, `silent_tools/`, `pymesh/`, `homog/` would shadow
the installed packages as empty namespace packages.

## Deviations from the image

* `homog/`: the image's copy has two `guvec(...)` calls commented out in
  `quat.py`; unpatched, PyPI's 0.1.14 raises `TypeError: A jit decorator was
  called on an already jitted function` under numba 0.52. Upstream
  (`bcov77/homog`, PyPI) is still unpatched, hence the local dist.
* `pymesh/`: the image ships real PyMesh 2.0.2.1 — ~247 MB of CGAL/Cork/TetGen
  C++ built for CPython 3.6, not on PyPI. `C_sym.py` and `fill_shapes.py` use
  only four calls, implemented here on top of trimesh 3.9.12. The winding
  number is computed exactly from per-triangle solid angles instead of PyMesh's
  fast-multipole approximation; both give 1 inside and 0 outside a closed mesh,
  and the scripts only test `> 0.99`.
* `getpy_motif/future_motif_hash.py`: the image hardcodes
  `/opt/conda/envs/env/getpy_motif/...` for its dumps; it now resolves them
  relative to its own file, in `data/`.
* Not vendored, because nothing reachable uses them: `npose_util_pyrosetta`
  (needs PyRosetta, which the image does not contain either), the older
  duplicate `npose_util.py`/`voxel_array.py` copies from `rl_tree_source/`
  (already shadowed by `npose/` in the image's own `PYTHONPATH` order),
  `getpy_motif/derp_learning` + `motif_stuff.py` + `dict_to_keys_values.py` +
  `pdb_res_pair_data.nc`, `rl_tree/new_binned_loops.pkl`, the `T_/O_/icosa`
  matrix pickles (the repository's own `xforms/` supplies those), and the
  `silent_tools` bash CLIs (they shell out to Rosetta binaries that exist
  neither here nor in the image).
* The `silent_tools` module is installed but only used by
  `npose_util.nposes_from_silent()`, which none of the scripts call.

## Audit trail

The byte-identical mirror of the image's `/opt/conda/envs/env` tree — plus the
`squashfs` reader and scripts that reproduced it from the `.sif` and verified
the result by sha256 — is in git history (commit `235efbb` and the two that
followed). The layout here is a later reshaping of the same bytes.
