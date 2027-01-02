import unittest

from Exceptions.application_exceptions import TypeObjetAlreadyExistsException, ValidationException
from Services.type_objet_service import TypeObjetService


class _TypeRepo:
    def __init__(self):
        self.items = {}

    def list_all(self):
        return list(self.items.values())

    def get_by_id(self, tid):
        return self.items[tid]

    def add(self, item):
        self.items[item.id_type_objet] = item
        return item

    def update(self, item):
        self.items[item.id_type_objet] = item
        return item


class _AuthAdmin:
    def get_current_user(self, sid):
        return type("A", (), {"matricule": "adm-01"})()


class TestTypeObjetService(unittest.TestCase):
    def setUp(self):
        self.repo = _TypeRepo()
        self.svc = TypeObjetService(self.repo, auth_service=_AuthAdmin())

    def test_tc_tp_01_create_type_objet_ok(self):
        out = self.svc.create_type_objet("s1", "Outillage", "Desc", True)
        self.assertEqual(out["id_type_objet"], "TP-OBJ-0001")
        self.assertTrue(out["piece_manquante_possible"])

    def test_tc_tp_02_create_doublon_casse(self):
        self.svc.create_type_objet("s1", "Outillage", "Desc", True)
        with self.assertRaises(TypeObjetAlreadyExistsException):
            self.svc.create_type_objet("s1", "outillage", "Desc", False)

    def test_tc_tp_03_create_piece_manquante_non_bool(self):
        with self.assertRaises(ValidationException):
            self.svc.create_type_objet("s1", "Jeux", "Desc", 1)

    def test_tc_tp_04_update_type_objet(self):
        self.svc.create_type_objet("s1", "Outillage", "Desc", True)
        out = self.svc.update_type_objet("TP-OBJ-0001", titre="Outillage+")
        self.assertEqual(out["titre"], "Outillage+")

    def test_tc_tp_05_list_types_objets(self):
        self.svc.create_type_objet("s1", "Outillage", "Desc", True)
        self.assertEqual(len(self.svc.list_types_objets()), 1)

    def test_tc_tp_06_get_type_objet(self):
        self.svc.create_type_objet("s1", "Outillage", "Desc", True)
        self.assertEqual(self.svc.get_type_objet("TP-OBJ-0001")["titre"], "Outillage")