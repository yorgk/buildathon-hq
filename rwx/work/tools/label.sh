#!/bin/bash
# usage: label.sh <patchfile> <outjson>
set -u
P=$(realpath "$1"); OUT=$(realpath -m "$2")
W=$(mktemp -d /tmp/claude-0/work/run.XXXX)
cp -r /tmp/claude-0/work/base/. $W/ && rm -f $W/junit.xml
cd $W && git apply --unsafe-paths "$P" 2>$W/apply.err || patch -p1 -s < "$P" >>$W/apply.err 2>&1 || { echo '{"apply_failed":true}' > $OUT; rm -rf $W; exit 1; }
cp /tmp/claude-0/work/tools/brfail.py $W/brfail.py
timeout 900 docker run --rm --cpus 4 -v $W:/src -e PYTHONPATH=/src -e BRFAIL_OUT=/src/res.json br-lab \
  python -m pytest tests -q -p no:cacheprovider -p brfail -n 4 --timeout 300 >$W/log.txt 2>&1
cp $W/res.json $OUT 2>/dev/null || echo '{"run_failed":true}' > $OUT
tail -3 $W/log.txt >&2
rm -rf $W
