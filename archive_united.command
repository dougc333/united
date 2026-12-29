#!/bin/bash
# Puts everything of the united project that is not in the public repos into a PRIVATE GitHub repo, as a release.
# Double-click to start. If it stops, start it again: finished parts are not sent twice. Nothing on the Mac is deleted.
set -u -o pipefail
REPO="${REPO:-dougc333/united-archive}"; TAG=v1; NAME=united.tar.gz.part-
# Left out: PDFs that are in united-pdfs already, things that install or build again, and files with access settings
OUT="./pdfs/www.uhc.com ./.venv ./.venv-united ./search_evals/colab/package ./search_evals/colab/search.zip ./deploy/config.env ./deploy/.work .DS_Store node_modules __pycache__"
HOME_DIR="$(cd "$(dirname "$0")" && pwd)"; PARTS="${PARTS:-$HOME/united-parts}"; LOG="$HOME_DIR/start_page/logs/archive_united.log"
PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
cd "$HOME_DIR" || exit 1; mkdir -p "$(dirname "$LOG")"
say() { echo "$(date '+%H:%M') $*" | tee -a "$LOG"; }
stop() { say "STOPPED: $*"; exit 1; }
size() { wc -c < "$1" | tr -d ' '; }

command -v gh >/dev/null || stop "GitHub's tool is missing. Run: brew install gh   Then double-click this file again."
gh auth status >/dev/null 2>&1 || { echo "Sign in to GitHub first:"; gh auth login || stop "not signed in"; }
pgrep -f upload_pdfs.command >/dev/null && stop "The PDF upload is still running. Start this after it says DONE."
command -v caffeinate >/dev/null && caffeinate -i -w $$ &          # keeps the Mac awake while this runs

if [ ! -f "$PARTS/packed" ]; then
  [ -d "$PARTS" ] && [ -n "$(ls "$PARTS" 2>/dev/null | grep -v "^$NAME")" ] && stop "$PARTS holds other files. Move them first."
  free=$(df -k "$HOME" | awk 'NR==2 {print int($4/1048576)}'); [ "$free" -gt 40 ] || stop "only $free GB free, 40 GB needed"
  say "Packing and compressing, about 15 to 30 minutes. Nothing new is printed meanwhile"
  mkdir -p "$PARTS"; rm -f "$PARTS/$NAME"*
  skip=(); for x in $OUT; do skip+=(--exclude "$x"); done
  COPYFILE_DISABLE=1 tar czf - "${skip[@]}" . | split -b 1900m - "$PARTS/$NAME" || stop "packing failed. If a file changed meanwhile, start this again."
  say "Testing the package"; cat "$PARTS/$NAME"* | gzip -t || stop "the package is damaged"
  date > "$PARTS/packed"
fi
say "$(ls "$PARTS/$NAME"* | wc -l | tr -d ' ') parts are packed"

# The connection to GitHub can fail for a moment, so every step gets 10 tries
again() { local i; for i in 1 2 3 4 5 6 7 8 9 10; do "$@" && return 0; say "GitHub did not answer, try $i of 10. Waiting 15 seconds"; sleep 15; done; return 1; }
repo_ready() { gh repo view "$REPO" >/dev/null 2>&1 || gh repo create "$REPO" --private --add-readme --description "Private archive of the united project"; }
release_ready() { gh release view $TAG -R "$REPO" >/dev/null 2>&1 || gh release create $TAG -R "$REPO" --title "united archive" --notes "Download all parts into an empty folder, then run: cat united.tar.gz.part-* | tar xzf -   The PDFs from www.uhc.com are in dougc333/united-pdfs."; }
again repo_ready || stop "could not create $REPO"
[ "$(again gh repo view "$REPO" --json visibility --jq .visibility | tail -1)" = PRIVATE ] || stop "$REPO is not private, so nothing is sent"
again release_ready || stop "could not create the release"

there() { gh release view $TAG -R "$REPO" --json assets --jq '.assets[] | "\(.name) \(.size)"'; }
for try in 1 2 3 4 5 6 7 8; do
  have="$(there)" || { sleep 20; continue; }; missing=0
  for f in "$PARTS/$NAME"*; do
    n="$(basename "$f")"; echo "$have" | grep -qx "$n $(size "$f")" && continue
    missing=1; say "Sending $n"; gh release upload $TAG "$f" -R "$REPO" --clobber || say "$n did not arrive, trying again later"
  done
  [ $missing = 0 ] && break
done

have="$(again there)"; bad=0
for f in "$PARTS/$NAME"*; do echo "$have" | grep -qx "$(basename "$f") $(size "$f")" || { say "Missing: $(basename "$f")"; bad=1; }; done
[ $bad = 0 ] || stop "not all parts arrived. Double-click this file again to send the rest."
say "DONE. All parts are at https://github.com/$REPO/releases/tag/$TAG"
echo "Nothing was deleted. Ask Claude to check both repos before you delete anything."
