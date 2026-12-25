#!/bin/bash
# The Opus profile: everything in order, each step picks up where it stopped. Uses the Claude plan only and stops at 80% of a 5-hour allowance.
# Start: bash profile.sh [epoch second to start at]. If it stops early, claude/reset_at says when the allowance resets: run it again after that.
cd "$(dirname "$0")"; PY=/Users/dc/geha/.venv/bin/python; LOG=claude/profile.log
while [ "$(date +%s)" -lt "${1:-0}" ]; do sleep 30; done
rm -f claude/reset_at; echo "== $(date)" >> $LOG
go() { [ -f claude/reset_at ] || "$PY" "$@" >> $LOG 2>&1; }
go claude_fix.py test --at-once 8; go claude_fix.py test --again --at-once 8   # the test pages first: the benchmark of the marked errors
go claude_fix.py test --boxes --at-once 8   # boxes for the pages read before boxes were asked for
go bench.py test --ask
while [ ! -f claude/hard/pages.json ]; do sleep 30; done
for share in 0.25 0.5 0.75 1; do go claude_fix.py hard --share $share --at-once 8; go claude_fix.py hard --again --share $share --at-once 8; done
go exam.py
go judge.py test --version nous --pages claude/test/pages.json --at-once 8
"$PY" bench.py test >> $LOG 2>&1
[ -f claude/reset_at ] && echo "Stopped at the limit; resets $(date -r "$(cat claude/reset_at)")" >> $LOG
tail -40 $LOG
