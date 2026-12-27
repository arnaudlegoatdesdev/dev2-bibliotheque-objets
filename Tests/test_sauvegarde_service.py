

from Exceptions.application_exceptions import ValidationException
from Models.Sauvegarde import Sauvegarde
from Services.sauvegarde_service import SauvegardeService

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path


class _SvgRepo:
    def __init__(self, fichier="sauvegardes.json"):
        self.fichier = Path(fichier)
        self.items = {}

    def lister(self):
        return list(self.items.values())

    def get_by_id(self, sid):
        return self.items.get(sid)

    def enregistrer(self, s):
        self.items[s.id_sauvegarde] = s
        return s


class _AuthSvg:
    def get_authenticated_user(self, sid):
        return type("U", (), {"matricule": "ben-9"})()


class TestSauvegardeService(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.data_dir = self.base / "Data"
        self.backup_dir = self.base / "Backups"
        self.data_dir.mkdir()
        self.backup_dir.mkdir()
        (self.data_dir / "membres.json").write_text(
            '[{"id": "MEM-0001"}]', encoding="utf-8"
        )
        self.repo = _SvgRepo("sauvegardes.json")
        self.clock = lambda: datetime(2026, 12, 27, 14, 0, 0)
        self.svc = SauvegardeService(
            sauvegarde_repo=self.repo,
            auth_service=_AuthSvg(),
            dossier_data=self.data_dir,
            maintenant=self.clock,
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_tc_svg_01_lister_vide(self):
        self.assertEqual(self.svc.lister(), [])

    def test_tc_svg_02_consulter_absent(self):
        with self.assertRaises(ValidationException):
            self.svc.consulter("SVG-9999")

    def test_tc_svg_03_creer_titre_vide(self):
        with self.assertRaises(ValidationException):
            self.svc.creer_et_executer_sauvegarde(
                titre="   ",
                description="",
                url=self.backup_dir.as_uri(),
                id_session="s1",
            )
        self.assertEqual(len(self.repo.items), 0)

    def test_tc_svg_04_creer_et_executer_ok(self):
        svg = self.svc.creer_et_executer_sauvegarde(
            titre="Backup",
            description="ras",
            url=self.backup_dir.as_uri(),
            id_session="s1",
        )
        self.assertEqual(svg.id_sauvegarde, "SVG-0001")
        self.assertTrue(any(self.backup_dir.iterdir()))

    def test_tc_svg_05_reexecuter_sauvegarde(self):
        svg = self.svc.creer_et_executer_sauvegarde(
            titre="Backup",
            description="",
            url=self.backup_dir.as_uri(),
            id_session="s1",
        )
        self.svc._maintenant = lambda: datetime(2026, 12, 27, 15, 0, 0)
        maj = self.svc.reexecuter_sauvegarde(svg.id_sauvegarde)
        self.assertEqual(maj.date, datetime(2026, 12, 27, 15, 0, 0))

    def test_tc_svg_06_restaurer_sauvegarde_ok(self):
        archive = self.base / "archive_ok"
        archive.mkdir()
        (archive / "membres.json").write_text(
            '[{"id": "MEM-0042"}]', encoding="utf-8"
        )
        svg = Sauvegarde(
            "SVG-0001",
            "B",
            "",
            datetime(2026, 1, 1),
            archive.as_uri(),
            "BEN-9",
            datetime(2026, 1, 1),
            datetime(2026, 1, 1),
        )
        self.repo.enregistrer(svg)
        restaures = self.svc.restaurer_sauvegarde("SVG-0001", dossier_archive=archive)
        self.assertEqual([p.name for p in restaures], ["membres.json"])
        self.assertEqual(
            json.loads((self.data_dir / "membres.json").read_text(encoding="utf-8"))[0][
                "id"
            ],
            "MEM-0042",
        )

    def test_tc_svg_07_restaurer_json_corrompu_n_ecrase_pas_data(self):
        archive = self.base / "archive_ko"
        archive.mkdir()
        (archive / "membres.json").write_text("{pas_du_json", encoding="utf-8")
        svg = Sauvegarde(
            "SVG-0001",
            "B",
            "",
            datetime(2026, 1, 1),
            archive.as_uri(),
            "BEN-9",
            datetime(2026, 1, 1),
            datetime(2026, 1, 1),
        )
        self.repo.enregistrer(svg)
        with self.assertRaises(ValidationException):
            self.svc.restaurer_sauvegarde("SVG-0001", dossier_archive=archive)
        self.assertEqual(
            (self.data_dir / "membres.json").read_text(encoding="utf-8"),
            '[{"id": "MEM-0001"}]',
        )