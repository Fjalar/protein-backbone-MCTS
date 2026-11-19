#!/bin/sh
# Regenerate vendor/env/ from the container image.
#
#   sh vendor/vendor_env.sh
#
# Reproduces the committed tree byte-for-byte, apart from the two documented
# local deviations:
#   * getpy_motif/future_motif_hash.py  -- vendor/vendor.patch (image hardcodes
#                                          /opt/conda/envs/env paths)
#   * site-packages/pymesh/             -- hand-written shim, not in the image
# Verifies itself with `git status` at the end.
set -eu
cd "$(dirname "$0")/.."

SIF=${SIF:-vendor/protein-backbone-MCTS.sif}
SQFS=${SQFS:-scratch/img.sqfs}
SQUASH=${SQUASH:-vendor/sifsquash.py}

if [ ! -f "$SQFS" ]; then
    echo "==> extracting squashfs partition from $SIF"
    tail -c +36865 "$SIF" > "$SQFS"
fi

echo "==> re-extracting image-provided files"
rm -rf vendor/env/npose vendor/env/rl_tree_source vendor/env/silent_tools \
       vendor/env/getpy_motif vendor/env/site-packages/homog

python3 "$SQUASH" "$SQFS" extract --strip-prefix /opt/conda/envs/env vendor/env \
    /opt/conda/envs/env/npose \
    /opt/conda/envs/env/rl_tree_source \
    /opt/conda/envs/env/silent_tools \
    /opt/conda/envs/env/getpy_motif/future_motif_hash.py \
    /opt/conda/envs/env/getpy_motif/dict_to_keys_values.py \
    /opt/conda/envs/env/getpy_motif/motif_stuff.py \
    /opt/conda/envs/env/getpy_motif/pdb_res_pair_data.nc \
    /opt/conda/envs/env/getpy_motif/derp_learning \
    /opt/conda/envs/env/getpy_motif/motif_dict_1.0_15_-1.0_H-H_keys.dump \
    /opt/conda/envs/env/getpy_motif/motif_dict_1.0_15_-1.0_H-H_values.dump \
    /opt/conda/envs/env/getpy_motif/motif_array_1.0_15_-1.0_H-H.dump

# the image's homog is a locally patched copy (2 guvectorize calls commented
# out) that PyPI's 0.1.14 lacks
python3 "$SQUASH" "$SQFS" extract \
    --strip-prefix /opt/conda/envs/env/lib/python3.6/site-packages \
    vendor/env/site-packages /opt/conda/envs/env/lib/python3.6/site-packages/homog

echo "==> applying vendor/vendor.patch"
patch -p0 -d vendor/env < vendor/vendor.patch

echo "==> verification"
if [ -n "$(git diff --name-only -- vendor/env)$(git ls-files --others --exclude-standard vendor/env)" ]; then
    echo "!! vendor/env differs from the committed tree:"
    git diff --stat -- vendor/env
    git status --short -- vendor/env | grep -v '^A ' || true
    exit 1
fi
echo "==> vendor/env is byte-identical to the committed tree"
