<!-- title: One-command install with Docker Compose -->
<!-- files: Dockerfile compose.yaml compose.gpu.yaml .dockerignore .env.example .gitignore engine.py docs/INSTALL.md README.md tests/test_docker_files.py -->
<!-- test: python3 -m pytest tests/test_docker_files.py -q -->
Read AGENTS.md first and follow it. Then do only the task below.
- Change only the files listed under "files" at the top of this prompt. Don't touch audits.py, story_rules.py, the model prompts or any labels.json.
- Do not commit, push, switch branches or open PRs. A script does that after checking your work.
- Run the test named at the top and fix your code until it passes. Never edit an existing test's expected values unless this task says to.
- Keep changes small and in the existing style. Python stdlib plus pypdf, python-docx, openpyxl, pytest only.
- If something here can't be done as written, stop and say why. Don't invent a workaround.

## Task
On a machine with Docker, `docker compose up -d` starts Clearview and Ollama. The page is at http://127.0.0.1:8765 on that machine only.

1. engine.py: `HOST = os.environ.get("AMADEUS_HOST", "127.0.0.1")`, used in the ThreadingHTTPServer line. Keep local_only() exactly as it is.
2. Dockerfile: python:3.13-slim; install tesseract-ocr; pip install requirements without pytest; copy only what the app needs (*.py, *.html,
   samples/larkspur-home-care); run as a non-root user with uid 1000; AMADEUS_HOST=0.0.0.0, AMADEUS_DATA=/data, AMADEUS_WATCHED=/files; a HEALTHCHECK using
   python urllib on /; CMD python3 engine.py.
3. compose.yaml:
   - clearview: build ., image clearview:${CLEARVIEW_VERSION:-dev}, ports "127.0.0.1:8765:8765" (never without 127.0.0.1), volumes clearview-data:/data and
     ${CLEARVIEW_FILES:?set CLEARVIEW_FILES in .env}:/files, OLLAMA_URL=http://ollama:11434, SPIKE_MODEL=${CLEARVIEW_MODEL:-qwen2.5:3b}, restart unless-stopped,
     cap_drop ALL, security_opt no-new-privileges.
   - ollama: image pinned to a version tag, not latest; volume ollama-models:/root/.ollama; NO ports; restart unless-stopped; a healthcheck with `ollama list`.
   - model-pull: same image, runs `ollama pull` for the model once ollama is healthy, then exits (OLLAMA_HOST=http://ollama:11434).
4. compose.gpu.yaml: an override that gives ollama the NVIDIA GPU.
5. .env.example with CLEARVIEW_FILES, CLEARVIEW_MODEL, CLEARVIEW_VERSION and TZ, each with a comment. Pass TZ to clearview and install tzdata, since deadlines
   depend on the local date. Add .env to .gitignore.
6. .dockerignore: .git, .env, runs, watched, state.json*, settings.json, venv, .venv, tests, evals, acme-test-folder, demo-site.
7. docs/INSTALL.md, for the person installing: needs (Docker, 16 GB RAM, 20 GB disk), steps for Linux and Windows (Docker Desktop with WSL), starting at boot
   (Linux: `systemctl enable docker`; Windows: Docker Desktop's start-at-sign-in setting, and say that it needs someone signed in), the GPU option,
   viewing logs, stopping. Say that the app writes only to /files/added, for uploads, and that uid 1000 needs access to the folder.

## Test: tests/test_docker_files.py (reads files as text; doesn't need Docker)
- Every published port starts with 127.0.0.1, and the ollama service has no ports.
- No image uses :latest. The Dockerfile has a USER line that isn't root. .dockerignore has every entry above.
- If `docker compose version` works, `docker compose config -q` passes with CLEARVIEW_FILES=/tmp; otherwise skip that test.
