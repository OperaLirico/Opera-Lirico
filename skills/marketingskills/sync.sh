#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd -- "$(dirname -- "$0")" && pwd)"
exec python3 -I "$HERE/../../scripts/skill_docs.py" marketingskills
