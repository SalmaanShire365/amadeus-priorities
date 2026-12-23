# Building Clearview stage by stage with OpenCode

> Stages 01-07 below are finished and merged. For the next work (08-20) see `stages/README.md`. The runner now needs
> `STAGES_DIR` and skips any stage whose PR is merged, so finished stages are never rebuilt.

`scripts/run-stages.sh` works through `stages/01-…` to `07-…`. For each stage it:

1. creates the branch `stage/<name>` from the previous stage's branch (the first one from `BASE`);
2. sends the stage prompt to OpenCode with Qwen Coder (`opencode run --model $BUILD_MODEL`);
3. checks that only the files the stage lists were changed, then runs the stage's own test, `tests/test_audits.py` and
   the whole suite. If anything fails, it sends the error back to Qwen and tries again (3 tries by default);
4. commits, pushes and opens a PR whose base is the previous stage's branch (stacked PRs, so each PR shows one stage);
5. optionally has a second model review the diff and post the review on the PR (`REVIEW_MODEL`).

Qwen only edits files. The script decides whether a stage passed, so a stage is never "done" with a failing test.

## One-time setup (on the machine where OpenCode and Qwen run)
```bash
# 1. GitHub CLI, signed in to the account that owns the repo
gh auth login
# 2. Your model ids as OpenCode knows them
opencode models            # find the Qwen Coder 30B id (e.g. sern/qwen3-coder-30b) and the Claude one
# 3. Put this kit in the repo and commit it through a PR, not straight onto main
git checkout -b stage-runner origin/phone/handoff-1213-202048
cp -r <kit>/stages <kit>/scripts <kit>/STAGES-README.md .
git add stages scripts STAGES-README.md && git commit -m "Stage prompts and runner for OpenCode"
git push -u origin stage-runner && gh pr create --base main --title "Stage runner" --body "Prompts and runner for stages 01-07"
```
Your latest work is on `phone/handoff-1213-202048`; `main` is still the Dec 2 version. Either merge the handoff and runner
PR into main first and run with `BASE=main`, or start the stack from the runner branch with `BASE=stage-runner`.

## Run everything
```bash
tmux new -s build          # so it keeps going if the terminal closes
BASE=stage-runner BUILD_MODEL=sern/qwen3-coder-30b REVIEW_MODEL=anthropic/<claude-model-id> scripts/run-stages.sh
```
- Stages 06 (email digest) and 07 (end-to-end eval) call the app's model on SERN. If llama-server isn't reachable the
  runner stops before them, and you can start it and run again.
- Running the script again resumes. A stage whose branch is already on GitHub is skipped.
- One stage only: `ONLY=05-daily-digest …`.

## When a stage fails
The runner stops and leaves `stage/<name>` checked out, with logs in `.stage-logs/`.
1. Open `opencode` on that branch. Switch to Claude with `/models` if Qwen is stuck, and fix it using `.stage-logs/<name>.fail`.
2. Commit the fix on that branch (no push needed).
3. Run the script again. It checks your fix with the same tests and file limits, then pushes and opens the PR.

To start a stage over: `git checkout <previous branch> && git branch -D stage/<name>`.

## Merging
Merge in order: 01 into its base, then 02, and so on. After merging a PR, GitHub moves the next PR's base automatically if
"Automatically delete head branches" is on; otherwise change the base to `main` in the PR before merging it.
Before merging 04 (Today page), open the page once at full width and at 390px, as DESIGN.md section 5 asks.

## Stages
| # | Stage | Needs SERN model |
|---|---|---|
| 01 | Demo mode: `engine.py --demo larkspur`, DEMO.md | no |
| 02 | Stories for every audit finding, closed only with proof | no |
| 03 | Owner actions: confirm, resolve, dismiss, reopen | no |
| 04 | Today page: needs me / what changed / stop worrying | no |
| 05 | Daily digest page `/digest` | no |
| 06 | Email digest | yes |
| 07 | End-to-end eval scorecard | yes |

Not covered here, and still yours to do by hand: the blind check on real Supportive Living admin documents (PLAN step 12).
Label them before running, and keep them out of the repo.
