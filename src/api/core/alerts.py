# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Sistema de alertas enriquecidas para Telegram y SMTP con fallback a logs JSON."""
import os
import requests
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timezone
from enum import Enum
import structlog

logger = structlog.get_logger("api.alerts")


class AlertSeverity(str, Enum):
    CRITICAL = "critical"
    WARNING = "warning"
    INFO = "info"


class AlertSender:
    def __init__(self):
        self.telegram_token = os.getenv("TELEGRAM_BOT_TOKEN")
        self.telegram_chat_id = os.getenv("TELEGRAM_CHAT_ID")
        self.smtp_host = os.getenv("ALERT_SMTP_HOST")
        self.smtp_port = int(os.getenv("ALERT_SMTP_PORT", "587"))
        self.smtp_user = os.getenv("ALERT_SMTP_USER")
        self.smtp_password = os.getenv("ALERT_SMTP_PASSWORD")
        self.alert_recipients = os.getenv("ALERT_RECIPIENTS", "").split(",")
    
    def send_alert(
        self,
        severity: AlertSeverity,
        title: str,
        message: str,
        context: dict = None,
        action_suggested: str = ""
    ):
        """Envía alerta por todos los canales configurados (ó fallback a logs estructurados)."""
        context = context or {}
        timestamp = datetime.now(timezone.utc).isoformat()
        
        # Si no hay canales reales configurados, hacer fallback a logs estructurados
        if not self.telegram_token and not self.smtp_host:
            logger.warning(
                "alert_sent_to_logs",
                severity=severity.value,
                title=title,
                message=message,
                context=context,
                action_suggested=action_suggested,
                delivery_channel="logs_only",
                timestamp=timestamp
            )
            return
        
        # Loggear localmente de todos modos
        logger.warning(
            "alert_triggered",
            severity=severity.value,
            title=title,
            timestamp=timestamp,
            **context
        )
        
        alert_data = {
            "severity": severity.value,
            "title": title,
            "message": message,
            "context": context,
            "action_suggested": action_suggested,
            "timestamp": timestamp,
            "version": "9.5.0"
        }
        
        # Telegram
        if self.telegram_token and self.telegram_chat_id:
            try:
                self._send_telegram(alert_data)
            except Exception as e:
                logger.error("telegram_alert_failed", error=str(e))
        
        # SMTP Email
        if self.smtp_host and self.alert_recipients and self.alert_recipients[0]:
            try:
                self._send_email(alert_data)
            except Exception as e:
                logger.error("email_alert_failed", error=str(e))
                
    def _send_telegram(self, alert_data: dict):
        """Envía alerta con formato Markdown a Telegram."""
        severity_emoji = {
            "critical": "🔴",
            "warning": "🟡",
            "info": "🔵"
        }
        emoji = severity_emoji.get(alert_data["severity"], "⚪")
        
        text = f"{emoji} *Aquality Alert*\n\n"
        text += f"*Severity:* `{alert_data['severity'].upper()}`\n"
        text += f"*Title:* {alert_data['title']}\n\n"
        text += f"{alert_data['message']}\n\n"
        
        if alert_data["context"]:
            text += "*Context:*\n"
            for k, v in alert_data["context"].items():
                text += f"• {k}: `{v}`\n"
            text += "\n"
            
        if alert_data["action_suggested"]:
            text += f"*Suggested Action:* {alert_data['action_suggested']}\n"
            
        text += f"\n_Time: {alert_data['timestamp']}_"
        
        url = f"https://api.telegram.org/bot{self.telegram_token}/sendMessage"
        response = requests.post(url, json={
            "chat_id": self.telegram_chat_id,
            "text": text,
            "parse_mode": "Markdown"
        }, timeout=10)
        response.raise_for_status()
        
    def _send_email(self, alert_data: dict):
        """Envía alerta por correo SMTP."""
        msg = MIMEMultipart()
        msg["From"] = self.smtp_user
        msg["To"] = ", ".join(self.alert_recipients)
        msg["Subject"] = f"[Aquality {alert_data['severity'].upper()}] {alert_data['title']}"
        
        body = f"Aquality Alert\n\n"
        body += f"Severity: {alert_data['severity'].upper()}\n"
        body += f"Title: {alert_data['title']}\n\n"
        body += f"{alert_data['message']}\n\n"
        
        if alert_data["context"]:
            body += "Context:\n"
            for k, v in alert_data["context"].items():
                body += f"  - {k}: {v}\n"
            body += "\n"
            
        if alert_data["action_suggested"]:
            body += f"Action Suggested: {alert_data['action_suggested']}\n"
            
        body += f"\nTimestamp: {alert_data['timestamp']}\n"
        body += f"Version: {alert_data['version']}\n"
        
        msg.attach(MIMEText(body, "plain"))
        
        with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
            server.starttls()
            server.login(self.smtp_user, self.smtp_password)
            server.send_message(msg)


# Instancia global
alert_sender = AlertSender()
