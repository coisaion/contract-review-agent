from __future__ import annotations

import smtplib
import logging
from email.message import EmailMessage

from app.config import Settings
from app.services.metrics import metrics


logger = logging.getLogger(__name__)


class EmailDeliveryError(RuntimeError):
    pass


class EmailService:
    def __init__(self, settings: Settings):
        self.settings = settings

    def send_password_reset(self, *, recipient: str, reset_url: str) -> None:
        if not self.settings.smtp_host or not self.settings.smtp_from:
            raise EmailDeliveryError("SMTP 尚未配置")
        message = EmailMessage()
        message["Subject"] = "契约镜密码重置"
        message["From"] = self.settings.smtp_from
        message["To"] = recipient
        message.set_content(
            "你收到了一条密码重置请求。\n\n"
            f"请在有效期内打开以下链接：\n{reset_url}\n\n"
            "如果这不是你的操作，请忽略此邮件。"
        )
        try:
            if self.settings.smtp_use_ssl:
                client = smtplib.SMTP_SSL(
                    self.settings.smtp_host,
                    self.settings.smtp_port,
                    timeout=self.settings.smtp_timeout_seconds,
                )
            else:
                client = smtplib.SMTP(
                    self.settings.smtp_host,
                    self.settings.smtp_port,
                    timeout=self.settings.smtp_timeout_seconds,
                )
            with client as smtp:
                smtp.ehlo()
                if self.settings.smtp_starttls and not self.settings.smtp_use_ssl:
                    smtp.starttls()
                    smtp.ehlo()
                if self.settings.smtp_username:
                    smtp.login(
                        self.settings.smtp_username,
                        self.settings.smtp_password,
                    )
                smtp.send_message(message)
        except (OSError, smtplib.SMTPException) as exc:
            raise EmailDeliveryError(f"密码重置邮件发送失败：{exc}") from exc


def deliver_password_reset_email(
    settings: Settings,
    *,
    recipient: str,
    reset_url: str,
) -> None:
    try:
        EmailService(settings).send_password_reset(
            recipient=recipient,
            reset_url=reset_url,
        )
    except EmailDeliveryError:
        metrics.increment(
            "contract_review_errors_total",
            {"component": "password_reset_email"},
        )
        logger.exception("Password reset email delivery failed")
