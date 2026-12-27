# SHIYU Mail MCP (Personal Email Connector) — private release candidate

[中文说明](README.zh-CN.md) | [Upstream project](https://github.com/mrworf/imap-smtp-mcp)

This is a local adaptation of the GPL-3.0-or-later upstream project, not a claim to original authorship. It targets self-hosted IMAP mail, including NetEase enterprise mail. This candidate has not been published. Upstream images and badges are not evidence of this fork’s adoption.

`imap-smtp-mcp` advertises itself as Personal Email Connector, a self-hosted MCP server that lets compatible remote MCP clients use a regular IMAP and SMTP account. It exposes an HTTP MCP endpoint, handles OAuth authorization, verifies users through IMAP login, and stores mailbox credentials encrypted in a local SQLite-backed OAuth store.

The intended production shape is a Docker container behind a public HTTPS reverse proxy. Remote MCP clients see only the public `/sse` endpoint and the OAuth metadata endpoints; IMAP and SMTP credentials are entered during OAuth authorization and are never supplied as tool arguments.

## What It Provides

- ChatGPT-compatible remote MCP over Streamable HTTP-style JSON-RPC at `/sse`.
- Built-in OAuth authorization-code + PKCE flow with Dynamic Client Registration.
- Separate IMAP and SMTP credentials per OAuth session.
- ChatGPT-friendly mail aliases for common search, recent-mail, and send-mail requests.
- SQLite persistence for OAuth clients, sessions, authorization codes, and refresh tokens.
- Encrypted credential storage and audit logging with secret redaction.
- IMAP folder lifecycle tools for creating, renaming, and deleting folders, guarded by write scopes and disabled-by-default action flags.
- Docker deployment with healthchecks and reverse-proxy support.

## Documentation

- [Deployment guide](docs/deployment.md): Docker, reverse proxy, direct HTTPS, OAuth secrets, and runtime setup.
- [Integration guide](INTEGRATIONS.md): ChatGPT setup, routing quirks, and untested notes for Claude, Mistral, Perplexity, and other MCP clients.
- [Configuration reference](docs/configuration.md): complete environment-variable reference for server and test-suite settings.
- [Example prompts](docs/example_prompts.md): safe prompts for common mail actions and full-capability smoke testing.
- [Local shell debugging](docs/local_debug.md): non-production helper for running without Docker, including reverse-proxy and standalone HTTPS modes.
- [Manual MCP compatibility suite](docs/manual_mcp_compat_suite.md): destructive end-to-end mailbox test flow.
- [Security operations](docs/security_operations.md): secrets, audit logs, OAuth cookies, and operational security notes.

## Safe defaults and setup

- Default OAuth scope: `mail:read`. All send and mailbox mutation flags default to false. Read methods open mailboxes read-only and use PEEK.
- Audit logs omit mailbox contents, raw arguments/results and raw backend errors; unredacted mode is rejected.
- Never point a public installation at the maintainer's business mailbox. Use your own account, HTTPS and an authenticated MCP client. Keep the backend port bound to loopback with a TLS-terminating reverse proxy.

Python 3.12; install and test from the repository root:

```bash
python -m venv .venv
# On POSIX: source .venv/bin/activate; on Windows: .venv\Scripts\Activate.ps1
python -m pip install -e '.[dev]'
python -m pytest -q
python -m ruff check .
python -m mypy src
```

For Docker, copy `env.example` to `.env`, replace all secret placeholders with separate high-entropy values, supply your own mailbox endpoints and configure writable private runtime volumes. Follow the deployment guide for HTTPS and OAuth redirect URI allowlisting. Never commit .env or runtime data. Run `docker compose up --build` only after checking configuration. No fork container image has been published.

## Local Debugging

For quick debugging outside Docker:

```bash
.venv/bin/python scripts/run_debug_server.py \
  --mode reverse-proxy \
  --host 127.0.0.1 \
  --port 8000 \
  --public-base-url https://mail-mcp.example.com
```

The shell helper is not a production launcher. It creates local runtime directories and may generate debug-only secrets or self-signed certificates. See [local shell debugging](docs/local_debug.md) before exposing it on a LAN/VPN interface.

## License

This project is licensed under the GNU General Public License v3.0 or later (GPL-3.0-or-later). See [LICENSE](LICENSE).
