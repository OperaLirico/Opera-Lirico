#!/usr/bin/env bash
# Run only in the clean Actions checkout. Never replace a concurrent review.
set -euo pipefail
queue=data/masterclass_candidates.json
sources=(data/masterclass_sources.json data/masterclasses.json "$queue")
code=(discover_masterclasses.py robots_policy.py disciplines.py notice_dates.py requirements.txt
      extract_official_opportunity_pages.py discover_italian_vocal_web.py social_sources.py
      scripts/save-masterclass-queue.sh .github/workflows/discover-masterclasses.yml)

git diff --quiet && git diff --cached --quiet || { echo "Expected clean tracked files" >&2; exit 1; }
runner=$(git rev-parse HEAD)
snapshot=
for attempt in 1 2 3 4 5; do
  git fetch --no-tags --depth=1 origin main
  latest=$(git rev-parse FETCH_HEAD)
  # Never switch to a different script or dependency set in a running job.
  git diff --quiet "$runner" "$latest" -- "${code[@]}" || {
    echo "::error::Discovery code changed. Use the run for the new revision."
    exit 1
  }
  if [[ -z "$snapshot" ]] || ! git diff --quiet "$snapshot" "$latest" -- "${sources[@]}"; then
    git switch --detach "$latest"
    python discover_masterclasses.py
    git add -- "$queue"
    if git diff --cached --quiet -- "$queue"; then exit 0; fi
    git commit -m 'Refresh masterclass discovery queue' -- "$queue"
    snapshot=$latest
  elif [[ "$snapshot" != "$latest" ]]; then
    # Only unrelated files changed. Replay just our queue commit, without
    # repeating minutes of requests or overwriting updates from another job.
    git rebase --onto "$latest" "$snapshot" HEAD
    snapshot=$latest
  fi
  if git push origin HEAD:refs/heads/main; then exit 0; fi
  echo "Concurrent update or failed push ($attempt/5), checking the inputs again."
  sleep "$attempt"
done
echo "::error::Could not save the masterclass queue."
exit 1
