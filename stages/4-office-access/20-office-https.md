<!-- title: HTTPS on the office network -->
<!-- files: compose.office.yaml Caddyfile .env.example docs/OFFICE.md docs/INSTALL.md README.md tests/test_office_files.py -->
<!-- test: python3 -m pytest tests/test_office_files.py -q -->
Read AGENTS.md first and follow it. Then do only the task below.
- Change only the files listed under "files" at the top of this prompt. Don't touch audits.py, story_rules.py, the model prompts or any labels.json.
- Do not commit, push, switch branches or open PRs. A script does that after checking your work.
- Run the test named at the top and fix your code until it passes. Never edit an existing test's expected values unless this task says to.
- Keep changes small and in the existing style. Python stdlib plus pypdf, python-docx, openpyxl, pytest only.
- If something here can't be done as written, stop and say why. Don't invent a workaround.

## Task
`docker compose -f compose.yaml -f compose.office.yaml up -d` lets staff on the office network open https://<name>. Nothing is opened to the internet.

1. compose.office.yaml: a caddy service (image pinned to a version tag), ports "${CLEARVIEW_LAN_IP:?set CLEARVIEW_LAN_IP in .env}:443:443", volumes for the Caddyfile (read-only) and
   caddy-data, restart unless-stopped. It also gives clearview AMADEUS_AUTH=on and AMADEUS_PUBLIC_HOST=${CLEARVIEW_HOST:?set CLEARVIEW_HOST in .env}. The clearview port stays on 127.0.0.1.
2. Caddyfile: site {$CLEARVIEW_HOST}, `tls internal`, reverse_proxy clearview:8765, request body limit 50MB, no access log of query strings, and automatic HTTP redirects off,
   since port 80 isn't published.
3. docs/OFFICE.md, in this order: create the first owner BEFORE turning this on (`docker compose exec clearview python3 users.py add NAME --role owner`); give
   the machine a fixed IP; point the name at it in the router's DNS; start it; copy Caddy's root certificate out and install it on each staff computer (say that
   whoever holds Caddy's private key could imitate sites to those computers, so protect the caddy-data volume); add and disable staff; what to do when someone leaves.
   Then "Don't": never forward port 443 on the router, never share one account. For staff at home, use a VPN such as Tailscale rather than opening a port.
4. docs/OFFICE.md ends with "Before real client data": a security review by someone who didn't write this, an encrypted disk, tested backup and restore, and
   a lawyer's answer on HIPAA and business associate agreements.

## Test: tests/test_office_files.py (reads files as text)
- The caddy port uses CLEARVIEW_LAN_IP and no published port is open to every address. No :latest.
- AMADEUS_AUTH is on and both variables are required. The Caddyfile has tls internal.
- OFFICE.md creates the owner before the start command.
- If Docker Compose is available, `config -q` passes with both files and test values; otherwise skip.
