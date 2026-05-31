import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime, timezone


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)
from dotenv import load_dotenv
import database as db

load_dotenv()


def send_alert(pipeline_name, check_result, config):
    check_type = check_result["check"]
    cooldown = config["alerts"]["cooldown_minutes"]

    if db.was_alerted_recently(pipeline_name, check_type, cooldown):
        print(f"  [SUPPRESSED] {pipeline_name}/{check_type} — within cooldown window")
        return

    db.log_alert(pipeline_name, check_type, check_result["status"], check_result["message"])
    _send_email(pipeline_name, check_result, config)


def _send_email(pipeline_name, check_result, config):
    sender = os.getenv("ALERT_EMAIL_FROM")
    password = os.getenv("ALERT_EMAIL_PASSWORD")
    recipient = config["alerts"]["email_to"]

    severity = check_result["status"].upper()
    subject = f"[{severity}] {pipeline_name} — {check_result['check']} failed"
    body = (
        f"Pipeline:   {pipeline_name}\n"
        f"Check:      {check_result['check']}\n"
        f"Severity:   {severity}\n"
        f"Details:    {check_result['message']}\n"
        f"Time:       {_now().strftime('%Y-%m-%d %H:%M UTC')}\n\n"
        f"This alert will not repeat for {config['alerts']['cooldown_minutes']} minutes."
    )

    if not sender or not password:
        print(f"  [ALERT — no email configured] {subject}")
        return

    try:
        msg = MIMEMultipart()
        msg["From"] = sender
        msg["To"] = recipient
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain"))
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(sender, password)
            server.sendmail(sender, recipient, msg.as_string())
        print(f"  [EMAIL SENT] {subject}")
    except Exception as e:
        print(f"  [EMAIL ERROR] {e}")
