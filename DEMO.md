# Clearview demo: Larkspur Home Care (10 minutes)

Larkspur Home Care is a made-up agency. Every name and number in it is invented. In the demo, "today" is
Monday 14 Dec 2026.

## Before the demo
- [ ] The model server (`http://<your-model-server>:8080/v1` or Ollama) is running. If it is not, the audit checks still work, but the
      letters and emails show "Could not read" and the dashboard shows a startup check notice. Say so if that happens.
- [ ] Install dependencies in a virtual environment, before the demo command:
      ```bash
      python3 -m venv .venv
      source .venv/bin/activate
      pip install -r requirements.txt
      ```
- [ ] Start the demo early and wait until the top bar says "Up to date" and the Email digest page lists 8 emails.
- [ ] Do a full practice run of the steps below once, the same day.
- [ ] Close other apps and notifications. Make the browser full screen.
- [ ] Open a terminal in the repo folder.

## 1. Start (1 min)
```bash
python3 engine.py --demo larkspur
```
Open http://127.0.0.1:8765.

What to say: "This is a fresh copy of one week of Larkspur's exports, emails and one state letter. It runs on
computers we control, not a cloud service. Your own folder and saved work are not touched." (The demo runs in `runs/demo-larkspur/`.)

### If you can't reach the model server
Use a small local model with Ollama instead:
```bash
ollama pull qwen2.5:3b
AMADEUS_BACKEND=ollama python3 engine.py --demo larkspur
```
A small model may give different deadlines and email categories than the ones below. The audit findings stay the same.

## 2. Overview: 12 problems (2 min)
The Overview and Audit findings pages show 12 problems found in the exports. Open any one: it shows the exact
rows behind it (which file, which row).

What to say: "Each finding comes from exact checks on your own exports, not from a guess. You can see the rows
that caused it."

## 3. Harold Voss: claim and visit don't match (1 min)
Open the finding for Harold Voss (claim CLM-2612-010, visit V1010 on Wed 9 Dec). The claim bills 16 units,
which is 240 minutes. The EVV visit shows 180 minutes.

What to say: "Clearview shows both records side by side. It doesn't decide which one is right. Your office
checks and fixes it."

## 4. Ben Carter's expired CPR (2 min)
Open the Today page, then the Ben Carter CPR story. His CPR expired on 30 Nov. The timeline shows 2 visits
he worked after that date (V1006 and V1014).

At the bottom, under "May be related", is the state survey correction order. It is about missing CPR records.

What to say: "The letter is shown as *may be related*. Clearview doesn't claim the letter is about Ben. It puts
them side by side so you can decide."

## 5. New evidence arrives (2 min)
The office gets an updated credentials export. In a second terminal, in the repo folder:
```bash
cp samples/larkspur-home-care/demo/caregiver_credentials_2026-12-14.xlsx runs/demo-larkspur/watched/hr/
```
Within about 5 seconds, the CPR story moves to "What can I stop worrying about?" on the Today page. Open it:
it shows the old expiry date and the new one, with the row from the new file as proof. The 2 visits worked
while it was expired stay on record.

What to say: "You didn't tell it anything. You saved the new export in the folder, and it updated the story
and showed its proof."

## 6. Close it and keep it closed (1 min)
Story from step 5 is now resolved. Stop the engine (Ctrl+C) and start it again **without** `--demo`, using the
same demo folder:
```bash
AMADEUS_WATCHED=runs/demo-larkspur/watched AMADEUS_STATE=runs/demo-larkspur/state.json \
SPIKE_TODAY=2026-12-14 SPIKE_BUSINESS="Larkspur Home Care, a home care agency" python3 engine.py
```
Reload the page. The CPR story is still resolved.

What to say: "Your work is saved. When you open it tomorrow, what you settled stays settled."

You can also settle a story by hand: open it, write a short reason, then choose Mark resolved or Dismiss.
Open it again and choose Bring it back to undo that.

## 7. What it does not do (1 min)
- It sends nothing and edits nothing. No emails go out. Your billing, EVV and HR systems are not changed.
- A finding is a reason to check, not a billing or compliance decision. People make the decision.
- Letters and emails are read by a local model that can make mistakes. Every item it reads links to the
  original words, so you can check.
