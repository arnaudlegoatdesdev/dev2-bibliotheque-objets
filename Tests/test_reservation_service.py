import unittest
from datetime import date, datetime, time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from Enums.StatutReservation import StatutReservation
from Exceptions.application_exceptions import ValidationException
from Models.Abonnement import Abonnement
from Models.Emprunt import Emprunt
from Models.Objet import Objet
from Repositories.emprunt_repository import EmpruntRepository
from Repositories.reservation_repository import ReservationRepository
from Services.reservation_service import ReservationService


class TestReservationService(unittest.TestCase):
    def setUp(self):
        dossier = TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        reservations = ReservationRepository(Path(dossier.name) / "reservation.json")

        objets = Mock()
        objets.get_by_id.return_value = Objet(1, "Tonnelle", "Grande", "BEN1", 10, 1)

        self.emprunts = EmpruntRepository(Path(dossier.name) / "emprunts.json")

        membres = Mock()
        membres.get_by_id.return_value.id_membre = "M1"

        auth = Mock()
        auth.get_authenticated_user.return_value.matricule = "BEN1"

        abonnements = Mock()
        abonnements.list_by_membre.return_value = [Abonnement("A1", date(2026, 6, 1), date(2027, 6, 1), "BEN1", "M1", "F1")]

        self.instant = datetime(2026, 10, 9, 10)
        self.service = ReservationService(reservation_repo=reservations, emprunt_repo=self.emprunts, objet_repo=objets, membre_repo=membres, abonnement_repo=abonnements, auth_service=auth, types_fete={10}, maintenant=lambda: self.instant)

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

    def test_modifier_reservation(self):
        r = self.reserver(date(2027, 1, 2))
        self.service.modifier_reservation(r.id_reservation, "session", retrait=date(2027, 1, 9), heure_debut=time(10), heure_fin=time(13))

        modifiee = self.service.consulter(r.id_reservation)
        self.assertEqual(modifiee.date_prevu_retour, date(2027, 1, 13))
        self.assertEqual(len(self.service.lister()), 1)

    def test_annuler_reservation(self):
        r = self.reserver(date(2027, 1, 9))
        self.service.annuler_reservation(r.id_reservation, "session")
        self.reserver(date(2027, 1, 9))

        self.assertIn("Annulée", self.service.liste_imprimable())
        self.assertEqual(len(self.service.lister()), 2)

    def test_retrait(self):
        samedi = date(2027, 1, 9)
        r = self.reserver(samedi)
        self.instant = datetime(2027, 1, 9, 10)
        retour = self.service.preparer_retrait(r.id_reservation, "M1", [1], samedi)
        self.assertEqual(retour, date(2027, 1, 13))

        with self.assertRaises(ValidationException):
            self.service.terminer_retrait(r.id_reservation, "E1")

        self.emprunts.enregistrer(Emprunt("E1", samedi, retour, None, "BEN1", [1], "M1"))
        self.service.terminer_retrait(r.id_reservation, "E1")
        self.assertEqual(self.service.consulter(r.id_reservation).statut, StatutReservation.TERMINEE)
