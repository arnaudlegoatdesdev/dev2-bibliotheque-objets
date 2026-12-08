import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock

from Enums.StatutAbonnement import StatutAbonnement
from Enums.StatutEmprunt import StatutEmprunt
from Enums.StatutObjet import StatutObjet
from Exceptions.application_exceptions import AuthenticationException
from Models.Emprunt import Emprunt
from Models.Membre import Membre
from Models.Objet import Objet
from Services.auth_service import AuthService
from Services.emprunt_service import EmpruntService


class TestEmprunt(unittest.TestCase):
    def setUp(self):
        self.debut = date(2026, 11, 30)
        self.echeance = date(2026, 12, 7)
        self.lendemain = date(2026, 12, 8)

        self.emprunt = Emprunt(
            id_emprunt="E1",
            date_debut=self.debut,
            date_prevu_retour=self.echeance,
            date_retour=None,
            id_benevole="B1",
            ids_objets=["O1"],
            id_membre="M1",
        )

    def test_est_en_retard(self):
        self.assertFalse(self.emprunt.est_en_retard(self.echeance))
        self.assertTrue(self.emprunt.est_en_retard(self.lendemain))

    def test_enregistrer_retour(self):
        self.emprunt.enregistrer_retour(self.echeance)

        self.assertEqual(self.emprunt.date_retour, self.echeance)
        self.assertEqual(self.emprunt.status_emprunt, StatutEmprunt.RETOURNE)

        with self.assertRaises(ValueError):
            self.emprunt.enregistrer_retour(self.lendemain)

        self.assertEqual(self.emprunt.date_retour, self.echeance)

    def test_creer_emprunt(self):
        membre = Membre("M1", "Dupont", "Alice", 1234, "Rue du Test", "alice@example.test", None, "B1")
        objet = Objet("O1", "Perceuse", "Perceuse sans fil", "B1", "T1")
        auth_service = Mock(spec=AuthService)
        auth_service.get_authenticated_user.return_value = SimpleNamespace(
            id_user="B1", matricule="BEN-2026-0001",
        )

        membre_repo = Mock()
        membre_repo.get_by_id.return_value = membre
        abonnement_repo = Mock()
        abonnement_repo.list_by_membre.return_value = [
            SimpleNamespace(
                status_abonnement=StatutAbonnement.ACTIF,
                date_debut=date(2026, 1, 1),
                date_fin=date(2026, 12, 31),
                id_type_abonnement="F1",
            )
        ]
        formule_repo = Mock()
        formule_repo.get_by_id.return_value = SimpleNamespace(nbr_emprunts_possible=3)

        service = EmpruntService(
            auth_service=auth_service,
            membre_repo=membre_repo,
            chercher_objet={objet.id_objet: objet}.get,
            abonnement_repo=abonnement_repo,
            formule_repo=formule_repo,
        )

        emprunt = service.creer_emprunt_par_ids(membre.id_membre, objet.id_objet, "session-test", self.debut)

        auth_service.get_authenticated_user.assert_called_once_with("session-test")
        self.assertEqual(emprunt.date_debut, self.debut)
        self.assertEqual(emprunt.date_prevu_retour, self.echeance)
        self.assertEqual(emprunt.id_benevole, "BEN-2026-0001")
        self.assertEqual(emprunt.id_membre, membre.id_membre)
        self.assertEqual(emprunt.ids_objets, [objet.id_objet])
        self.assertEqual(objet.statut, StatutObjet.INDISPONIBLE)

        with self.assertRaisesRegex(ValueError, "Cet objet est indisponible"):
            service.creer_emprunt_par_ids(membre.id_membre, objet.id_objet, "session-test", self.debut)

    def test_creer_emprunt_session_invalide(self):
        membre = Membre("M1", "Dupont", "Alice", 1234, "Rue du Test", "alice@example.test", None, "B1")
        objet = Objet("O1", "Perceuse", "Perceuse sans fil", "B1", "T1")
        auth_service = Mock(spec=AuthService)
        auth_service.get_authenticated_user.side_effect = AuthenticationException("Session invalide.")
        service = EmpruntService(auth_service=auth_service)

        with self.assertRaises(AuthenticationException):
            service.creer_emprunt(membre, objet, "session-invalide", self.debut)

        self.assertEqual(service.lister_emprunts(), [])
        self.assertEqual(objet.statut, StatutObjet.DISPONIBLE)
