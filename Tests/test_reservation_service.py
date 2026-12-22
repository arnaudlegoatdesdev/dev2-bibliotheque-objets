import unittest
from datetime import date, datetime, time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from Exceptions.application_exceptions import ValidationException
from Models.Abonnement import Abonnement
from Models.Objet import Objet
from Repositories.reservation_repository import ReservationRepository
from Services.reservation_service import ReservationService


class TestReservationService(unittest.TestCase):
    def setUp(self):
        dossier = TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        reservations = ReservationRepository(Path(dossier.name) / "reservation.json")

        objets = Mock()
        objets.get_by_id.return_value = Objet(1, "Tonnelle", "Grande", "BEN1", 10, 1)

        emprunts = Mock()
        emprunts.lister.return_value = []

        membres = Mock()
        membres.get_by_id.return_value.id_membre = "M1"

        auth = Mock()
        auth.get_authenticated_user.return_value.matricule = "BEN1"

        abonnements = Mock()
        abonnements.list_by_membre.return_value = [
            Abonnement("A1", date(2026, 6, 1), date(2027, 6, 1), "BEN1", "M1", "F1")
        ]

        self.service = ReservationService(
            reservation_repo=reservations, emprunt_repo=emprunts,
            objet_repo=objets, membre_repo=membres,
            abonnement_repo=abonnements, auth_service=auth,
            types_fete={10}, maintenant=lambda: datetime(2026, 10, 9, 10),
        )

    def reserver(self, jour):
        return self.service.creer_reservation("M1", 1, "session", jour, time(9), time(12))

    def test_retour_mercredi(self):
        reservation = self.reserver(date(2027, 1, 9))
        self.assertEqual(reservation.date_prevu_retour, date(2027, 1, 13))

    def test_plus_de_trois_mois(self):
        with self.assertRaisesRegex(ValidationException, "trois mois"):
            self.reserver(date(2027, 1, 16))

    def test_double_reservation(self):
        self.reserver(date(2027, 1, 9))

        with self.assertRaisesRegex(ValidationException, "déjà réservé"):
            self.reserver(date(2027, 1, 9))