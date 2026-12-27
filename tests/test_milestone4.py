from __future__ import annotations

import os
import smtplib
import socket
import ssl

import pytest

from imap_smtp_mcp.attachments import AttachmentData
from imap_smtp_mcp.config import load_config
from imap_smtp_mcp.errors import BackendUnavailableError, InvalidInputError, PermissionDisabledError
from imap_smtp_mcp.send_tools import SendEmailService, parse_outbound_attachments
from imap_smtp_mcp.smtp_adapter import SmtpAdapter, SmtpTlsError


class FakeSmtpClient:
    def __init__(self) -> None:
        self.started_tls = False
        self.logged_in = False
        self.login_args = None
        self.sent = False
        self.send_calls = 0
        self.sent_message = None
        self.quit_calls = 0

    def starttls(self, *, context):
        self.started_tls = True
        return 220, b"ready"

    def login(self, username, password):
        self.logged_in = True
        self.login_args = (username, password)
        return 235, b"ok"

    def send_message(self, message):
        self.sent = True
        self.send_calls += 1
        self.sent_message = message
        return {}

    def quit(self):
        self.quit_calls += 1
        return 221, b"bye"


class FakeImapClient:
    def __init__(self) -> None:
        self.appended = False
        self.append_calls = 0
        self.appended_folder: str | None = None
        self.logout_calls = 0

    def login(self, user, password):
        return "OK", []

    def append(self, folder, flags, date_time, message):
        self.appended = True
        self.append_calls += 1
        self.appended_folder = folder
        return "OK", []

    def logout(self):
        self.logout_calls += 1
        return "BYE", []


def _base_env():
    return {
        "IMAP_HOST": "imap.example.com",
        "IMAP_PORT": "993",
        "IMAP_MODE": "ssl",
        "SMTP_HOST": "smtp.example.com",
        "SMTP_PORT": "465",
        "SMTP_MODE": "ssl",
        "IMAP_SENT_FOLDER": "Sent",
        "IMAP_TRASH_FOLDER": "Trash",
        "AUDIT_LOG_DIR": "/tmp/imap-smtp-audit",
        "OAUTH_DEV_INSECURE_SECRETS": "true",
        "ACTION_SEND_EMAIL": "true",
    }


@pytest.fixture
def config(monkeypatch):
    for k, v in _base_env().items():
        monkeypatch.setenv(k, v)
    return load_config()


def test_smtp_adapter_ssl_and_port(config):
    seen = {}

    def smtp_ssl_factory(host, port, *, timeout, context):
        seen["host"] = host
        seen["port"] = port
        seen["timeout"] = timeout
        seen["context"] = context
        return FakeSmtpClient()

    adapter = SmtpAdapter(config, smtp_ssl_factory=smtp_ssl_factory)
    client = adapter.connect("user", "pass")
    assert isinstance(client, FakeSmtpClient)
    assert seen["host"] == "smtp.example.com"
    assert seen["port"] == 465
    assert seen["timeout"] == 30
    assert isinstance(seen["context"], ssl.SSLContext)


def test_smtp_adapter_starttls(config):
    os.environ["SMTP_MODE"] = "starttls"
    cfg = load_config()
    client = FakeSmtpClient()

    seen = {}

    def starttls_factory(host, port, *, timeout):
        seen["host"] = host
        seen["port"] = port
        seen["timeout"] = timeout
        return client

    adapter = SmtpAdapter(cfg, smtp_starttls_factory=starttls_factory)
    adapter.connect("user", "pass")
    assert client.started_tls
    assert seen == {"host": "smtp.example.com", "port": 465, "timeout": 30}


def test_smtp_timeout_must_be_positive(monkeypatch):
    for k, v in _base_env().items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("SMTP_TIMEOUT_SECONDS", "0")

    with pytest.raises(ValueError, match="SMTP_TIMEOUT_SECONDS must be > 0"):
        load_config()


def test_smtp_tls_failure(config):
    def smtp_ssl_factory(host, port, *, timeout, context):
        raise ssl.SSLError("bad cert")

    adapter = SmtpAdapter(config, smtp_ssl_factory=smtp_ssl_factory)
    with pytest.raises(SmtpTlsError, match="SMTP TLS verification failed"):
        adapter.connect("u", "p")


def test_send_email_flag_blocked(config):
    os.environ["ACTION_SEND_EMAIL"] = "false"
    cfg = load_config()
    service = SendEmailService(SmtpAdapter(cfg, smtp_ssl_factory=lambda *_args, **_kwargs: FakeSmtpClient()), cfg)
    with pytest.raises(PermissionDisabledError, match="Action disabled: send_email"):
        service.send_email("smtp-u", "smtp-p", "alice@example.com", ("bob@example.com",), "s", "b")


