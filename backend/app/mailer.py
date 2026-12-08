"""Send email over SMTP (Python standard library only)."""

import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from .config import settings

log = logging.getLogger("fleetshield.email")


class EmailError(Exception):
    """Sending failed. The message is safe to show to users (no passwords in it)."""


def send_email(to: list[str], subject: str, text: str, html: str | None = None) -> None:
    if not settings.smtp_configured:
        raise EmailError("Email isn't set up. Add the SMTP settings to backend/.env.")
    sender = settings.smtp_from or formataddr(("FleetShield", settings.smtp_user))

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = ", ".join(to)
    msg["Message-ID"] = make_msgid(domain=sender.rsplit("@", 1)[-1].strip(" >") or None)
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")

    security = settings.smtp_security.lower()
    try:
        if security == "ssl":
            server = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=30,
                                      context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30)
        with server:
            if security == "starttls":
                server.starttls(context=ssl.create_default_context())
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
    except smtplib.SMTPAuthenticationError as exc:
        raise EmailError("The email server rejected the SMTP username or password.") from exc
    except smtplib.SMTPRecipientsRefused as exc:
        raise EmailError("The email server refused the recipient address(es).") from exc
    except (smtplib.SMTPException, OSError) as exc:
        raise EmailError(f"Couldn't send email ({type(exc).__name__}). Check the SMTP settings.") from exc
    log.info("Email sent to %d recipient(s): %s", len(to), subject)
