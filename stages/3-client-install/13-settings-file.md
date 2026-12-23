<!-- title: Settings and data live in one data folder -->
<!-- files: engine.py README.md tests/test_settings.py -->
<!-- test: python3 -m pytest tests/test_settings.py -q -->
Read AGENTS.md first and follow it. Then do only the task below.
- Change only the files listed under "files" at the top of this prompt. Don't touch audits.py, story_rules.py, the model prompts or any labels.json.
- Do not commit, push, switch branches or open PRs. A script does that after checking your work.
- Run the test named at the top and fix your code until it passes. Never edit an existing test's expected values unless this task says to.
- Keep changes small and in the existing style. Python stdlib plus pypdf, python-docx, openpyxl, pytest only.
- If something here can't be done as written, stop and say why. Don't invent a workaround.

## Task
A client can't be asked to set environment variables. Settings come from a file; environment variables still win.

1. engine.py: `DATA = pathlib.Path(os.environ.get("AMADEUS_DATA", HERE))`, created if missing. STATE defaults to DATA/"state.json".
   Settings file: DATA/"settings.json".
2. `load_settings()` returns the file's dict, or {} if there is no file. A broken file: print one clear line and exit 1. Never overwrite it.
3. `setting(env_name, key, default)`: environment variable, then settings.json, then default. Use it for:
   business (SPIKE_BUSINESS), watched (AMADEUS_WATCHED), backend (AMADEUS_BACKEND), llm_url (AMADEUS_LLM_URL), llm_model (AMADEUS_MODEL),
   ollama_model (SPIKE_MODEL), vision_model (SPIKE_VISION). This must happen after _demo_setup() and before the prompts, which are
   f-strings built at import. --demo must ignore settings.json for business and watched (it sets those environment variables already).
4. `save_settings(new)`: check first, return a dict of {key: problem}, and save only if it is empty. Unknown keys are refused; business is 1-120 characters
   on one line; watched is an absolute path to an existing folder; backend is "ollama" or "openai"; llm_url starts with http:// or https://;
   model names are 1-100 characters with no spaces. Write to a .part file with mode 0600, then replace(), like save_state().
5. README.md: a settings table with the key, the environment variable and the default.

## Test: tests/test_settings.py
Use subprocesses with AMADEUS_DATA set to a temp folder for anything read at import.
- File value is used; environment beats file; default when neither. A broken file exits 1 and stays unchanged.
- save_settings refuses each kind of bad value and writes nothing. A good save is mode 0600 and is read back.
- --demo larkspur ignores business and watched in settings.json.