def test_send_email_defaults_to_smtp_only(config):
    smtp_client = FakeSmtpClient()

    service = SendEmailService(
        SmtpAdapter(config, smtp_ssl_factory=lambda *_args, **_kwargs: smtp_client),
        config,
    )
    service.send_email("smtp-u", "smtp-p", "alice@example.com", ("bob@example.com",), "Hello", "Body")
    assert smtp_client.send_calls == 1
    assert smtp_client.quit_calls == 1
    assert not hasattr(service, "_imap_adapter")


def test_send_email_closes_smtp_after_success(config):
    smtp_client = FakeSmtpClient()
    service = SendEmailService(
        SmtpAdapter(config, smtp_ssl_factory=lambda *_args, **_kwargs: smtp_client),
        config,
    )
    service.send_email("smtp-u", "smtp-p", "alice@example.com", ("bob@example.com",), "Hello", "Body")
    assert smtp_client.quit_calls == 1


def test_send_email_smtp_failure_maps_backend_unavailable_without_imap(config):
    class BrokenSmtp(FakeSmtpClient):
        def send_message(self, message):
            super().send_message(message)
            raise SmtpTlsError("send failed")

    smtp_client = BrokenSmtp()
    service = SendEmailService(
        SmtpAdapter(config, smtp_ssl_factory=lambda *_args, **_kwargs: smtp_client),
        config,
    )
    with pytest.raises(BackendUnavailableError, match="SMTP backend unavailable"):
        service.send_email("smtp-u", "smtp-p", "alice@example.com", ("bob@example.com",), "Hello", "Body")
    assert smtp_client.quit_calls == 1


def test_send_email_with_sent_folder_spaces_does_not_connect_imap(config, monkeypatch):
    monkeypatch.setenv("IMAP_SENT_FOLDER", "Sent Items")
    cfg = load_config()
    smtp_client = FakeSmtpClient()

    service = SendEmailService(
        SmtpAdapter(cfg, smtp_ssl_factory=lambda *_args, **_kwargs: smtp_client),
        cfg,
    )
    service.send_email("smtp-u", "smtp-p", "alice@example.com", ("bob@example.com",), "Hello", "Body")
    assert smtp_client.send_calls == 1


def test_send_email_rejects_append_request_without_smtp_or_imap(config):
    smtp_client = FakeSmtpClient()
    service = SendEmailService(SmtpAdapter(config, smtp_ssl_factory=lambda *_args, **_kwargs: smtp_client), config)
    with pytest.raises(InvalidInputError, match="append_to_sent is not supported"):
        service.send_email("smtp-u", "smtp-p", "alice@example.com", ("bob@example.com",), "Hello", "Body", append_to_sent=True)
    assert smtp_client.send_calls == 0
    assert not hasattr(service, "_imap_adapter")

def test_send_email_invalid_addresses(config):
    service = SendEmailService(SmtpAdapter(config, smtp_ssl_factory=lambda *_args, **_kwargs: FakeSmtpClient()), config)
    with pytest.raises(InvalidInputError, match="invalid from address"):
        service.send_email("smtp-u", "smtp-p", "nope", ("bob@example.com",), "s", "b")
    with pytest.raises(InvalidInputError, match="invalid recipient address"):
        service.send_email("smtp-u", "smtp-p", "alice@example.com", ("bad",), "s", "b")


def test_send_email_smtp_failure_maps_backend_unavailable(config):
    def smtp_ssl_factory(*_args, **_kwargs):
        raise OSError("down")

    service = SendEmailService(SmtpAdapter(config, smtp_ssl_factory=smtp_ssl_factory), config)
    with pytest.raises(BackendUnavailableError, match="SMTP backend unavailable"):
        service.send_email("smtp-u", "smtp-p", "alice@example.com", ("bob@example.com",), "s", "b")




def test_send_email_uses_smtp_credentials_only(config):
    smtp_client = FakeSmtpClient()
    service = SendEmailService(SmtpAdapter(config, smtp_ssl_factory=lambda *_args, **_kwargs: smtp_client), config)
    service.send_email("smtp-username", "smtp-password", "alice@example.com", ("bob@example.com",), "Subject", "Body")
    assert smtp_client.login_args == ("smtp-username", "smtp-password")
    assert smtp_client.send_calls == 1
    assert not hasattr(service, "_imap_adapter")


def test_send_email_maps_transport_failures(config):
    for error in (smtplib.SMTPException("smtp"), OSError("os"), socket.timeout("timeout")):
        class BrokenSmtp(FakeSmtpClient):
            def send_message(self, message):
                super().send_message(message)
                raise error

        smtp_client = BrokenSmtp()
        service = SendEmailService(SmtpAdapter(config, smtp_ssl_factory=lambda *_args, **_kwargs: smtp_client), config)
        with pytest.raises(BackendUnavailableError, match="SMTP backend unavailable"):
            service.send_email("smtp-u", "smtp-p", "alice@example.com", ("bob@example.com",), "Hello", "Body")
        assert smtp_client.send_calls == 1

