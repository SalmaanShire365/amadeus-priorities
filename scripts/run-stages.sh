#!/usr/bin/env bash
# Build every stage in STAGES_DIR with OpenCode, one branch and one PR per stage.
#
#   BUILD_MODEL=<provider/model> scripts/run-stages.sh            # e.g. BUILD_MODEL=sern/qwen3-coder-30b
#   BUILD_MODEL=... REVIEW_MODEL=anthropic/<claude model> scripts/run-stages.sh
#   STAGES_DIR=stages/1-foundation ONLY=08-fresh-clone scripts/run-stages.sh   # one stage
# STAGES_DIR is one batch of stages. Merge a batch before starting the next.
#
# The model only edits files. This script runs the tests, checks which files changed, commits, pushes and opens
# the PR, so a stage can't be "done" unless its tests really pass. PRs are stacked: each one's base is the
# previous stage's branch, so every PR shows only its own stage. Merge them in order.
# Re-running resumes: a stage whose branch is already on GitHub is skipped.
set -euo pipefail

BUILD_MODEL=${BUILD_MODEL:?set BUILD_MODEL to your OpenCode model id for Qwen Coder, e.g. sern/qwen3-coder-30b}
REVIEW_MODEL=${REVIEW_MODEL:-}           # optional: a second model reviews each diff and comments on the PR
BASE=${BASE:-main}
TRIES=${TRIES:-3}
ONLY=${ONLY:-}
STAGES_DIR=${STAGES_DIR:?set STAGES_DIR to one batch, e.g. stages/1-foundation}
[ -d "$STAGES_DIR" ] || { echo "no such folder: $STAGES_DIR"; exit 1; }
# Tests that need the model on SERN. They run only in stages marked needs-model.
MODEL_TESTS=(--deselect tests/test_deadlines.py --deselect tests/test_readers.py::test_extract_routers
             --deselect tests/test_email_digest.py)

command -v opencode >/dev/null || { echo "opencode not found"; exit 1; }
command -v gh >/dev/null || { echo "gh not found: install GitHub CLI and run gh auth login"; exit 1; }
gh auth status >/dev/null 2>&1 || { echo "gh is not signed in: run gh auth login"; exit 1; }
[ -z "$(git status --porcelain)" ] || { echo "working tree not clean; commit or stash first"; exit 1; }

meta() { sed -n "s/^<!-- $1: \(.*\) -->$/\1/p" "$2" | head -1; }
mkdir -p .stage-logs
grep -qxF ".stage-logs/" .git/info/exclude 2>/dev/null || echo ".stage-logs/" >> .git/info/exclude  # local only, never committed

