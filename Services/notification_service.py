from __future__ import annotations

import logging
import os
import smtplib
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Protocol

logger = logging.getLogger(__name__)


class EmailSender(Protocol):
    def send(self, to_email: str, subject: str, body: str) -> None: ...


@dataclass
class SmtpConfig:
    host: str = "smtp.gmail.com"
    port: int = 587
    username: str = "cesairekamga56@gmail.com"
    password: str = "spfz dseq cmxh ybik"
    sender: str = "cesairekamga56@gmail.com"
    use_tls: bool = True

    @classmethod
    def from_env(cls) -> SmtpConfig:
        default = cls()
        username = os.getenv("SMTP_USERNAME", default.username).strip()
        sender = os.getenv("SMTP_SENDER", "").strip() or username or default.sender
        return cls(
            host=os.getenv("SMTP_HOST", default.host).strip(),
            port=int(os.getenv("SMTP_PORT", str(default.port))),
            username=username,
            password=os.getenv("SMTP_PASSWORD", default.password).strip(),
            sender=sender,
            use_tls=os.getenv("SMTP_USE_TLS", "true").lower() in {"1", "true", "yes"},
        )


class LogEmailSender:
    """Fallback local : écrit chaque e-mail dans logs/emails.log."""

    def __init__(self, log_path: Path = Path("logs/emails.log")) -> None:
        self._log_path = log_path

    def send(self, to_email: str, subject: str, body: str) -> None:
        self._log_path.parent.mkdir(parents=True, exist_ok=True)
        entry = (
            f"\n{'=' * 72}\n"
            f"DATE : {datetime.now().isoformat(timespec='seconds')}\n"
            f"TO   : {to_email}\n"
            f"SUBJ : {subject}\n"
            f"{'-' * 72}\n"
            f"{body}\n"
        )
        with self._log_path.open("a", encoding="utf-8") as f:
            f.write(entry)


class SmtpEmailSender:
    def __init__(self, config: SmtpConfig, fallback: EmailSender | None = None) -> None:
        self._config = config
        self._fallback = fallback or LogEmailSender()

    def send(self, to_email: str, subject: str, body: str) -> None:
        if not self._config.host:
            logger.info(
                "SMTP_HOST non configuré : journalisation locale de l'e-mail vers %s",
                to_email,
            )
            self._fallback.send(to_email, subject, body)
            return

        msg = EmailMessage()
        msg["From"] = self._config.sender
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(body)

        with smtplib.SMTP(self._config.host, self._config.port, timeout=15) as server:
            if self._config.use_tls:
                server.starttls()
            if self._config.username and self._config.password:
                server.login(self._config.username, self._config.password)
            server.send_message(msg)


def _read(obj: Any, *keys: str) -> str:
    if obj is None:
        return ""
    target = obj["_obj"] if isinstance(obj, dict) and "_obj" in obj else obj
    for k in keys:
        val = target.get(k) if isinstance(target, dict) else getattr(target, k, None)
        if val is None:
            continue
        if hasattr(val, "value") and not isinstance(val, (str, bytes, dict, list)):
            val = val.value
        if hasattr(val, "isoformat"):
            return val.isoformat()[:10]
        s = str(val).strip()
        if s:
            return s
    return ""


class NotificationService:
    """Envoie les notifications liées aux réservations."""

    def __init__(
        self,
        sender: EmailSender | None = None,
        membre_source: Any = None,
        objet_source: Any = None,
    ) -> None:
        self._sender = sender or SmtpEmailSender(SmtpConfig.from_env())
        self._membre_source = membre_source
        self._objet_source = objet_source

    def _resolve_membre(self, id_membre: str) -> tuple[str, str]:
        if not self._membre_source:
            return id_membre, ""
        for method in ("list_membres", "lister_membres", "lister", "list_all"):
            fn = getattr(self._membre_source, method, None)
            if not callable(fn):
                continue
            try:
                for m in fn() or []:
                    mid = _read(m, "id_membre", "matricule", "id").lower()
                    if mid == id_membre.strip().lower():
                        nom = f"{_read(m, 'prenom')} {_read(m, 'nom')}".strip() or id_membre
                        email = _read(m, "email", "courriel", "mail")
                        return nom, email
            except Exception:
                continue
        return id_membre, ""

    def _resolve_objet_labels(self, ids_objets: list[str]) -> list[str]:
        noms: dict[str, str] = {}
        if self._objet_source:
            for method in ("list_objets", "liste_objets", "lister", "list_all"):
                fn = getattr(self._objet_source, method, None)
                if not callable(fn):
                    continue
                try:
                    for o in fn() or []:
                        oid = _read(o, "id_objet", "id").upper()
                        nom = _read(o, "nom", "titre", "libelle")
                        if oid and nom:
                            noms[oid] = nom
                    break
                except Exception:
                    continue
        return [
            noms.get(oid.strip().upper()) or oid.strip()
            for oid in ids_objets
            if str(oid).strip()
        ]

    def envoyer_confirmation_reservation(self, reservation: Any) -> tuple[bool, str]:
        rid = _read(reservation, "id_reservation", "id") or "—"
        raw_membre = (
            reservation.get("id_membre")
            if isinstance(reservation, dict)
            else getattr(reservation, "id_membre", None)
        )
        id_membre = (
            _read(raw_membre, "id_membre", "matricule", "id")
            if raw_membre is not None and not isinstance(raw_membre, (str, bytes))
            else _read(reservation, "id_membre", "membre_id")
        )
        nom_membre, email_membre = self._resolve_membre(id_membre)

        raw_ids = (
            reservation.get("ids_objets")
            if isinstance(reservation, dict)
            else getattr(reservation, "ids_objets", None)
        )
        ids_objets = [
            (_read(x, "id_objet", "id") if not isinstance(x, (str, bytes)) else str(x)).strip()
            for x in (raw_ids or [])
            if x is not None and str(x).strip()
        ]
        objets_fmt = ", ".join(self._resolve_objet_labels(ids_objets)) or "—"

        date_retrait = _read(reservation, "date_prevu_emprunt") or "—"
        heure_debut = _read(reservation, "heure_debut")[:5]
        heure_fin = _read(reservation, "heure_fin")[:5]
        permanence = f"{heure_debut} - {heure_fin}" if heure_debut and heure_fin else "—"
        retour_prevu = _read(reservation, "date_prevu_retour") or "—"

        if not email_membre:
            return False, f"Aucun e-mail trouvé pour le membre {nom_membre} ({id_membre})."

        subject = f"Confirmation de réservation {rid} — Bibliothèque d'objets"
        body = (
            f"Bonjour {nom_membre},\n\n"
            f"Votre réservation {rid} est bien confirmée.\n"
            f"- Objets : {objets_fmt}\n"
            f"- Date de retrait prévue : {date_retrait}\n"
            f"- Permanence : {permanence}\n"
            f"- Retour prévu : {retour_prevu}\n\n"
            f"Merci de présenter votre carte ou identifiant membre lors du retrait."
        )
        self._sender.send(email_membre, subject, body)
        return True, f"E-mail de confirmation envoyé à {email_membre}."