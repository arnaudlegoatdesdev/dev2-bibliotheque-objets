import unittest
from datetime import date
from unittest.mock import Mock

from Enums.EtatObjet import EtatObjet
from Enums.StatutEmprunt import StatutEmprunt
from Enums.StatutObjet import StatutObjet
from Exceptions.application_exceptions import AuthenticationException, ValidationException
from Models.Emprunt import Emprunt
from Models.Objet import Objet
from Services.emprunt_service import EmpruntService


class TestEmprunt(unittest.TestCase):
    def setUp(self):
        self.debut = date(2026, 11, 30)
        self.echeance = date(2026, 12, 7)
        self.lendemain = date(2026, 12, 8)
        self.emprunt = Emprunt("E1", self.debut, self.echeance, None, "B1", ["O1"], "M1")

        self.objet = Objet("O1", "Perceuse", "Sans fil", "B1", "T1", "C1")
        self.catalogue = Mock()
        self.catalogue.get_by_id.return_value = self.objet

        self.auth = Mock()
        self.auth.get_authenticated_user.return_value.matricule = "BEN-2026-0001"

        self.emprunts = Mock()
        self.emprunts.lister.return_value = []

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

        self.service = EmpruntService(auth_service=self.auth, emprunt_repo=self.emprunts,
                                      objet_repo=self.catalogue, abonnement_service=abonnements,
                                      formule_service=formules)

    def test_est_en_retard(self):
        self.assertFalse(self.emprunt.est_en_retard(self.debut))
        self.assertFalse(self.emprunt.est_en_retard(self.echeance))
        self.assertTrue(self.emprunt.est_en_retard(self.lendemain))

        self.emprunt.enregistrer_retour(self.echeance)
        self.assertFalse(self.emprunt.est_en_retard(self.lendemain))

    def test_enregistrer_retour(self):
        self.emprunt.enregistrer_retour(self.echeance)
        self.assertEqual(self.emprunt.date_retour, self.echeance)
        self.assertEqual(self.emprunt.status_emprunt, StatutEmprunt.RETOURNE)

        with self.assertRaises(ValueError):
            self.emprunt.enregistrer_retour(self.lendemain)

        self.assertEqual(self.emprunt.date_retour, self.echeance)

    def test_creer_emprunt(self):
        emprunt = self.service.creer_emprunt("M1", ["O1"], "session-test", self.debut)

        self.auth.get_authenticated_user.assert_called_once_with("session-test")
        self.assertEqual(emprunt.date_debut, self.debut)
        self.assertEqual(emprunt.date_prevu_retour, self.echeance)
        self.assertEqual(emprunt.id_benevole, "BEN-2026-0001")
        self.assertEqual(emprunt.id_membre, "M1")
        self.assertEqual(emprunt.ids_objets, ["O1"])
        self.assertEqual(self.objet.statut, StatutObjet.EMPRUNTE)
        self.emprunts.enregistrer.assert_called_once_with(emprunt)
        self.catalogue.update.assert_called_once_with(self.objet)

    def test_creer_emprunt_session_invalide(self):
        self.auth.get_authenticated_user.side_effect = AuthenticationException("Session invalide.")

        with self.assertRaises(AuthenticationException):
            self.service.creer_emprunt("M1", ["O1"], "session-invalide", self.debut)

        self.emprunts.enregistrer.assert_not_called()
        self.catalogue.update.assert_not_called()
        self.assertEqual(self.objet.statut, StatutObjet.DISPONIBLE)

    def test_objet_non_pretable(self):
        etats = [EtatObjet.ENDOMMAGE, EtatObjet.INCOMPLETE, EtatObjet.EN_REPARATION, EtatObjet.HORS_SERVICE]
        for etat in etats:
            self.objet.etat = etat
            with self.assertRaisesRegex(ValidationException, "pas en état"):
                self.service.creer_emprunt("M1", ["O1"], "session-test", self.debut)

        self.emprunts.enregistrer.assert_not_called()
