#!/usr/bin/env bash
# Download the BOLD Moments Dataset (OpenNeuro ds005165, CC0) pieces step 1 needs:
# stimulus annotations + one subject's versionB fsLR32k prepared betas (~3 GB/subject).
# Usage: ./download_bmd.sh <dest_dir> [subject_number ...]   e.g. ./download_bmd.sh data/bold_moments 1 2
# By downloading you accept OpenNeuro's data-use terms (no re-identification attempts).
set -euo pipefail
DEST=${1:?usage: download_bmd.sh <dest_dir> [subject ...]}; shift
SUBJECTS=("${@:-1}")
BASE=https://s3.amazonaws.com/openneuro.org/ds005165
fetch() { mkdir -p "$DEST/$(dirname "$1")"; curl -sSfL -C - -o "$DEST/$1" "$BASE/$1"; echo "ok $1"; }
fetch derivatives/stimuli_metadata/annotations.json
for s in "${SUBJECTS[@]}"; do
  sub=$(printf "sub-%02d" "$s")
  dir=derivatives/versionB/fsLR32k/GLM/$sub/prepared_betas
  for f in noiseceiling_task-test_n-10 noiseceiling_task-train_n-3 \
           organized_betas_task-test_normalized organized_betas_task-train_normalized; do
    fetch "$dir/${sub}_${f}.pkl"
  done
done
