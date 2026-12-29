import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from Enums.EtatObjet import EtatObjet
from Enums.StatutObjet import StatutObjet
from Exceptions.application_exceptions import StorageException, ValidationException
from Models.Objet import Objet
from Models.Reservations import Reservations
from Repositories.emprunt_repository import EmpruntRepository
from Repositories.objetRepository import ObjetRepository
from Repositories.reservation_repository import ReservationRepository
from Services.emprunt_service import EmpruntService


class TestEmpruntCatalogue(unittest.TestCase):
    def setUp(self):
        dossier = TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        chemin = Path(dossier.name)

        self.catalogue = ObjetRepository(chemin / "objets.json")
        self.emprunts = EmpruntRepository(chemin / "emprunts.json")
        self.reservations = ReservationRepository(chemin / "reservations.json")
        self.debut = date(2026, 12, 1)
        self.retour = date(2026, 12, 4)

        self.catalogue.add(Objet("O1", "Perceuse", "Sans fil", "B1", "T1", "C1"))
        self.catalogue.add(Objet("O2", "Marteau", "Petit", "B1", "T1", "C1"))

        auth = Mock()
        auth.get_authenticated_user.return_value.matricule = "B1"

        abonnements = Mock()
        abonnements.list_abonnements.return_value = [{
            "id_membre": "M1",
            "id_type_abonnement": "F1",
            "status_abonnement": "Actif",
            "date_debut": "2026-01-01",
            "date_fin": "2026-12-31"
        }]

        formules = Mock()
        formules.get_formule.return_value = {"nbr_emprunts_possible": 3}

        self.service = EmpruntService(auth_service=auth, emprunt_repo=self.emprunts,
                                      objet_repo=self.catalogue, reservation_repo=self.reservations,
                                      abonnement_service=abonnements, formule_service=formules)

    def emprunter(self):
        return self.service.creer_emprunt("M1", ["O1"], "session-test", self.debut)

    def test_pret_apres_rechargement(self):
        emprunt = self.emprunter()
        self.assertEqual(self.catalogue.get_by_id("O1").statut, StatutObjet.EMPRUNTE)
        self.assertEqual(self.catalogue.get_by_id("O2").statut, StatutObjet.DISPONIBLE)
        self.assertEqual(self.emprunts.get_by_id(emprunt.id_emprunt).ids_objets, ["O1"])

        with self.assertRaisesRegex(ValidationException, "déjà emprunté"):
            self.emprunter()

        self.assertEqual(len(self.emprunts.lister()), 1)

    def test_retour_endommage_apres_rechargement(self):
        emprunt = self.emprunter()
        self.service.enregistrer_retour(emprunt.id_emprunt, EtatObjet.ENDOMMAGE, self.retour)

        objet = self.catalogue.get_by_id("O1")
        self.assertEqual(objet.etat, EtatObjet.ENDOMMAGE)
        self.assertEqual(objet.statut, StatutObjet.INDISPONIBLE)
        self.assertEqual(self.emprunts.get_by_id(emprunt.id_emprunt).date_retour, self.retour)

        with self.assertRaisesRegex(ValidationException, "indisponible"):
            self.service.creer_emprunt("M1", ["O1"], "session-test", self.retour)

    def test_retour_en_bon_etat_ou_usure_normale(self):
        for etat in (EtatObjet.BON_ETAT, EtatObjet.USURE_NORMALE):
            emprunt = self.emprunter()
            self.service.enregistrer_retour(emprunt.id_emprunt, etat, self.debut)
            objet = self.catalogue.get_by_id("O1")
            self.assertEqual(objet.etat, etat)
            self.assertEqual(objet.statut, StatutObjet.DISPONIBLE)

    def test_retour_incomplet(self):
        emprunt = self.emprunter()
        self.service.enregistrer_retour(emprunt.id_emprunt, EtatObjet.INCOMPLETE, self.retour)
        objet = self.catalogue.get_by_id("O1")
        self.assertEqual(objet.etat, EtatObjet.INCOMPLETE)
        self.assertEqual(objet.statut, StatutObjet.INDISPONIBLE)

    def test_retour_avec_reservation_bloquante(self):
        emprunt = self.emprunter()
        reservation = Reservations("R1", self.debut, self.retour, date(2026, 12, 11), "M2", "B1", ["O1"])
        self.reservations.enregistrer(reservation)

        self.service.enregistrer_retour(emprunt.id_emprunt, EtatObjet.BON_ETAT, self.retour)
        self.assertEqual(self.catalogue.get_by_id("O1").statut, StatutObjet.INDISPONIBLE)

    def test_echec_ecriture_pret(self):
        self.emprunts.enregistrer = Mock(side_effect=StorageException("Erreur"))

        with self.assertRaises(StorageException):
            self.emprunter()

        self.assertEqual(self.emprunts.lister(), [])
        self.assertEqual(self.catalogue.get_by_id("O1").statut, StatutObjet.DISPONIBLE)

    def test_echec_ecriture_retour(self):
        emprunt = self.emprunter()
        self.emprunts.enregistrer = Mock(side_effect=StorageException("Erreur"))

        with self.assertRaises(StorageException):
            self.service.enregistrer_retour(emprunt.id_emprunt, EtatObjet.ENDOMMAGE, self.retour)

        objet = self.catalogue.get_by_id("O1")
        self.assertIsNone(self.emprunts.get_by_id(emprunt.id_emprunt).date_retour)
        self.assertEqual(objet.etat, EtatObjet.BON_ETAT)
        self.assertEqual(objet.statut, StatutObjet.EMPRUNTE)
