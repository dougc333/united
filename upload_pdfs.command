#!/bin/bash
# Puts the UnitedHealthcare PDFs into a public GitHub repo, as a release in parts of 1.9 GB.
# Double-click to start. If it stops, double-click again: finished parts are not sent twice.
# All sites instead of only UnitedHealthcare: change FOLDER to pdfs
set -u -o pipefail
FOLDER="${FOLDER:-pdfs/www.uhc.com}"; REPO="${REPO:-dougc333/united-pdfs}"; TAG=v1
HOME_DIR="$(cd "$(dirname "$0")" && pwd)"; PARTS="${PARTS:-$HOME/pdf-parts}"; LOG="$HOME_DIR/start_page/logs/upload_pdfs.log"
PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
cd "$HOME_DIR" || exit 1; mkdir -p "$(dirname "$LOG")"
say() { echo "$(date '+%H:%M') $*" | tee -a "$LOG"; }
stop() { say "STOPPED: $*"; exit 1; }
size() { wc -c < "$1" | tr -d ' '; }

command -v gh >/dev/null || stop "GitHub's tool is missing. Run: brew install gh   Then double-click this file again."
gh auth status >/dev/null 2>&1 || { echo "Sign in to GitHub first:"; gh auth login || stop "not signed in"; }
[ -d "$FOLDER" ] || stop "no folder $FOLDER"
command -v caffeinate >/dev/null && caffeinate -i -w $$ &          # keeps the Mac awake while this runs

if [ "$(cat "$PARTS/packed" 2>/dev/null)" != "$FOLDER" ]; then
  [ -d "$PARTS" ] && [ -n "$(ls "$PARTS" 2>/dev/null | grep -v '^pdfs\.tar\.part-\|^packed$')" ] && stop "$PARTS holds other files. Move them first."
  free=$(df -k "$HOME" | awk 'NR==2 {print int($4/1048576)}'); [ "$free" -gt 30 ] || stop "only $free GB free, 30 GB needed"
  say "Packing $FOLDER, about 5 minutes"
  mkdir -p "$PARTS"; rm -f "$PARTS"/pdfs.tar.part-*
  COPYFILE_DISABLE=1 tar cf - --exclude .DS_Store "$FOLDER" | split -b 1900m - "$PARTS/pdfs.tar.part-" || stop "packing failed"
  echo "$FOLDER" > "$PARTS/packed"
fi
say "$(ls "$PARTS"/pdfs.tar.part-* | wc -l | tr -d ' ') parts are packed"

# The connection to GitHub can fail for a moment, so every step gets 10 tries
again() { local i; for i in 1 2 3 4 5 6 7 8 9 10; do "$@" && return 0; say "GitHub did not answer, try $i of 10. Waiting 15 seconds"; sleep 15; done; return 1; }
repo_ready() { gh repo view "$REPO" >/dev/null 2>&1 || gh repo create "$REPO" --public --add-readme --description "Public UnitedHealthcare PDFs collected for the united project"; }
release_ready() { gh release view $TAG -R "$REPO" >/dev/null 2>&1 || gh release create $TAG -R "$REPO" --title "UHC PDFs" --notes "PDFs from www.uhc.com, packed in parts. The documents belong to their publishers. Download all parts into one folder, then run: cat pdfs.tar.part-* | tar xf -"; }
again repo_ready || stop "could not create $REPO"
again release_ready || stop "could not create the release"

there() { gh release view $TAG -R "$REPO" --json assets --jq '.assets[] | "\(.name) \(.size)"'; }
for try in 1 2 3 4 5 6 7 8; do
  have="$(there)" || { sleep 20; continue; }; missing=0
  for f in "$PARTS"/pdfs.tar.part-*; do
    n="$(basename "$f")"; echo "$have" | grep -qx "$n $(size "$f")" && continue
    missing=1; say "Sending $n"; gh release upload $TAG "$f" -R "$REPO" --clobber || say "$n did not arrive, trying again later"
  done
  [ $missing = 0 ] && break
done

have="$(again there)"; bad=0
for f in "$PARTS"/pdfs.tar.part-*; do echo "$have" | grep -qx "$(basename "$f") $(size "$f")" || { say "Missing: $(basename "$f")"; bad=1; }; done
[ $bad = 0 ] || stop "not all parts arrived. Double-click this file again to send the rest."
say "DONE. All parts are at https://github.com/$REPO/releases/tag/$TAG"
echo "You can now delete $PARTS. Keep the pdfs folder."
