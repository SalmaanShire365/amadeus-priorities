# Release stages: from prototype to public demo and client install

Four batches. **Merge each batch into main before starting the next.** The old `stages/01-07` files are finished; leave them alone.

| Batch | Stages | You get | Your check before merging |
|---|---|---|---|
| `1-foundation` | 08 fresh clone, 09 local defaults (10 is already done) | Runs on anyone's machine | Your teammate runs the README steps |
| `2-public-demo` | 11 snapshot, 12 read-only page | A link to share | Export on the model machine, then click through every tab |
| `3-client-install` | 13 settings, 14 setup page, 15 Docker, 16 backups | One-command install | Install on a clean machine, reboot it, restore a backup |
| `4-office-access` | 17 users, 18 sign-in, 19 activity record, 20 HTTPS | Several staff in one office | Security review by a person before real client data |

## Run a batch
```bash
export AMADEUS_BACKEND=openai AMADEUS_LLM_URL=http://<your-model-server>:8080/v1
tmux new -s build
STAGES_DIR=stages/1-foundation BUILD_MODEL=<qwen id> REVIEW_MODEL=<claude id> scripts/run-stages.sh
```
`opencode models` lists the ids. Each stage becomes one branch and one PR, stacked on the stage before it. If a stage fails,
fix it on its branch and run the same command again. `ONLY=<stage name>` runs one stage.

Batches 2 and 3 don't depend on each other. Batch 4 needs batch 3.

For batch 4, set BUILD_MODEL to the Claude id too: sign-in code is the wrong place to save on the model.

## After batch 2 is merged: publish the demo
```bash
python3 export_demo.py                             # on a machine that can reach the model server
python3 -m http.server -d demo-site 8080           # look at it first
```
Commit `demo-site/`, then import the repo in Vercel with Root Directory `demo-site`.
