import hashlib
import json
import os
from pathlib import Path

import pytest

from imap_smtp_mcp.audit import AuditEvent, AuditLogger, _audit_filename
from imap_smtp_mcp.config import ConfigError, load_config


def test_public_defaults_are_read_only(monkeypatch, tmp_path):
    values = {
        "IMAP_HOST": "imap.example.com", "IMAP_PORT": "993", "IMAP_MODE": "ssl",
        "SMTP_HOST": "smtp.example.com", "SMTP_PORT": "587", "SMTP_MODE": "starttls",
        "IMAP_SENT_FOLDER": "Sent", "IMAP_TRASH_FOLDER": "Trash",
        "AUDIT_LOG_DIR": str(tmp_path), "OAUTH_DEV_INSECURE_SECRETS": "true",
    }
    for key in tuple(os.environ):
        if key.startswith(("ACTION_", "MCP_", "OAUTH_", "IMAP_", "SMTP_")):
            monkeypatch.delenv(key)
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    config = load_config()
    assert config.oauth.required_scopes == ("mail:read",)
    assert config.server.host == "127.0.0.1"
    assert {name for name, enabled in config.action_flags.items() if enabled} == {
        "list_folders", "search_emails", "list_emails", "read_email"
    }
    monkeypatch.setenv("MCP_DEBUG_UNREDACTED_LOGS", "true")
    with pytest.raises(ConfigError, match="prohibited"):
        load_config()


def test_audit_rejects_sensitive_metadata_and_pseudonymizes_ids(tmp_path):
    logger = AuditLogger(str(tmp_path))
    sensitive = "private@example.com"
    logger.log_tool_invocation(AuditEvent(
        request_id=sensitive, mcp_user=sensitive, operation="read_email",
        success=False, failure_class="backend_unavailable",
        metadata={"folder": sensitive, "criteria": sensitive,
                  "redirect_uris": [sensitive], "imap_phase": "fetch", "limit": "10"},
        exception_message=sensitive, exception_cause=sensitive,
        exception_traceback=sensitive, message_content=sensitive,
        arguments={"body": sensitive}, result={"body": sensitive},
    ))
    path = Path(tmp_path) / _audit_filename(sensitive)
    raw = path.read_text()
    assert sensitive not in raw
    row = json.loads(raw)
    assert row["request_id"] == hashlib.sha256(sensitive.encode()).hexdigest()
    assert row["metadata"] == {"imap_phase": "fetch", "limit": 10}
    if os.name == "posix":
        assert path.stat().st_mode & 0o077 == 0


def test_public_secrets_reject_example_and_insecure_remote(monkeypatch, tmp_path):
    from imap_smtp_mcp.config import _validate_oauth_secrets, _validate_https_public_url
    from cryptography.fernet import Fernet

    with pytest.raises(ConfigError, match="OAUTH_SIGNING_KEY"):
        _validate_oauth_secrets("replace-with-long-random-signing-secret", "s" * 40,
                                Fernet.generate_key().decode(), False)
    with pytest.raises(ConfigError, match="Fernet"):
        _validate_oauth_secrets("s" * 40, "c" * 40, "replace-with-fernet-key", False)
    monkeypatch.setenv("MCP_ALLOW_INSECURE_PUBLIC_URL", "true")
    with pytest.raises(ConfigError, match="must use https"):
        _validate_https_public_url("http://mail.example.com")
