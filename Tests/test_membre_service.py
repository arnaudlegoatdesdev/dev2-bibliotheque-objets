

from Exceptions.application_exceptions import ValidationException
from Models.Membre import Membre
from Services.membre_service import MembreService
import unittest
from datetime import date


class _MembreRepoFake:
    def __init__(self):
        self.items = {}
        self.deleted = []

    def list_membres(self):
        return list(self.items.values())

    def get_by_id(self, mid):
        if mid not in self.items:
            raise ValidationException("membre absent")
        return self.items[mid]

    def add(self, m):
        self.items[m.id_membre] = m
        return m

    def update(self, m):
        self.items[m.id_membre] = m
        return m

    def delete(self, mid):
        self.deleted.append(mid)
        self.items.pop(mid, None)


class _AbnRepoFake:
    def __init__(self, fail_add=False):
        self.items = {}
        self.fail_add = fail_add

    def list_all(self):
        return list(self.items.values())

    def add(self, a):
        if self.fail_add:
            raise RuntimeError("boom abn")
        self.items[a.id_abonnement] = a
        return a


class _FormuleRepoFake:
    def get_by_id(self, fid):
        return type("F", (), {"id_type_abonnement": fid})()


class _AuthFake:
    def get_current_user(self, sid):
        return type("U", (), {"matricule": "ben-02"})()


def _make_membre(mid="MEM-0001"):
    return Membre(
        mid,
        "Dupont",
        "Jean",
        "j@t.be",
        "0470123456",
        "Rue Haute 1, 6000 Charleroi",
        "BEN-02",
        "BEN-02",
    )


class TestMembreService(unittest.TestCase):
    def setUp(self):
        self.m_repo = _MembreRepoFake()
        self.a_repo = _AbnRepoFake()
        self.svc = MembreService(
            self.m_repo, self.a_repo, _FormuleRepoFake(), _AuthFake()
        )

    def test_tc_mem_01_adresse_belge_standard(self):
        out = self.svc.validate_adresse_belge("Rue de la Loi 16, 1000 Bruxelles")
        self.assertEqual(out, "Rue de la Loi 16, 1000 Bruxelles")

    def test_tc_mem_02_adresse_belge_boite_et_espaces(self):
        out = self.svc.validate_adresse_belge(
            "Avenue Louise   50 bte 2 , 1050   Ixelles"
        )
        self.assertEqual(out, "Avenue Louise 50 bte 2, 1050 Ixelles")

    def test_tc_mem_03_adresse_belge_vide(self):
        with self.assertRaises(ValueError):
            self.svc.validate_adresse_belge("   ")

    def test_tc_mem_04_adresse_belge_mauvais_type(self):
        with self.assertRaises(TypeError):
            self.svc.validate_adresse_belge(12345)

    def test_tc_mem_05_create_membre_et_abonnement_ok(self):
        res = self.svc.create_membre_with_abonnement(
            "s1",
            "Dupont",
            "Jean",
            "FRM-1",
            "Jean@Test.be",
            None,
            "+32 470 12 34 56",
            "Rue Haute 1, 6000 Charleroi",
            "2026-01-10",
        )
        self.assertEqual(res["membre"]["id_membre"], "MEM-0001")
        self.assertEqual(res["abonnement"]["id_abonnement"], "ABN-0001")
        self.assertEqual(res["abonnement"]["date_fin"], "2027-01-10")

    def test_tc_mem_06_create_doublon_email_refuse(self):
        self.svc.create_membre_with_abonnement(
            "s1",
            "Dupont",
            "Jean",
            "FRM-1",
            "jean@test.be",
            None,
            "0470123456",
            "Rue Haute 1, 6000 Charleroi",
            date(2026, 1, 10),
        )
        with self.assertRaises(ValidationException):
            self.svc.create_membre_with_abonnement(
                "s1",
                "Autre",
                "Paul",
                "FRM-1",
                "JEAN@TEST.BE",
                None,
                "0470123457",
                "Rue Haute 2, 6000 Charleroi",
                date(2026, 1, 10),
            )
        self.assertEqual(len(self.m_repo.items), 1)

    def test_tc_mem_07_rollback_si_echec_abonnement(self):
        svc = MembreService(
            self.m_repo, _AbnRepoFake(fail_add=True), _FormuleRepoFake(), _AuthFake()
        )
        with self.assertRaises(RuntimeError):
            svc.create_membre_with_abonnement(
                "s1",
                "Dupont",
                "Jean",
                "FRM-1",
                "jean@test.be",
                None,
                "0470123456",
                "Rue Haute 1, 6000 Charleroi",
                date(2026, 1, 10),
            )
        self.assertEqual(self.m_repo.deleted, ["MEM-0001"])

    def test_tc_mem_08_update_membre_champs(self):
        self.m_repo.add(_make_membre("MEM-0001"))
        res = self.svc.update_membre("MEM-0001", nom="Durant", email="")
        self.assertEqual(res["nom"], "Durant")
        self.assertIsNone(res["email"])

    def test_tc_mem_09_list_membres(self):
        self.m_repo.add(_make_membre("MEM-0001"))
        self.assertEqual(len(self.svc.list_membres()), 1)

    def test_tc_mem_10_get_membre(self):
        self.m_repo.add(_make_membre("MEM-0001"))
        self.assertEqual(self.svc.get_membre("MEM-0001")["id_membre"], "MEM-0001")