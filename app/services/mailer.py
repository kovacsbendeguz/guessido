from __future__ import annotations

import json
import logging
import urllib.request

logger = logging.getLogger(__name__)


def send_email(config: dict, to_email: str, subject: str, body_text: str) -> bool:
    provider = config.get("MAIL_PROVIDER", "console")
    if provider == "resend" and config.get("RESEND_API_KEY"):
        payload = json.dumps(
            {
                "from": config["MAIL_FROM"],
                "to": [to_email],
                "subject": subject,
                "text": body_text,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            "https://api.resend.com/emails",
            data=payload,
            headers={
                "Authorization": f"Bearer {config['RESEND_API_KEY']}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return 200 <= resp.status < 300
        except Exception as exc:
            logger.error("Resend email error: %s", exc)
            return False

    # Default dev/console mailer
    logger.warning("[DEV MAIL] To: %s | Subject: %s\n%s", to_email, subject, body_text)
    return True
