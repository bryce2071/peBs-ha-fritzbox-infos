"""Meldungen verschicken: Home-Assistant-App (mit Knöpfen), WhatsApp (WhatsApp Bridge) und E-Mail (SMTP mit dem
Konto einer IMAP-Integration). Jede Funktion gibt "" bei Erfolg oder einen kurzen Fehlertext zurück."""

from __future__ import annotations

import asyncio
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
import logging
import smtplib
import ssl
from typing import Any

from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)
ZEITLIMIT = 30


async def app(hass: HomeAssistant, dienst: str, titel: str, text: str, daten: dict[str, Any]) -> str:
    if not hass.services.has_service("notify", dienst):
        return f"notify.{dienst} gibt es nicht (App abgemeldet?)."
    try:
        async with asyncio.timeout(ZEITLIMIT):
            await hass.services.async_call("notify", dienst, {"title": titel, "message": text, "data": daten},
                                           blocking=True)
    except Exception as err:  # noqa: BLE001
        return f"{type(err).__name__}: {str(err)[:150]}"
    return ""


async def app_entfernen(hass: HomeAssistant, dienst: str, tag: str) -> None:
    if not hass.services.has_service("notify", dienst):
        return
    try:
        async with asyncio.timeout(ZEITLIMIT):
            await hass.services.async_call("notify", dienst, {"message": "clear_notification", "data": {"tag": tag}},
                                           blocking=True)
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Meldung %s auf %s nicht entfernt: %s", tag, dienst, err)


def whatsapp_weg(hass: HomeAssistant) -> str:
    """Welcher Dienst schickt WhatsApp? "wa_bridge", "notify" oder ""."""
    if hass.services.has_service("wa_bridge", "send_message"):
        return "wa_bridge"
    if hass.services.has_service("notify", "whatsapp"):
        return "notify"
    return ""


async def whatsapp(hass: HomeAssistant, nummer: str, text: str) -> str:
    weg = whatsapp_weg(hass)
    if not weg:
        return "Keine WhatsApp-Integration (WhatsApp Bridge) eingerichtet."
    try:
        async with asyncio.timeout(ZEITLIMIT):
            if weg == "wa_bridge":
                await hass.services.async_call("wa_bridge", "send_message", {"number": nummer, "message": text},
                                               blocking=True)
            else:
                await hass.services.async_call("notify", "whatsapp", {"message": text, "target": [nummer]},
                                               blocking=True)
    except Exception as err:  # noqa: BLE001
        return f"{type(err).__name__}: {str(err)[:150]}"
    return ""


def smtp_zugang(daten: dict[str, Any]) -> dict[str, Any] | None:
    """SMTP-Zugang aus den Daten einer IMAP-Integration ableiten (imap.gmail.com → smtp.gmail.com)."""
    server = str(daten.get("server") or "").strip()
    benutzer = str(daten.get("username") or "").strip()
    kennwort = str(daten.get("password") or "")
    if not server or not benutzer or not kennwort:
        return None
    if server.lower().startswith("imap."):
        smtp = "smtp." + server[5:]
    elif server.lower() in ("outlook.office365.com",):
        smtp = "smtp.office365.com"
    else:
        smtp = server
    absender = benutzer if "@" in benutzer else ""
    return {"server": smtp, "benutzer": benutzer, "kennwort": kennwort, "absender": absender}


def mail_senden(zugang: dict[str, Any], an: str, betreff: str, text: str, absender_name: str) -> str:
    """Blockierend (im Executor): erst SSL auf 465, dann STARTTLS auf 587."""
    nachricht = EmailMessage()
    absender = zugang.get("absender") or zugang["benutzer"]
    nachricht["From"] = formataddr((absender_name, absender))
    nachricht["To"] = an
    nachricht["Subject"] = betreff
    nachricht["Message-ID"] = make_msgid(domain=absender.split("@")[-1] if "@" in absender else None)
    nachricht.set_content(text)
    kontext = ssl.create_default_context()
    letzter = ""
    for art, port in (("ssl", 465), ("starttls", 587)):
        try:
            if art == "ssl":
                with smtplib.SMTP_SSL(zugang["server"], port, timeout=ZEITLIMIT, context=kontext) as s:
                    s.login(zugang["benutzer"], zugang["kennwort"])
                    s.send_message(nachricht)
            else:
                with smtplib.SMTP(zugang["server"], port, timeout=ZEITLIMIT) as s:
                    s.starttls(context=kontext)
                    s.login(zugang["benutzer"], zugang["kennwort"])
                    s.send_message(nachricht)
            return ""
        except smtplib.SMTPAuthenticationError:
            return "Anmeldung am Mailserver abgelehnt (App-Passwort der IMAP-Integration prüfen)."
        except (OSError, smtplib.SMTPException) as err:
            letzter = f"{type(err).__name__}: {str(err)[:120]}"
    return letzter or "E-Mail nicht verschickt."
