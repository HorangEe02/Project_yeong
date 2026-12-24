#!/bin/sh
# The four-fold runs inside the d1train container: cv for s1..s6 x folds 0..3 in that order, each in its own python
# process, so every fold starts from the untouched weights at /hf. A fold whose answer file exists is skipped (its log
# kept); the first failing fold stops the run, so no later fold runs on top of a failure.
#   sh /scripts/run-cv.sh
set -eu
mkdir -p /work/logs
for s in s1 s2 s3 s4 s5 s6; do
  for k in 0 1 2 3; do
    if [ -f "/work/answers/$s/fold-$k.json" ]; then
      echo "$(date +%H:%M:%S) cv $s fold $k: answers exist, skipped"
      continue
    fi
    log="/work/logs/cv-$s-$k.log"
    if ! python /scripts/train.py cv --setting="$s" --fold="$k" >>"$log" 2>&1; then
      echo "$(date +%H:%M:%S) cv $s fold $k failed, see $log" >&2
      exit 1
    fi
    echo "$(date +%H:%M:%S) cv $s fold $k done"
  done
done
