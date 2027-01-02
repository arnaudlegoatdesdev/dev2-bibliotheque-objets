import unittest

from Exceptions.application_exceptions import ValidationException
from Services.categorie_valeur_service import CategorieValeurService



class _CatRepo:
    def __init__(self):
        self.items = {}

    def _key(self, item):
        return (
            getattr(item, "id_categorie", None)
            or getattr(item, "id_categorie_valeur", None)
            or getattr(item, "id")
        )

    def list_all(self):
        return list(self.items.values())

    def get_by_id(self, cid):
        if cid not in self.items:
            raise ValidationException("absent")
        return self.items[cid]

    def add(self, item):
        self.items[self._key(item)] = item
        return item

    def update(self, item):
        self.items[self._key(item)] = item
        return item


class _AuthCat:
    def get_current_user(self, sid):
        return type("A", (), {"matricule": "ADM-1"})()


class TestCategorieValeurService(unittest.TestCase):
    def setUp(self):
        self.repo = _CatRepo()
        self.svc = CategorieValeurService(self.repo, auth_service=_AuthCat())

    def test_tc_cat_01_init_repo_none(self):
        with self.assertRaises(ValidationException):
            CategorieValeurService(None)

    def test_tc_cat_02_create_categorie_caution_zero(self):
        out = self.svc.create_categorie("s1", "Moyenne", "Desc", montant_caution=0)
        self.assertEqual(out["montant_caution"], 0)

    def test_tc_cat_03_create_categorie_caution_negative(self):
        with self.assertRaises((ValidationException, ValueError)):
            self.svc.create_categorie("s1", "Moyenne", "Desc", montant_caution=-5)
        self.assertEqual(len(self.repo.items), 0)

    def test_tc_cat_04_create_categorie_doublon(self):
        self.svc.create_categorie("s1", "Moyenne", "Desc", montant_caution=10)
        with self.assertRaises(Exception):
            self.svc.create_categorie("s1", "moyenne", "Desc", montant_caution=10)

    def test_tc_cat_05_update_categorie_caution(self):
        created = self.svc.create_categorie("s1", "Moyenne", "Desc", montant_caution=10)
        cid = created["id_categorie"]
        out = self.svc.update_categorie(cid, montant_caution=30)
        self.assertEqual(out["montant_caution"], 30)

    def test_tc_cat_06_list_categories_vide(self):
        self.assertEqual(self.svc.list_categories(), [])

    def test_tc_cat_07_get_categorie_inexistante(self):
        with self.assertRaises(ValidationException):
            self.svc.get_categorie("CAT-999")