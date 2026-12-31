from __future__ import annotations

import unittest
from dataclasses import dataclass
from datetime import date, time
from typing import Any

from Services.notification_service import NotificationService


@dataclass
class _FakeMembre:
    id_membre: str
    prenom: str
    nom: str
    email: str


@dataclass
class _FakeObjet:
    id_objet: str
    nom: str


@dataclass
class _FakeReservation:
    id_reservation: str
    id_membre: Any
    ids_objets: list[Any]
    date_prevu_emprunt: date
    date_prevu_retour: date
    heure_debut: time
    heure_fin: time


class _FakeMembreSource:
    def __init__(self, membres: list[_FakeMembre]) -> None:
        self._membres = membres

    def lister(self) -> list[_FakeMembre]:
        return self._membres


class _FakeObjetSource:
    def __init__(self, objets: list[_FakeObjet]) -> None:
        self._objets = objets

    def lister(self) -> list[_FakeObjet]:
        return self._objets


class _RecordingSender:
    def __init__(self) -> None:
        self.messages: list[tuple[str, str, str]] = []

    def send(self, to_email: str, subject: str, body: str) -> None:
        self.messages.append((to_email, subject, body))


class TestNotificationService(unittest.TestCase):
    def test_envoyer_confirmation_reservation_membre_valide(self) -> None:
        sender = _RecordingSender()
        service = NotificationService(
            sender=sender,
            membre_source=_FakeMembreSource(
                [_FakeMembre("MEM-001", "Alice", "Martin", "alice@example.org")]
            ),
            objet_source=_FakeObjetSource(
                [_FakeObjet("OBJ-0001", "Perceuse sans fil")]
            ),
        )
        reservation = _FakeReservation(
            id_reservation="RES-0042",
            id_membre="MEM-001",
            ids_objets=["OBJ-0001"],
            date_prevu_emprunt=date(2026, 12, 31),
            date_prevu_retour=date(2027, 1, 7),
            heure_debut=time(9, 0),
            heure_fin=time(12, 30),
        )

        ok, message = service.envoyer_confirmation_reservation(reservation)

        self.assertTrue(ok)
        self.assertIn("alice@example.org", message)
        self.assertEqual(len(sender.messages), 1)

        to_email, subject, body = sender.messages[0]
        self.assertEqual(to_email, "alice@example.org")
        self.assertIn("RES-0042", subject)
        self.assertIn("Alice Martin", body)
        self.assertIn("Perceuse sans fil", body)
        self.assertIn("09:00 - 12:30", body)
        self.assertIn("2026-12-31", body)
        self.assertIn("2027-01-07", body)

    def test_envoyer_confirmation_reservation_membre_sans_email(self) -> None:
        sender = _RecordingSender()
        service = NotificationService(
            sender=sender,
            membre_source=_FakeMembreSource(
                [_FakeMembre("MEM-002", "Bob", "Dupont", "")]
            ),
            objet_source=_FakeObjetSource(
                [_FakeObjet("OBJ-0002", "Tondeuse")]
            ),
        )
        reservation = _FakeReservation(
            id_reservation="RES-0043",
            id_membre="MEM-002",
            ids_objets=["OBJ-0002"],
            date_prevu_emprunt=date(2026, 12, 31),
            date_prevu_retour=date(2027, 1, 4),
            heure_debut=time(14, 0),
            heure_fin=time(16, 0),
        )

        ok, message = service.envoyer_confirmation_reservation(reservation)

        self.assertFalse(ok)
        self.assertIn("MEM-002", message)
        self.assertEqual(sender.messages, [])

    def test_envoyer_confirmation_reservation_membre_objet_imbrique_sans_source(self) -> None:
        sender = _RecordingSender()
        service = NotificationService(sender=sender)
        membre = _FakeMembre("MEM-003", "Claire", "Leroy", "claire@example.org")
        reservation = _FakeReservation(
            id_reservation="RES-0044",
            id_membre=membre,
            ids_objets=["OBJ-0003"],
            date_prevu_emprunt=date(2026, 12, 31),
            date_prevu_retour=date(2027, 1, 5),
            heure_debut=time(10, 0),
            heure_fin=time(11, 0),
        )

        ok, message = service.envoyer_confirmation_reservation(reservation)

        self.assertFalse(ok)
        self.assertIn("MEM-003", message)
        self.assertEqual(sender.messages, [])

    def test_envoyer_confirmation_reservation_membre_objet_imbrique_avec_source(self) -> None:
        sender = _RecordingSender()
        membre = _FakeMembre("MEM-003", "Claire", "Leroy", "claire@example.org")
        service = NotificationService(
            sender=sender,
            membre_source=_FakeMembreSource([membre]),
            objet_source=_FakeObjetSource([_FakeObjet("OBJ-0003", "Scie sauteuse")]),
        )
        reservation = _FakeReservation(
            id_reservation="RES-0044",
            id_membre=membre,
            ids_objets=["OBJ-0003"],
            date_prevu_emprunt=date(2026, 12, 31),
            date_prevu_retour=date(2027, 1, 5),
            heure_debut=time(10, 0),
            heure_fin=time(11, 0),
        )

        ok, _ = service.envoyer_confirmation_reservation(reservation)

        self.assertTrue(ok)
        self.assertEqual(len(sender.messages), 1)
        self.assertEqual(sender.messages[0][0], "claire@example.org")
        self.assertIn("Claire Leroy", sender.messages[0][2])
        self.assertIn("Scie sauteuse", sender.messages[0][2])

