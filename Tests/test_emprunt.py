import unittest
from datetime import date

from Enums.StatutEmprunt import StatutEmprunt
from Enums.StatutObjet import StatutObjet
from Models.Emprunt import Emprunt
from Models.Membre import Membre
from Models.Objet import Objet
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
            id_benevole=1,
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
        membre = Membre("M1", "Dupont", "Alice", 1234, "Rue du Test","alice@example.test", None, "B1")
        objet = Objet("O1", "Perceuse", "Perceuse sans fil", "B1", "T1")
        service = EmpruntService()

        emprunt = service.creer_emprunt(membre, objet, 1, self.debut)

        self.assertEqual(emprunt.date_prevu_retour, self.echeance)
        self.assertEqual(emprunt.id_membre, membre.id_membre)
        self.assertEqual(emprunt.ids_objets, [objet.id_objet])
        self.assertEqual(objet.statut, StatutObjet.INDISPONIBLE)

        with self.assertRaises(ValueError):
            service.creer_emprunt(membre, objet, 1, self.debut)