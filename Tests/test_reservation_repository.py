import json
import unittest
from datetime import date, datetime, time
from pathlib import Path
from tempfile import TemporaryDirectory

from Enums.StatutReservation import StatutReservation
from Exceptions.application_exceptions import JsonFormatException
from Models.Reservations import Reservations
from Repositories.reservation_repository import ReservationRepository


class TestReservationRepository(unittest.TestCase):
    def setUp(self):
        dossier = TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.chemin = Path(dossier.name) / "reservation.json"
        self.repo = ReservationRepository(self.chemin)
        self.reservation = Reservations(
            "R1", date(2027, 1, 4), date(2027, 1, 9), date(2027, 1, 13),
            "MEM-0001", "BEN-0001", [1], heure_debut=time(9), heure_fin=time(12),
        )

    def test_annulation_conservee_apres_reouverture(self):
        self.repo.enregistrer(self.reservation)
        instant = datetime(2027, 1, 6, 11)
        self.reservation.cloturer(StatutReservation.ANNULEE, instant)
        self.repo.enregistrer(self.reservation)

        repo = ReservationRepository(self.chemin)
        self.assertEqual(len(repo.lister()), 1)
        relue = repo.get_by_id("R1")

        self.assertEqual(relue.statut, StatutReservation.ANNULEE)
        self.assertEqual(relue.heure_debut, time(9))
        self.assertEqual(relue.heure_fin, time(12))
        self.assertEqual(relue.create_at, self.reservation.create_at)
        self.assertEqual(relue.update_at, instant)
        self.assertFalse(relue.est_echue(datetime(2027, 1, 10)))

    def test_expiration_a_la_fermeture(self):
        self.assertFalse(self.reservation.est_echue(datetime(2027, 1, 9, 11, 59)))
        self.assertTrue(self.reservation.est_echue(datetime(2027, 1, 9, 12)))

    def test_ancien_fichier_sans_horaires(self):
        ligne = {
            "id_reservation": "R1",
            "date_reservation": "2027-01-04",
            "date_prevu_emprunt": "2027-01-09",
            "date_prevu_retour": "2027-01-13",
            "id_membre": "MEM-0001",
            "id_benevole": "BEN-0001",
            "ids_objets": [1],
            "statut": "Confirmée",
        }

        self.chemin.write_text(json.dumps([ligne]), encoding="utf-8")
        relue = self.repo.get_by_id("R1")

        self.assertIsNone(relue.heure_fin)
        self.assertFalse(relue.est_echue(datetime(2027, 1, 9, 15)))
        self.assertTrue(relue.est_echue(datetime(2027, 1, 10)))

    def test_statut_inconnu_refuse(self):
        self.repo.enregistrer(self.reservation)
        lignes = json.loads(self.chemin.read_text(encoding="utf-8"))
        lignes[0]["statut"] = "inconnu"
        self.chemin.write_text(json.dumps(lignes), encoding="utf-8")

        with self.assertRaises(JsonFormatException):
            self.repo.lister()