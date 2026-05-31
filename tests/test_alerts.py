"""
Tests for alerts.py — verifies cooldown logic, DB logging, and
email suppression when credentials are missing.
"""
import pytest
from unittest.mock import patch, MagicMock
import sys, os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture
def config():
    return {
        "alerts": {"cooldown_minutes": 10, "email_to": "test@example.com"}
    }


@pytest.fixture
def critical_result():
    return {"check": "null_rate", "status": "critical", "message": "payment_value 45% null"}


# ── Cooldown ──────────────────────────────────────────────────────────────────

class TestCooldown:

    def test_alert_sent_when_not_in_cooldown(self, config, critical_result):
        """Alert is dispatched when cooldown has not been hit."""
        with patch("database.was_alerted_recently", return_value=False), \
             patch("database.log_alert") as mock_log, \
             patch("alerts._send_email") as mock_email:
            import alerts
            alerts.send_alert("orders", critical_result, config)
            mock_log.assert_called_once()
            mock_email.assert_called_once()

    def test_alert_suppressed_when_in_cooldown(self, config, critical_result):
        """Alert is NOT dispatched when cooldown is active."""
        with patch("database.was_alerted_recently", return_value=True), \
             patch("database.log_alert") as mock_log, \
             patch("alerts._send_email") as mock_email:
            import alerts
            alerts.send_alert("orders", critical_result, config)
            mock_log.assert_not_called()
            mock_email.assert_not_called()

    def test_correct_cooldown_minutes_passed(self, config, critical_result):
        """Cooldown check uses the value from config."""
        with patch("database.was_alerted_recently", return_value=False) as mock_cd, \
             patch("database.log_alert"), \
             patch("alerts._send_email"):
            import alerts
            alerts.send_alert("orders", critical_result, config)
            args = mock_cd.call_args[0]
            assert args[2] == 10  # cooldown_minutes from config


# ── DB Logging ────────────────────────────────────────────────────────────────

class TestAlertLogging:

    def test_logs_correct_fields(self, config, critical_result):
        """log_alert called with pipeline_name, check_type, severity, message."""
        with patch("database.was_alerted_recently", return_value=False), \
             patch("database.log_alert") as mock_log, \
             patch("alerts._send_email"):
            import alerts
            alerts.send_alert("orders", critical_result, config)
            mock_log.assert_called_once_with(
                "orders", "null_rate", "critical", "payment_value 45% null"
            )

    def test_no_log_when_suppressed(self, config, critical_result):
        """Nothing is logged to DB when alert is suppressed by cooldown."""
        with patch("database.was_alerted_recently", return_value=True), \
             patch("database.log_alert") as mock_log:
            import alerts
            alerts.send_alert("orders", critical_result, config)
            mock_log.assert_not_called()


# ── Email ─────────────────────────────────────────────────────────────────────

class TestEmailSending:

    def test_no_email_when_credentials_missing(self, config, critical_result):
        """When env vars are not set, email is not attempted — just printed."""
        with patch("database.was_alerted_recently", return_value=False), \
             patch("database.log_alert"), \
             patch("os.getenv", return_value=None), \
             patch("smtplib.SMTP_SSL") as mock_smtp:
            import alerts
            alerts.send_alert("orders", critical_result, config)
            mock_smtp.assert_not_called()

    def test_email_sent_when_credentials_present(self, config, critical_result):
        """When credentials are set, SMTP connection is made."""
        mock_server = MagicMock()
        mock_server.__enter__ = MagicMock(return_value=mock_server)
        mock_server.__exit__ = MagicMock(return_value=False)

        with patch("database.was_alerted_recently", return_value=False), \
             patch("database.log_alert"), \
             patch("os.getenv", side_effect=lambda k: "test@gmail.com" if k == "ALERT_EMAIL_FROM" else "password123"), \
             patch("smtplib.SMTP_SSL", return_value=mock_server):
            import alerts
            alerts.send_alert("orders", critical_result, config)
            mock_server.login.assert_called_once()
            mock_server.sendmail.assert_called_once()

    def test_email_subject_contains_severity_and_pipeline(self, config, critical_result):
        """Email subject includes [CRITICAL] and the pipeline name."""
        captured = {}
        mock_server = MagicMock()
        mock_server.__enter__ = MagicMock(return_value=mock_server)
        mock_server.__exit__ = MagicMock(return_value=False)

        def capture_sendmail(from_addr, to_addr, msg_str):
            captured["subject_line"] = msg_str

        mock_server.sendmail.side_effect = capture_sendmail

        with patch("database.was_alerted_recently", return_value=False), \
             patch("database.log_alert"), \
             patch("os.getenv", side_effect=lambda k: "test@gmail.com" if k == "ALERT_EMAIL_FROM" else "password123"), \
             patch("smtplib.SMTP_SSL", return_value=mock_server):
            import alerts
            alerts.send_alert("orders", critical_result, config)

        assert "CRITICAL" in captured["subject_line"]
        assert "orders" in captured["subject_line"]

    def test_email_error_does_not_crash(self, config, critical_result):
        """SMTP failure is caught and does not propagate."""
        with patch("database.was_alerted_recently", return_value=False), \
             patch("database.log_alert"), \
             patch("os.getenv", side_effect=lambda k: "test@gmail.com" if k == "ALERT_EMAIL_FROM" else "pass"), \
             patch("smtplib.SMTP_SSL", side_effect=Exception("Connection refused")):
            import alerts
            alerts.send_alert("orders", critical_result, config)  # must not raise