def test_send_email_uses_from_display_name(config):
    smtp_client = FakeSmtpClient()
    service = SendEmailService(
        SmtpAdapter(config, smtp_ssl_factory=lambda *_args, **_kwargs: smtp_client),
        config,
    )
    service.send_email("smtp-u", "smtp-p", "alice@example.com", ("bob@example.com",), "Subject", "Body", from_display_name="Alice Sender")
    assert smtp_client.sent
    assert smtp_client.sent_message["From"] == "Alice Sender <alice@example.com>"
    assert "Reply-To" not in smtp_client.sent_message


def test_send_email_sets_reply_to_when_requested(config):
    smtp_client = FakeSmtpClient()
    service = SendEmailService(
        SmtpAdapter(config, smtp_ssl_factory=lambda *_args, **_kwargs: smtp_client),
        config,
    )
    service.send_email(
        "smtp-u",
        "smtp-p",
        "alice@example.com",
        ("bob@example.com",),
        "Subject",
        "Body",
        from_display_name="Alice Sender",
        reply_to_address="alice@example.com",
    )
    assert smtp_client.sent_message["Reply-To"] == "alice@example.com"


def test_send_email_adds_allowed_attachments(config):
    smtp_client = FakeSmtpClient()
    service = SendEmailService(
        SmtpAdapter(config, smtp_ssl_factory=lambda *_args, **_kwargs: smtp_client),
        config,
    )

    service.send_email(
        "smtp-u",
        "smtp-p",
        "alice@example.com",
        ("bob@example.com",),
        "Subject",
        "Body",
        attachments=(AttachmentData(filename="note.txt", content_type="text/plain", content=b"hello"),),
    )

    attachments = list(smtp_client.sent_message.iter_attachments())
    assert len(attachments) == 1
    assert attachments[0].get_filename() == "note.txt"
    assert attachments[0].get_content_type() == "text/plain"
    assert attachments[0].get_payload(decode=True) == b"hello"


def test_send_email_rejects_too_many_attachments_before_smtp(config, monkeypatch):
    monkeypatch.setenv("MCP_ATTACHMENT_MAX_COUNT", "1")
    cfg = load_config()
    smtp_client = FakeSmtpClient()
    service = SendEmailService(
        SmtpAdapter(cfg, smtp_ssl_factory=lambda *_args, **_kwargs: smtp_client),
        cfg,
    )

    with pytest.raises(InvalidInputError, match="at most 1 attachments"):
        service.send_email(
            "smtp-u",
            "smtp-p",
            "alice@example.com",
            ("bob@example.com",),
            "Subject",
            "Body",
            attachments=(
                AttachmentData(filename="a.txt", content_type="text/plain", content=b"a"),
                AttachmentData(filename="b.txt", content_type="text/plain", content=b"b"),
            ),
        )

    assert not smtp_client.sent


def test_send_email_rejects_blocked_and_oversized_attachments_before_smtp(config, monkeypatch):
    monkeypatch.setenv("MCP_ATTACHMENT_MAX_BYTES", "3")
    cfg = load_config()
    smtp_client = FakeSmtpClient()
    service = SendEmailService(
        SmtpAdapter(cfg, smtp_ssl_factory=lambda *_args, **_kwargs: smtp_client),
        cfg,
    )

    with pytest.raises(InvalidInputError, match="blocked by MIME type"):
        service.send_email(
            "smtp-u",
            "smtp-p",
            "alice@example.com",
            ("bob@example.com",),
            "Subject",
            "Body",
            attachments=(AttachmentData(filename="page.txt", content_type="text/html", content=b"x"),),
        )
    with pytest.raises(InvalidInputError, match="attachment exceeds maximum size"):
        service.send_email(
            "smtp-u",
            "smtp-p",
            "alice@example.com",
            ("bob@example.com",),
            "Subject",
            "Body",
            attachments=(AttachmentData(filename="a.txt", content_type="text/plain", content=b"1234"),),
        )

    assert not smtp_client.sent


def test_parse_outbound_attachments_rejects_zero_policy_and_invalid_base64(config, monkeypatch):
    monkeypatch.setenv("MCP_ATTACHMENT_MAX_COUNT", "0")
    cfg = load_config()

    with pytest.raises(InvalidInputError, match="at most 0 attachments"):
        parse_outbound_attachments(
            [{"filename": "note.txt", "content_type": "text/plain", "content_base64": "aGVsbG8="}],
            cfg,
        )

    monkeypatch.setenv("MCP_ATTACHMENT_MAX_COUNT", "10")
    cfg = load_config()
    with pytest.raises(InvalidInputError, match="invalid base64"):
        parse_outbound_attachments(
            [{"filename": "note.txt", "content_type": "text/plain", "content_base64": "not base64"}],
            cfg,
        )


def test_parse_outbound_attachments_rejects_bad_filename(config):
    with pytest.raises(InvalidInputError, match="path separators"):
        parse_outbound_attachments(
            [{"filename": "../note.txt", "content_type": "text/plain", "content_base64": "aGVsbG8="}],
            config,
        )
