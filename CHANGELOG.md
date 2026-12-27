# Changelog

## Unreleased — local SHIYU candidate (2026-12-27)
- Preserve upstream GPL-3.0-or-later attribution; separate fork documentation from upstream published artifacts.
- Default to read-only tools and OAuth read scope; default direct bind to loopback.
- Reject unredacted logging in configuration and logger initialization; exclude raw audit payloads, identities, error text and HTTP request target logs.
- Open folders read-only and use BODY.PEEK for message and attachment retrieval.
- Do not use example configuration as runtime secrets; expand ignore rules.
- Regression tests and private candidate review gates.
