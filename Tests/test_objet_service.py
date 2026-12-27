import unittest
from datetime import datetime

from Enums.EtatObjet import EtatObjet
from Enums.StatutObjet import StatutObjet
from Exceptions.application_exceptions import ValidationException
from Services.ObjetService import ObjetService


class _ObjRepo:
    def __init__(self):
        self.items = {}

    def list_all(self):
        return list(self.items.values())

    def get_by_id(self, oid):
        return self.items[oid]

    def add(self, o):
        self.items[o.id_objet] = o
        return o

    def update(self, o):
        self.items[o.id_objet] = o
        return o


class _AuthObj:
    def get_current_user(self, sid):
        return type("A", (), {"matricule_admin": "adm-1"})()


class TestObjetService(unittest.TestCase):
    def setUp(self):
        self.repo = _ObjRepo()
        self.svc = ObjetService(self.repo, auth_service=_AuthObj())

    def test_tc_obj_01_init_repo_none(self):
        with self.assertRaises(ValidationException):
            ObjetService(None)

    def test_tc_obj_02_create_objet_description_none(self):
        out = self.svc.create_objet("Perceuse", None, "TP-1", "CAT-1", "s1")
        self.assertEqual(out["id_objet"], "OBJ-0001")
        self.assertEqual(out["description"], "")

    def test_tc_obj_03_create_objet_nom_vide(self):
        with self.assertRaises(ValidationException):
            self.svc.create_objet("   ", "desc", "TP-1", "CAT-1", "s1")
        self.assertEqual(len(self.repo.items), 0)

    def test_tc_obj_04_update_objet_nom(self):
        self.svc.create_objet("Perceuse", "18V", "TP-1", "CAT-1", "s1")
        out = self.svc.update_objet("OBJ-0001", nom="Perceuse Pro")
        self.assertEqual(out["nom"], "Perceuse Pro")

    def test_tc_obj_05_changer_etat_hors_service_rend_indisponible(self):
        self.svc.create_objet("Perceuse", "18V", "TP-1", "CAT-1", "s1")
        out = self.svc.changer_etat_objet("OBJ-0001", EtatObjet.HORS_SERVICE)
        self.assertEqual(self.repo.items["OBJ-0001"].statut, StatutObjet.INDISPONIBLE)
        self.assertEqual(out["statut"], StatutObjet.INDISPONIBLE.value)

    def test_tc_obj_06_changer_etat_objet_emprunte_refuse(self):
        self.svc.create_objet("Perceuse", "18V", "TP-1", "CAT-1", "s1")
        self.repo.items["OBJ-0001"].statut = StatutObjet.EMPRUNTE
        with self.assertRaises(ValidationException):
            self.svc.changer_etat_objet("OBJ-0001", EtatObjet.BON_ETAT)
        self.assertEqual(self.repo.items["OBJ-0001"].statut, StatutObjet.EMPRUNTE)

    def test_tc_obj_07_list_objets(self):
        self.svc.create_objet("Perceuse", "18V", "TP-1", "CAT-1", "s1")
        self.assertEqual(len(self.svc.list_objets()), 1)

    def test_tc_obj_08_get_objet(self):
        self.svc.create_objet("Perceuse", "18V", "TP-1", "CAT-1", "s1")
        self.assertEqual(self.svc.get_objet("OBJ-0001")["nom"], "Perceuse")

    def test_tc_obj_09_list_objets_retires_vide(self):
        self.assertEqual(self.svc.list_objets_retires(), [])