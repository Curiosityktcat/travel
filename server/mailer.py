"""只负责发送账号验证邮件；业务层决定发送失败后的用户提示。"""

from __future__ import annotations

import logging
import os
import smtplib
from email.message import EmailMessage


LOGGER = logging.getLogger(__name__)


def send_verification_email(recipient: str, verification_url: str) -> bool:
    """通过 SMTP SSL 发验证信，配置缺失时保留可排障链接但绝不伪造成功。"""
    host = os.environ.get("SMTP_HOST", "")
    port_text = os.environ.get("SMTP_PORT", "465")
    username = os.environ.get("SMTP_USER", "")
    password = os.environ.get("SMTP_PASS", "")
    sender = os.environ.get("SMTP_FROM", "")
    if not all((host, username, password, sender)):
        # 测试机没有生产配置；把链接记到服务端日志，既能排障，也不会绕过邮箱验证。
        LOGGER.error("SMTP 配置不完整，验证邮件未发送：%s", verification_url)
        return False
    try:
        port = int(port_text)
    except ValueError:
        LOGGER.error("SMTP_PORT 不是有效整数，验证邮件未发送：%s", verification_url)
        return False

    message = EmailMessage()
    message["Subject"] = "验证你的旅行站账号"
    message["From"] = sender
    message["To"] = recipient
    message.set_content(f"请在 24 小时内打开下面的链接完成邮箱验证：\n\n{verification_url}\n")
    try:
        # 阿里云邮件推送要求 465/SSL，STARTTLS 会在握手阶段失败。
        with smtplib.SMTP_SSL(host, port, timeout=10) as client:
            client.login(username, password)
            client.send_message(message)
        return True
    except (OSError, smtplib.SMTPException):
        LOGGER.exception("验证邮件发送失败：%s", verification_url)
        return False
