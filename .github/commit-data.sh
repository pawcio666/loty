#!/usr/bin/env bash
# Zapisuje zmienione dane do repozytorium (z ponowieniem przy równoległych zapisach).
set -u
git config user.name "loty-bot"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add data docs/data
if git diff --cached --quiet; then
  echo "Brak zmian w danych."
  exit 0
fi
git commit -q -m "$1: $(date +'%Y-%m-%d %H:%M')"
for i in 1 2 3 4 5; do
  # przy konflikcie wygrywają świeże dane z tego przebiegu
  if git pull -q --rebase -X theirs && git push -q; then
    echo "Zapisano dane."
    exit 0
  fi
  sleep $((i * 4))
done
echo "Nie udało się zapisać danych." >&2
exit 1
