#!/usr/bin/env bash
# Usage: molecule-scenarios.sh <event> [base-sha]; prints the {scenario, distro} pairs to run as a JSON list.
set -euo pipefail

event=${1:?usage: molecule-scenarios.sh <event> [base-sha]}
base=${2:-}
dir=extensions/molecule
namespace=$(awk '/^namespace:/ {print $2}' galaxy.yml)
name=$(awk '/^name:/ {print $2}' galaxy.yml)
# GitHub-hosted runner labels; matrix.distro is the runs-on label. macOS runners are scarce, so a
# pull request uses the newest one, and main and the weekly run use both.
runners=(macos-15 macos-26)
[[ $event != pull_request ]] || runners=(macos-26)

# Captured first: a failure inside a process substitution would not stop the script under set -e.
scenarios=$(cd "$dir" && printf '%s\n' */molecule.yml | sed 's|/molecule.yml$||' | sort)
mapfile -t all <<< "$scenarios"

pairs() {
  for s in "$@"; do
    for r in "${runners[@]}"; do jq -cn --arg s "$s" --arg d "$r" '{scenario: $s, distro: $d}'; done
  done | jq -cs .
}

if [[ $event == pull_request && -z $base ]]; then
  echo 'pull_request needs a base sha' >&2
  exit 1
fi

# The base of a push is unknown when the branch is new or was rewritten.
if [[ $event != pull_request && $event != push ]] || ! git cat-file -e "$base^{commit}" 2>/dev/null; then
  pairs "${all[@]}"
  exit 0
fi

diff=$(git diff --name-only "$base"...HEAD)
mapfile -t changed <<< "$diff"

# A release changes only the version, and no role depends on that.
galaxy=$(git diff -U0 "$base"...HEAD -- galaxy.yml | sed -nE '/^(\+\+\+|---|[+-]version:) /d; /^[+-]/p')

for f in "${changed[@]}"; do
  if [[ $f == galaxy.yml && -z $galaxy ]]; then
    continue
  fi
  if [[ $f =~ ^($dir/(config\.yml|inventory/|utils/|requirements\.)|requirements\.(txt|yml)$|galaxy\.yml$|\.github/(workflows/ci\.yml|scripts/molecule-)) ]]; then
    pairs "${all[@]}"
    exit 0
  fi
done

selected=()
for s in "${all[@]}"; do
  for f in "${changed[@]}"; do
    if [[ $f == "$dir/$s/"* ]]; then
      selected+=("$s"); break
    fi
    if [[ $f =~ ^roles/([^/]+)/ ]]; then
      role=${BASH_REMATCH[1]}
      if [[ $role == "$s" ]] || grep -qsE "$namespace\.$name\.$role([^[:alnum:]_]|\$)" "$dir/$s/converge.yml"; then
        selected+=("$s"); break
      fi
    fi
  done
done

pairs "${selected[@]+"${selected[@]}"}"
