from Enums.StatutAbonnement import StatutAbonnement
from Exceptions.application_exceptions import AuthenticationException, ValidationException
from Services.abonnement_service import AbonnementService, _add_one_year

import unittest
from datetime import date, datetime



class _DummyUser:
    def __init__(self, matricule="BEN-0001"):
        self.matricule = matricule


class _FakeAuth:
    def __init__(self, fail=False):
        self.fail = fail

    def get_current_user(self, session_id):
        if self.fail or not session_id:
            raise AuthenticationException("session ko")
        return _DummyUser("ben-0001")


class _FormuleRepoFake:
    def get_by_id(self, fid):
        return type("F", (), {"id_type_abonnement": fid})()


class _MembreRepoAbnFake:
    def get_by_id(self, mid):
        return type("M", (), {"id_membre": mid})()


class _FakeAbonnement:
    def __init__(self, aid, member_id, debut, fin, statut="ACTIF"):
        self.id_abonnement = aid
        self.id_membre = member_id
        self.id_type_abonnement = "FRM-0001"
        self.date_debut = debut
        self.date_fin = fin
        self.status_abonnement = statut
        self.mat_benevole = "BEN-0001"
        self.create_at = datetime(2025, 6, 15, 10, 0, 0)
        self.update_at = datetime(2025, 6, 15, 10, 0, 0)


class _FakeRepo:
    def __init__(self, items=None):
        self.items = {x.id_abonnement: x for x in (items or [])}

    def list_all(self):
        return list(self.items.values())

    def get_by_id(self, aid):
        if aid not in self.items:
            raise ValidationException("introuvable")
        return self.items[aid]

    def update(self, item):
        self.items[item.id_abonnement] = item
        return item


class TestAbonnementService(unittest.TestCase):
    def setUp(self):
        self.abn = _FakeAbonnement(
            "ABN-0001", "MEM-0001", date(2025, 6, 15), date(2026, 6, 15), "ACTIF"
        )
        self.repo = _FakeRepo([self.abn])
        self.auth = _FakeAuth()
        self.svc = AbonnementService(
            self.repo,
            _FormuleRepoFake(),
            _MembreRepoAbnFake(),
            auth_service=self.auth,
        )

    def test_tc_abn_01_init_repo_none_leve_validation(self):
        with self.assertRaises(ValidationException):
            AbonnementService(None, _FormuleRepoFake(), _MembreRepoAbnFake())

    def test_tc_abn_04_renew_session_vide_refuse(self):
        before = self.abn.date_fin
        with self.assertRaises(ValidationException):
            self.svc.renew_abonnement("   ", "ABN-0001")
        self.assertEqual(self.repo.items["ABN-0001"].date_fin, before)

    def test_tc_abn_05_renew_id_inconnu(self):
        with self.assertRaises(ValidationException):
            self.svc.renew_abonnement("sess-1", "ABN-9999")

    def test_tc_abn_06_resilier_abonnement_actif(self):
        res = self.svc.resilier_abonnement("ABN-0001")
        self.assertEqual(res["id_abonnement"], "ABN-0001")
        self.assertNotEqual(self.repo.items["ABN-0001"].status_abonnement, "ACTIF")

    def test_tc_abn_08_list_abonnements_vide(self):
        svc = AbonnementService(
            _FakeRepo([]),
            _FormuleRepoFake(),
            _MembreRepoAbnFake(),
            auth_service=self.auth,
        )
        self.assertEqual(svc.list_abonnements(), [])

    def test_tc_abn_09_list_abonnements_plusieurs(self):
        self.repo.items["ABN-0002"] = _FakeAbonnement(
            "ABN-0002", "MEM-0002", date(2025, 1, 1), date(2026, 1, 1)
        )
        rows = self.svc.list_abonnements()
        self.assertEqual(len(rows), 2)
        self.assertEqual([r["id_abonnement"] for r in rows], ["ABN-0001", "ABN-0002"])

    def test_tc_abn_10_get_abonnement_ok(self):
        row = self.svc.get_abonnement("ABN-0001")
        self.assertEqual(row["id_abonnement"], "ABN-0001")
        self.assertEqual(row["id_membre"], "MEM-0001")

    def test_tc_abn_11_get_abonnement_inconnu(self):
        with self.assertRaises(ValidationException):
            self.svc.get_abonnement("INCONNU")

    def test_tc_abn_02_renew_abonnement_ajoute_un_an(self):
        self.abn.status_abonnement = StatutAbonnement.EXPIRE
        res = self.svc.renew_abonnement("sess-1", "ABN-0001")
        expected_debut = date.today()
        expected_fin = _add_one_year(expected_debut)
        self.assertEqual(res["date_fin"], expected_fin.isoformat())
        self.assertEqual(self.repo.items["ABN-0001"].status_abonnement, StatutAbonnement.ACTIF)

    def test_tc_abn_03_renew_abonnement_bissextile_29_fev(self):
        self.assertEqual(_add_one_year(date(2024, 2, 29)), date(2025, 2, 28))

    def test_tc_abn_07_resilier_deja_resilie_refuse(self):
        self.abn.status_abonnement = StatutAbonnement.SUSPENDU
        with self.assertRaises(ValidationException):
            self.svc.resilier_abonnement("ABN-0001")
        self.assertEqual(self.repo.items["ABN-0001"].status_abonnement, StatutAbonnement.SUSPENDU)