import asyncio
import logging
import smtplib
from email.message import EmailMessage
from typing import Literal

from app.core.config import settings

logger = logging.getLogger(__name__)

DeliveryMode = Literal["smtp", "log"]


def build_password_reset_message(
    to_email: str,
    reset_url: str,
    expires_minutes: int,
) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = "Reset your ShopAI password"
    message["From"] = settings.smtp_from_email
    message["To"] = to_email

    plain = (
        "Reset your ShopAI password\n\n"
        "We received a request to reset the password for your ShopAI account.\n"
        f"Open the link below within the next {expires_minutes} minutes:\n\n"
        f"{reset_url}\n\n"
        "If you did not request a password reset, you can safely ignore this email."
    )
    html = (
        "<!doctype html><html><body style='font-family:-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif;"
        "background:#F6F6F7;padding:32px;color:#111111;'>"
        "<div style='max-width:480px;margin:0 auto;background:#FFFFFF;border-radius:18px;"
        "padding:32px;border:1px solid #E5E5EA;'>"
        "<h2 style='margin:0 0 8px;font-size:22px;letter-spacing:-0.4px;'>ShopAI&reg;</h2>"
        "<p style='margin:0 0 18px;color:#6E6E73;font-size:15px;line-height:1.5;'>"
        "We received a request to reset your password. Use the button below within the next "
        f"<strong>{expires_minutes} minutes</strong>.</p>"
        f"<a href='{reset_url}' style='display:inline-block;background:#111111;color:#FFFFFF;"
        "text-decoration:none;font-weight:600;padding:13px 22px;border-radius:12px;font-size:15px;'>"
        "Reset password</a>"
        "<p style='margin:22px 0 0;color:#9A9AA0;font-size:12px;line-height:1.5;'>"
        "If you did not request this, you can safely ignore this email.</p>"
        "</div></body></html>"
    )

    message.set_content(plain)
    message.add_alternative(html, subtype="html")
    return message


def build_password_reset_otp_message(
    to_email: str,
    otp: str,
    expires_minutes: int,
) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = "Your ShopAI password reset code"
    message["From"] = settings.smtp_from_email
    message["To"] = to_email

    plain = (
        "Reset your ShopAI password\n\n"
        f"Your one-time password reset code is: {otp}\n\n"
        f"It expires in {expires_minutes} minutes and can be used once.\n"
        "Never share this code with anyone. ShopAI staff will never ask for it.\n"
        "If you did not request a password reset, you can safely ignore this email."
    )
    html = (
        "<!doctype html><html><body style='font-family:-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif;"
        "background:#F6F6F7;padding:32px;color:#111111;'>"
        "<div style='max-width:480px;margin:0 auto;background:#FFFFFF;border-radius:18px;"
        "padding:32px;border:1px solid #E5E5EA;'>"
        "<h2 style='margin:0 0 8px;font-size:22px;letter-spacing:-0.4px;'>ShopAI&reg;</h2>"
        "<p style='margin:0 0 18px;color:#6E6E73;font-size:15px;line-height:1.5;'>"
        "Use this one-time code to reset your password. It expires in the next "
        f"<strong>{expires_minutes} minutes</strong> and can be used once.</p>"
        f"<div style='font-size:30px;font-weight:700;letter-spacing:8px;padding:14px 18px;"
        "border-radius:12px;background:#F6F6F7;text-align:center;'>"
        f"{otp}</div>"
        "<p style='margin:22px 0 0;color:#9A9AA0;font-size:12px;line-height:1.5;'>"
        "Never share this code with anyone. ShopAI staff will never ask for it. "
        "If you did not request this, you can safely ignore this email.</p>"
        "</div></body></html>"
    )

    message.set_content(plain)
    message.add_alternative(html, subtype="html")
    return message


def _send_via_smtp(message: EmailMessage) -> None:
    assert settings.smtp_host is not None
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as client:
        if settings.smtp_use_tls:
            client.starttls()
        if settings.smtp_user and settings.smtp_password:
            client.login(settings.smtp_user, settings.smtp_password)
        client.send_message(message)


class EmailService:
    async def send_password_reset_email(
        self,
        to_email: str,
        reset_url: str,
        expires_minutes: int,
    ) -> DeliveryMode:
        message = build_password_reset_message(
            to_email=to_email,
            reset_url=reset_url,
            expires_minutes=expires_minutes,
        )

        if settings.smtp_host:
            await asyncio.to_thread(_send_via_smtp, message)
            logger.info("Sent password reset email via SMTP to %s", to_email)
            return "smtp"

        logger.info(
            "Password reset email (dev log mode — set SMTP_HOST to deliver via SMTP)\n"
            "  To: %s\n  Expires: %s min\n  Reset URL: %s",
            to_email,
            expires_minutes,
            reset_url,
        )
        return "log"

    async def send_password_reset_otp_email(
        self,
        to_email: str,
        otp: str,
        expires_minutes: int,
    ) -> DeliveryMode:
        message = build_password_reset_otp_message(
            to_email=to_email,
            otp=otp,
            expires_minutes=expires_minutes,
        )

        if settings.smtp_host:
            await asyncio.to_thread(_send_via_smtp, message)
            logger.info("Sent password reset OTP email via SMTP to %s", to_email)
            return "smtp"

        # Never log the OTP itself. Use WARNING so operators see skipped
        # delivery under the backend container's default WARNING log level.
        logger.warning(
            "Password reset OTP email not sent: SMTP_HOST is not configured "
            "(dev log mode; expires in %s min)",
            expires_minutes,
        )
        return "log"
