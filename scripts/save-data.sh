#!/usr/bin/env bash
# Commit whatever changed in data/ and push it to main, even if another workflow saved first.
#
#   scripts/save-data.sh "data: price check"
#
# Price checks, bot commands, the feed and the website's issues can all run at the same time.
# A git merge would conflict on history.csv and latest.json, so instead this rebuilds on top
# of the newest main: this run's new history rows are appended, and its other changed data
# files replace main's.
set -euo pipefail
message="$1"

git config user.name "price-checker[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"

if git diff --quiet -- data/ && [ -z "$(git ls-files --others --exclude-standard -- data/)" ]; then
  echo "No data changes."
  exit 0
fi

keep="${RUNNER_TEMP:-$(mktemp -d)}/keep-data"
rm -rf "$keep" && mkdir -p "$keep"
if git cat-file -e HEAD:data/history.csv 2>/dev/null; then
  old_rows=$(git show HEAD:data/history.csv | wc -l)
  tail -n +"$((old_rows + 1))" data/history.csv > "$keep/new_rows.csv"
else
  cp data/history.csv "$keep/new_rows.csv" 2>/dev/null || : > "$keep/new_rows.csv"
fi
changed=$( (git diff --name-only -- data/; git ls-files --others --exclude-standard -- data/) | grep -v '^data/history.csv$' || true)
deleted=$(git diff --name-only --diff-filter=D -- data/ || true)
for f in $changed; do
  if [ -e "$f" ]; then mkdir -p "$keep/$(dirname "$f")"; cp "$f" "$keep/$f"; fi
done

for attempt in 1 2 3 4 5; do
  git fetch -q origin main
  git reset -q --hard origin/main
  for f in $changed; do
    if [ -e "$keep/$f" ]; then mkdir -p "$(dirname "$f")"; cp "$keep/$f" "$f"; fi
  done
  for f in $deleted; do rm -f "$f"; done
  if [ -s "$keep/new_rows.csv" ]; then
    if [ -e data/history.csv ]; then cat "$keep/new_rows.csv" >> data/history.csv
    else cp "$keep/new_rows.csv" data/history.csv; fi
  fi
  git add -A data/
  if git diff --cached --quiet; then echo "Nothing new to save."; exit 0; fi
  git commit -qm "$message"
  if git push -q origin HEAD:main; then echo "Saved."; exit 0; fi
  sleep $((attempt * 3))
done
echo "Couldn't push after 5 tries." >&2
exit 1