git fetch -q origin
prev=$BASE
for f in "$STAGES_DIR"/[0-9]*.md; do
  name=$(basename "$f" .md)
  branch="stage/$name"
  title=$(meta title "$f"); test_cmd=$(meta test "$f"); read -ra allowed <<< "$(meta files "$f")"; needs_model=$(meta needs-model "$f")
  if [ -n "$ONLY" ] && [ "$ONLY" != "$name" ]; then
    git ls-remote --exit-code --heads origin "$branch" >/dev/null 2>&1 && prev=$branch
    continue
  fi
  if [ -n "$(gh pr list --state merged --head "$branch" --json number --jq '.[].number')" ]; then
    echo "== $name: already merged, skipping"; continue
  fi
  if git ls-remote --exit-code --heads origin "$branch" >/dev/null 2>&1; then
    echo "== $name: already on GitHub, skipping"; prev=$branch; continue
  fi
  if [ -n "$needs_model" ] && ! curl -sf -m 5 "${AMADEUS_LLM_URL:?set AMADEUS_LLM_URL}/models" >/dev/null; then
    echo "== $name needs the model on SERN and it is not reachable. Start llama-server and run again."; exit 1
  fi

  echo "== $name: $title  (base $prev)"
  resume=""
  if git rev-parse -q --verify "refs/heads/$branch" >/dev/null; then
    resume=1; git checkout -q "$branch"   # a stage you fixed by hand: just check it and open the PR
    echo "   local branch found: checking your fix instead of building"
  else
    git checkout -q "$prev"; git pull -q --ff-only origin "$prev" 2>/dev/null || true
    git checkout -q -b "$branch"
  fi

  ok=""; : > ".stage-logs/$name.fail"
  for try in $(seq 1 "$TRIES"); do
    prompt="$(cat "$f")"
    if [ -n "$resume" ]; then try=0; fi
    if [ -s ".stage-logs/$name.fail" ]; then
      prompt+=$'\n\n## Your last attempt did not pass. Fix this and nothing else:\n```\n'"$(tail -60 ".stage-logs/$name.fail")"$'\n```'
    fi
    if [ -z "$resume" ]; then
      echo "   try $try: building with $BUILD_MODEL"
      opencode run ${OPENCODE_ATTACH:+--attach "$OPENCODE_ATTACH"} --model "$BUILD_MODEL" "$prompt" > ".stage-logs/$name-try$try.log" 2>&1 || true
    fi

    # 1. only the files the stage allows (committed by hand on this branch, or still uncommitted)
    changed=$( { git diff --name-only "$prev"...HEAD; git diff --name-only; git ls-files --others --exclude-standard; } | sort -u)
    bad=""
    for c in $changed; do
      hit=""; for a in "${allowed[@]}"; do [[ "$c" == $a ]] && hit=1; done
      [ -n "$hit" ] || bad+="$c "
    done
    if [ -n "$bad" ] && [ -n "$resume" ]; then echo "!! $name: your branch changes files outside the stage: $bad"; exit 1; fi
    if [ -n "$bad" ]; then echo "Changed files outside this stage: $bad. Undo those changes." > ".stage-logs/$name.fail"; for c in $bad; do git ls-files --error-unmatch "$c" >/dev/null 2>&1 && git checkout -q -- "$c" || rm -rf -- "$c"; done; continue; fi
    if [ -z "$changed" ]; then echo "No files were changed." > ".stage-logs/$name.fail"; continue; fi

    # 2. the stage's own test, the audit check, and every test that doesn't need the model
    model_args=("${MODEL_TESTS[@]}"); [ -n "$needs_model" ] && model_args=()
    if bash -c "$test_cmd" > ".stage-logs/$name.fail" 2>&1 \
       && python3 tests/test_audits.py >> ".stage-logs/$name.fail" 2>&1 \
       && python3 -m pytest tests/ -q "${model_args[@]}" >> ".stage-logs/$name.fail" 2>&1; then
      ok=1; break
    fi
    [ -n "$resume" ] && break
  done

  if [ -z "$ok" ]; then
    echo "!! $name failed after $TRIES tries. Logs: .stage-logs/$name-try*.log and .stage-logs/$name.fail"
    echo "   Fix it in OpenCode on branch $branch (switch the model to Claude if Qwen is stuck), then run this script"
    echo "   again: it checks your fix, commits, pushes and opens the PR. To start the stage over: git branch -D $branch"
    exit 1
  fi

  git add -A
  git diff --cached --quiet || git commit -qm "$title" -m "Stage $name. Built in OpenCode with $BUILD_MODEL; tests run by scripts/run-stages.sh."
  git push -q -u origin "$branch"
  body=$(printf '## %s\n\nStage `%s`, spec in `%s`.\n\n### Checks run by the stage runner\n- `%s`\n- `python3 tests/test_audits.py`\n- `python3 -m pytest tests/ -q`%s\n\n### Files\n```\n%s\n```\n\nBuilt with OpenCode (%s). Stacked on `%s`: merge that first.\n' \
    "$title" "$name" "$f" "$test_cmd" "$([ -n "$needs_model" ] && echo " (including model tests)" || echo " (model tests skipped)")" \
    "$(git diff --stat "$prev"...HEAD)" "$BUILD_MODEL" "$prev")
  url=$(gh pr create --base "$prev" --head "$branch" --title "$title" --body "$body")
  echo "   PR: $url"

  if [ -n "$REVIEW_MODEL" ]; then
    review="Review this diff against the spec below. List real bugs first (file:line, why), then anything that breaks AGENTS.md rules, then missing tests. No praise, no summary. If there is nothing wrong, say so in one line.

## Spec
$(cat "$f")

## Diff
$(git diff "$prev"...HEAD)"
    opencode run --model "$REVIEW_MODEL" "$review" > ".stage-logs/$name-review.md" 2>&1 || true
    gh pr comment "$url" --body-file ".stage-logs/$name-review.md" >/dev/null && echo "   review posted"
  fi
  prev=$branch
done
git checkout -q "$prev"
echo "== all stages done. Merge the PRs in order, starting with the one based on $BASE."
