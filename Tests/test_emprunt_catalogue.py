import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from Enums.EtatObjet import EtatObjet
from Enums.StatutAbonnement import StatutAbonnement
from Enums.StatutObjet import StatutObjet
from Exceptions.application_exceptions import StorageException
from Models.Objet import Objet
from Repositories.emprunt_repository import EmpruntRepository
from Repositories.objetRepository import objetRepository
from Services.emprunt_service import EmpruntService


class TestEmpruntCatalogue(unittest.TestCase):
    def setUp(self):
        dossier = TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.catalogue = Path(dossier.name) / "catalogue_objet.json"
        self.emprunts = Path(dossier.name) / "emprunts.json"
        self.debut = date(2026, 12, 1)
        self.retour = date(2026, 12, 4)
        objetRepository(self.catalogue).sauvegarder_objets([
            Objet(1, "Perceuse", "Sans fil", 4, 35),
            Objet(2, "Marteau", "Petit", 4, 35),
        ])

    def service(self):
        catalogue = objetRepository(self.catalogue)
        auth = Mock()
        auth.get_authenticated_user.return_value = SimpleNamespace(matricule="B1")
        membres = Mock()
        membres.get_by_id.return_value = SimpleNamespace(id_membre="M1")
        abonnements = Mock()
        abonnements.list_by_membre.return_value = [
            SimpleNamespace(
                status_abonnement=StatutAbonnement.ACTIF,
                date_debut=date(2026, 1, 1),
                date_fin=date(2026, 12, 31),
                id_type_abonnement="F1",
            )
        ]
        formules = Mock()
        formules.get_by_id.return_value = SimpleNamespace(nbr_emprunts_possible=3)
        return EmpruntService(
            auth_service=auth,
            membre_repo=membres,
            chercher_objet=catalogue.find_objet_by_id,
            sauvegarder_objet=catalogue.sauvegarder_objet,
            abonnement_repo=abonnements,
            formule_repo=formules,
            emprunt_repo=EmpruntRepository(self.emprunts),
        )

    def emprunter(self):
        return self.service().creer_emprunt_par_ids("M1", 1, "session-test", self.debut)

    def test_pret_apres_rechargement(self):
        self.emprunter()
        catalogue = objetRepository(self.catalogue)
        self.assertEqual(catalogue.find_objet_by_id(1).statut, StatutObjet.INDISPONIBLE)
        self.assertEqual(catalogue.find_objet_by_id(2).statut, StatutObjet.DISPONIBLE)
        with self.assertRaises(ValueError):
            self.emprunter()

    def test_retour_endommage_apres_rechargement(self):
        emprunt = self.emprunter()
        self.service().enregistrer_retour_par_ids(emprunt.id, 1, EtatObjet.ENDOMMAGE, self.retour)
        objet = objetRepository(self.catalogue).find_objet_by_id(1)
        self.assertEqual(objet.etat, EtatObjet.ENDOMMAGE)
        self.assertEqual(objet.statut, StatutObjet.INDISPONIBLE)
        self.assertEqual(self.service().trouver_emprunt(emprunt.id).date_retour, self.retour)
        with self.assertRaises(ValueError):
            self.service().creer_emprunt_par_ids("M1", 1, "session-test", self.retour)

    def test_retour_en_bon_etat_ou_usure_normale(self):
        for etat in (EtatObjet.BON_ETAT, EtatObjet.USURE_NORMALE):
            with self.subTest(etat=etat):
                emprunt = self.emprunter()
                self.service().enregistrer_retour_par_ids(emprunt.id, 1, etat, self.debut)
                objet = objetRepository(self.catalogue).find_objet_by_id(1)
                self.assertEqual(objet.etat, etat)
                self.assertEqual(objet.statut, StatutObjet.DISPONIBLE)

    def test_retour_incomplet(self):
        emprunt = self.emprunter()
        self.service().enregistrer_retour_par_ids(emprunt.id, 1, EtatObjet.INCOMPLETE, self.retour)
        objet = objetRepository(self.catalogue).find_objet_by_id(1)
        self.assertEqual(objet.etat, EtatObjet.INCOMPLETE)
        self.assertEqual(objet.statut, StatutObjet.INDISPONIBLE)

    def test_retour_avec_reservation_bloquante(self):
        emprunt = self.emprunter()
        self.service().enregistrer_retour_par_ids(
            emprunt.id, 1, EtatObjet.BON_ETAT, self.retour, reservation_bloquante=True,
        )
        objet = objetRepository(self.catalogue).find_objet_by_id(1)
        self.assertEqual(objet.statut, StatutObjet.INDISPONIBLE)

    def test_echec_ecriture_pret(self):
        with patch.object(EmpruntRepository, "enregistrer", side_effect=StorageException("Erreur")):
            with self.assertRaises(StorageException):
                self.emprunter()
        self.assertEqual(self.service().lister_emprunts(), [])
        objet = objetRepository(self.catalogue).find_objet_by_id(1)
        self.assertEqual(objet.statut, StatutObjet.DISPONIBLE)

    def test_echec_ecriture_retour(self):
        emprunt = self.emprunter()
        with patch.object(EmpruntRepository, "enregistrer", side_effect=StorageException("Erreur")):
            with self.assertRaises(StorageException):
                self.service().enregistrer_retour_par_ids(emprunt.id, 1, EtatObjet.ENDOMMAGE, self.retour)
        objet = objetRepository(self.catalogue).find_objet_by_id(1)
        self.assertEqual(objet.etat, EtatObjet.BON_ETAT)
        self.assertEqual(objet.statut, StatutObjet.INDISPONIBLE)
        self.assertIsNone(self.service().trouver_emprunt(emprunt.id).date_retour)
