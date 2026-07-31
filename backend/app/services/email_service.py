"""Email / notification service abstraction for user invitations."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime

logger = logging.getLogger("bosla.email")


@dataclass
class SentEmailMessage:
    to_email: str
    subject: str
    body_text: str
    body_html: str
    sent_at: datetime


class BaseEmailProvider(ABC):
    @abstractmethod
    def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        body_text: str,
        body_html: str,
    ) -> bool:
        """Send an email message. Returns True on success, False on failure."""
        pass


class ConsoleEmailProvider(BaseEmailProvider):
    """Local / testing provider storing sent messages in memory without leaking raw secrets to stdout."""

    def __init__(self) -> None:
        self.sent_messages: list[SentEmailMessage] = []

    def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        body_text: str,
        body_html: str,
    ) -> bool:
        msg = SentEmailMessage(
            to_email=to_email,
            subject=subject,
            body_text=body_text,
            body_html=body_html,
            sent_at=datetime.now(),
        )
        self.sent_messages.append(msg)
        logger.info(f"Notification queued for {to_email} (subject: {subject})")
        return True


class ProductionEmailProvider(BaseEmailProvider):
    """Production provider placeholder. Real SMTP/API sending disabled by default."""

    def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        body_text: str,
        body_html: str,
    ) -> bool:
        logger.warning(
            f"Production email sending is disabled for environment. Target: {to_email}"
        )
        return True


# Default instance used across the app (captures messages during unit tests)
email_provider: BaseEmailProvider = ConsoleEmailProvider()


def build_invitation_email(
    *,
    to_name: str,
    org_name: str,
    sender_name: str | None,
    activation_link: str,
    expires_at_str: str,
    locale: str = "ar",
) -> tuple[str, str, str]:
    """Generate localized subject, plain text body, and HTML body."""
    is_ar = locale.startswith("ar")
    sender_str = f" بواسطة {sender_name}" if (is_ar and sender_name) else (f" by {sender_name}" if sender_name else "")

    if is_ar:
        subject = f"دعوة للانضمام إلى منصة بوصلة - {org_name}"
        body_text = (
            f"مرحبًا {to_name}،\n\n"
            f"تمت دعوتك{sender_str} للانضمام إلى منظمة \"{org_name}\" على منصة بوصلة (Bosla).\n\n"
            f"يرجى تفعيل حسابك وتعيين كلمة المرور الخاصة بك عن طريق زيارة الرابط التالي:\n"
            f"{activation_link}\n\n"
            f"تنتهي صلاحية هذا الرابط في: {expires_at_str}\n\n"
            f"إذا لم تكن تتوقع هذه الدعوة، يمكنك تجاهل هذا البريد تمامًا.\n"
        )
        body_html = (
            f"<div dir='rtl' style='font-family: Arial, sans-serif; padding: 20px; line-height: 1.6; color: #1e293b;'>"
            f"<h2 style='color: #2563eb;'>مرحبًا {to_name}،</h2>"
            f"<p>تمت دعوتك{sender_str} للانضمام إلى منظمة <strong>{org_name}</strong> على منصة بوصلة (Bosla).</p>"
            f"<p>اضغط على الزر أدناه لتفعيل حسابك وتعيين كلمة المرور:</p>"
            f"<p style='margin: 25px 0;'>"
            f"<a href='{activation_link}' style='background-color: #2563eb; color: #ffffff; padding: 12px 24px; text-decoration: none; border-radius: 6px; font-weight: bold; display: inline-block;'>تفعيل الحساب</a>"
            f"</p>"
            f"<p style='font-size: 14px; color: #64748b;'>تنتهي صلاحية الرابط في: <strong>{expires_at_str}</strong></p>"
            f"<hr style='border: none; border-top: 1px solid #e2e8f0; margin: 20px 0;' />"
            f"<p style='font-size: 12px; color: #94a3b8;'>إذا لم تطلب هذه الدعوة، يرجى تجاهل هذا البريد.</p>"
            f"</div>"
        )
    else:
        subject = f"Invitation to join Bosla - {org_name}"
        body_text = (
            f"Hello {to_name},\n\n"
            f"You have been invited{sender_str} to join \"{org_name}\" on Bosla.\n\n"
            f"Please activate your account and set your password by visiting:\n"
            f"{activation_link}\n\n"
            f"This link expires at: {expires_at_str}\n\n"
            f"If you did not request this invitation, you may ignore this email.\n"
        )
        body_html = (
            f"<div style='font-family: Arial, sans-serif; padding: 20px; line-height: 1.6; color: #1e293b;'>"
            f"<h2 style='color: #2563eb;'>Hello {to_name},</h2>"
            f"<p>You have been invited{sender_str} to join <strong>{org_name}</strong> on Bosla.</p>"
            f"<p>Click the button below to activate your account and set your password:</p>"
            f"<p style='margin: 25px 0;'>"
            f"<a href='{activation_link}' style='background-color: #2563eb; color: #ffffff; padding: 12px 24px; text-decoration: none; border-radius: 6px; font-weight: bold; display: inline-block;'>Activate Account</a>"
            f"</p>"
            f"<p style='font-size: 14px; color: #64748b;'>Link expires at: <strong>{expires_at_str}</strong></p>"
            f"<hr style='border: none; border-top: 1px solid #e2e8f0; margin: 20px 0;' />"
            f"<p style='font-size: 12px; color: #94a3b8;'>If you did not request this, please ignore this message.</p>"
            f"</div>"
        )

    return subject, body_text, body_html
