import unittest
from datetime import date
from unittest.mock import patch

from Enums.RoleUser import RoleUser
from Enums.StatutUser import StatutUser
from Exceptions.application_exceptions import (
    AuthenticationException,
    InvalidPasswordException,
    UserAlreadyExistsException,
    UserNotFoundException,
    ValidationException,
)
from Exceptions import application_exceptions as exc
from Models.Administrateur import Administrateur
from Models.Benevole import Benevole
from Models.User import User
from Repositories.user_repository import UserRepository
from Services.auth_service import AuthService
from Services.password_hasher import PasswordHasher
from Services.password_service import PasswordService
from Services.user_service import UserService, ensure_default_admin


class _MemoUserRepo(UserRepository):
    """Dépôt en mémoire qui hérite du vrai UserRepository pour passer isinstance."""

    def __init__(self) -> None:
        self._users: dict[str, User] = {}

    def list_users(self) -> list[User]:
        return list(self._users.values())

    def get_by_id(self, id_user: str) -> User:
        if id_user not in self._users:
            raise UserNotFoundException(f"Utilisateur introuvable : {id_user}")
        return self._users[id_user]

    def get_by_email(self, email: str) -> User:
        target = email.strip().lower()
        for user in self._users.values():
            if user.email.strip().lower() == target:
                return user
        raise UserNotFoundException(f"Email introuvable : {email}")

    def add(self, user: User) -> None:
        self._users[user.id_user] = user

    def update(self, user: User) -> None:
        self._users[user.id_user] = user


class _FakeAuthService(AuthService):
    """Faux AuthService en mémoire pour satisfaire isinstance(auth_service, AuthService)."""

    def __init__(self, user_id: str, role: RoleUser = RoleUser.ADMINISTRATEUR) -> None:
        self.user_id = user_id
        self.role = role
        self.revoked: list[str] = []

    def is_session_active(self, session_id: str) -> bool:
        return bool(session_id and session_id.strip())

    def get_session(self, session_id: str) -> dict[str, str]:
        return {"id_user": self.user_id}

    def get_current_user(self, session_id: str) -> dict[str, object]:
        if not session_id or not session_id.strip():
            raise AuthenticationException("Session invalide.")
        return {"id_user": self.user_id, "role": self.role}

    def revoke_user_sessions(self, user_id: str) -> None:
        self.revoked.append(user_id)


def _fake_hash(password: str) -> str:
    if not isinstance(password, str) or len(password) < 4:
        raise InvalidPasswordException("Mot de passe trop court.")
    return f"hash::{password}"


def _fake_verify(password: str, hashed: str) -> bool:
    return hashed == f"hash::{password}"


class TestUserAndPasswordService(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = _MemoUserRepo()
        self.patch_validate = patch.object(
            PasswordHasher, "validate_password_policy", return_value=None
        )
        self.patch_hash = patch.object(
            PasswordHasher, "hash_password", side_effect=_fake_hash
        )
        self.patch_verify = patch.object(
            PasswordHasher, "verify_password", side_effect=_fake_verify
        )
        self.hasher = PasswordHasher.__new__(PasswordHasher)
        self.patch_validate.start()
        self.patch_hash.start()
        self.patch_verify.start()
        self.user_svc = UserService(self.repo, password_hasher=self.hasher)

    def tearDown(self) -> None:
        self.patch_verify.stop()
        self.patch_hash.stop()
        self.patch_validate.stop()

    def test_tc_usr_01_create_user_ok(self) -> None:
        out = self.user_svc.create_user(
            "Dupont",
            "Jean",
            "1998-03-12",
            "jean@mail.be",
            "Secret123!",
            "+32470112233",
        )
        self.assertTrue(out["success"])
        uid = out["user"]["id_user"]
        self.assertEqual(self.repo._users[uid].password, "hash::Secret123!")

    def test_tc_usr_02_create_user_doublon_email(self) -> None:
        self.user_svc.create_user(
            "Dupont", "Jean", "1998-03-12", "jean@mail.be", "Secret123!", "0470112233"
        )
        with self.assertRaises(UserAlreadyExistsException):
            self.user_svc.create_user(
                "Autre", "Luc", "1998-03-12", "jean@mail.be", "Secret123!", "0470112234"
            )

    def test_tc_usr_03_search_users_par_nom(self) -> None:
        self.user_svc.create_user(
            "Dupont",
            "Jean",
            "1998-03-12",
            "jean@mail.be",
            "Secret123!",
            "0470112233",
            role=RoleUser.BENEVOLE,
        )
        res = self.user_svc.search_users(nom="dup")
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["nom"], "Dupont")

    def test_tc_usr_04_search_users_criteres_vides(self) -> None:
        with self.assertRaises(ValidationException):
            self.user_svc.search_users(nom=None, matricule="  ")

    def test_tc_usr_05_set_user_status_inactif_revoque_sessions(self) -> None:
        admin = Administrateur(
            "ADM-2026-0001",
            "U-ADM",
            "Admin",
            "Root",
            date(1990, 1, 1),
            "admin@mail.be",
            "hash::1234",
            "0470000000",
            "a.png",
        )
        self.repo.add(admin)

        out = self.user_svc.create_user(
            "Dupont",
            "Jean",
            "1998-03-12",
            "jean@mail.be",
            "Secret123!",
            "0470112233",
            role=RoleUser.BENEVOLE,
        )
        uid = out["user"]["id_user"]
        auth = _FakeAuthService(user_id="U-ADM", role=RoleUser.ADMINISTRATEUR)

        res = self.user_svc.set_user_status(
            uid, "INACTIF", admin_id="U-ADM", session_id="s1", auth_service=auth
        )
        self.assertTrue(res["success"])
        self.assertEqual(self.repo._users[uid].statut, StatutUser.INACTIF)
        self.assertEqual(auth.revoked, [uid])

    def test_tc_usr_06_set_user_status_by_matricule(self) -> None:
        benevole = Benevole(
            "BEN-2026-0001",
            "U-BEN",
            "Lea",
            "Martin",
            date(1999, 1, 1),
            "lea@mail.be",
            "hash::1234",
            "0470112233",
            "a.png",
        )
        benevole.statut = StatutUser.INACTIF
        self.repo.add(benevole)

        res = self.user_svc.set_user_status_by_matricule("BEN-2026-0001", "ACTIF")
        self.assertTrue(res["success"])
        self.assertEqual(self.repo._users["U-BEN"].statut, StatutUser.ACTIF)

    def test_tc_usr_07_update_user_profile_tel_vide(self) -> None:
        out = self.user_svc.create_user(
            "Dupont", "Jean", "1998-03-12", "jean@mail.be", "Secret123!", "0470112233"
        )
        uid = out["user"]["id_user"]
        with self.assertRaises(ValidationException):
            self.user_svc.update_user_profile(uid, telephone="   ")

    def test_tc_usr_08_change_password_ok(self) -> None:
        out = self.user_svc.create_user(
            "Dupont", "Jean", "1998-03-12", "jean@mail.be", "Old123!", "0470112233"
        )
        uid = out["user"]["id_user"]
        auth = _FakeAuthService(user_id=uid, role=RoleUser.ADMINISTRATEUR)
        pwd_svc = PasswordService(self.repo, self.hasher, auth)

        res = pwd_svc.change_password("s1", "Old123!", "New123!", "New123!")
        self.assertTrue(res["success"])
        self.assertEqual(self.repo._users[uid].password, "hash::New123!")

    def test_tc_usr_09_change_password_confirmation_differente(self) -> None:
        out = self.user_svc.create_user(
            "Dupont", "Jean", "1998-03-12", "jean@mail.be", "Old123!", "0470112233"
        )
        uid = out["user"]["id_user"]
        auth = _FakeAuthService(user_id=uid, role=RoleUser.ADMINISTRATEUR)
        pwd_svc = PasswordService(self.repo, self.hasher, auth)

        with self.assertRaises(InvalidPasswordException):
            pwd_svc.change_password("s1", "Old123!", "New123!", "Autre!")
        self.assertEqual(self.repo._users[uid].password, "hash::Old123!")

    def test_tc_usr_10_admin_reset_password_non_admin_refuse(self) -> None:
        out = self.user_svc.create_user(
            "Dupont",
            "Jean",
            "1998-03-12",
            "jean@mail.be",
            "Old123!",
            "0470112233",
            role=RoleUser.BENEVOLE,
        )
        uid = out["user"]["id_user"]
        auth = _FakeAuthService(user_id=uid, role=RoleUser.BENEVOLE)
        pwd_svc = PasswordService(self.repo, self.hasher, auth)

        with self.assertRaises(AuthenticationException):
            pwd_svc.admin_reset_password("s1", uid, "Reset1!")

    def test_tc_usr_11_ensure_default_admin_idempotent(self) -> None:
        with patch.object(
            self.user_svc, "_validate_telephone", return_value="0470000000"
        ):
            ensure_default_admin(
                self.user_svc, self.repo, email="admin@gmail.com", password="1234"
            )
            ensure_default_admin(
                self.user_svc, self.repo, email="admin@gmail.com", password="1234"
            )
        self.assertEqual(len(self.repo.list_users()), 1)

    # ----- Cas ajoutes : create_user -----

    def _creer(self, **modifs):
        donnees = {
            "nom": "Dupont",
            "prenom": "Jean",
            "date_naissance": "1998-03-12",
            "email": "jean@mail.be",
            "password": "Secret123!",
            "telephone": "0470112233",
        }
        donnees.update(modifs)
        return self.user_svc.create_user(**donnees)

    def test_tc_usr_12_create_user_profil_et_valeurs_par_defaut(self) -> None:
        out = self._creer(email="Jean.Dupont@Mail.BE")
        stocke = self.repo._users[out["user"]["id_user"]]
        self.assertEqual(stocke.email, "jean.dupont@mail.be")
        self.assertEqual(stocke.statut, StatutUser.ACTIF)
        self.assertIsNone(stocke.image)
        self.assertNotIn("password", out["user"])
        self.assertNotIn("password_hash", out["user"])

    def test_tc_usr_13_create_user_image_fournie(self) -> None:
        out = self._creer(image="img/jean.png")
        stocke = self.repo._users[out["user"]["id_user"]]
        self.assertEqual(stocke.image, "img/jean.png")

    def test_tc_usr_14_create_user_matricule_selon_role(self) -> None:
        for i, role in enumerate((RoleUser.BENEVOLE, RoleUser.ADMINISTRATEUR)):
            with self.subTest(role=role):
                out = self._creer(email=f"role{i}@mail.be", role=role)
                stocke = self.repo._users[out["user"]["id_user"]]
                self.assertTrue(stocke.matricule)

    def test_tc_usr_15_create_user_donnees_invalides(self) -> None:
        cas = [
            {"nom": ""},
            {"prenom": ""},
            {"date_naissance": "pas-une-date"},
            {"email": "lucas.gmail.com"},
            {"telephone": "abc123"},
        ]
        for modifs in cas:
            with self.subTest(**modifs):
                with self.assertRaises(ValidationException):
                    self._creer(**modifs)
                self.assertEqual(self.repo.list_users(), [])

    def test_tc_usr_16_create_user_mot_de_passe_refuse(self) -> None:
        with self.assertRaises(InvalidPasswordException):
            self._creer(password="123")
        self.assertEqual(self.repo.list_users(), [])

    def test_tc_usr_17_create_user_doublon_casse_differente(self) -> None:
        self._creer()
        with self.assertRaises(UserAlreadyExistsException):
            self._creer(email="JEAN@MAIL.BE")
        self.assertEqual(len(self.repo.list_users()), 1)

    def test_tc_usr_18_create_user_erreurs_de_stockage(self) -> None:
        for erreur in ("StorageException", "JsonFormatException"):
            with self.subTest(erreur=erreur):
                type_erreur = getattr(exc, erreur)
                with patch.object(self.repo, "add", side_effect=type_erreur("panne")):
                    with self.assertRaises(type_erreur):
                        self._creer()
                self.assertEqual(self.repo.list_users(), [])

    # ----- Cas ajoutes : admin_reset_password -----

    def _preparer_reset(self):
        """Admin et utilisateur cible, avec le faux AuthService."""
        admin = Administrateur(
            "ADM-2026-0001", "U-ADM", "Admin", "Root", date(1990, 1, 1),
            "admin@mail.be", "hash::Admin123!", "0470000000", "a.png",
        )
        self.repo.add(admin)
        cible = self._creer(password="Ancien123!")["user"]["id_user"]
        auth = _FakeAuthService(user_id="U-ADM", role=RoleUser.ADMINISTRATEUR)
        service = PasswordService(self.repo, self.hasher, auth)
        return admin, cible, auth, "s1", service

    def _verifier_inchange(self, cible) -> None:
        self.assertEqual(self.repo._users[cible].password, "hash::Ancien123!")

    def test_tc_usr_19_admin_reset_password_ok(self) -> None:
        _, cible, _, session, service = self._preparer_reset()
        res = service.admin_reset_password(session, cible, "Reset789!")
        self.assertTrue(res["success"])
        self.assertEqual(res["message"], "Mot de passe réinitialisé avec succès.")
        self.assertEqual(res["id_user"], cible)
        self.assertTrue(res["update_at"])
        self.assertEqual(self.repo._users[cible].password, "hash::Reset789!")

    def test_tc_usr_20_admin_reset_service_auth_absent(self) -> None:
        _, cible, _, session, service = self._preparer_reset()
        service._auth_service = None
        with self.assertRaises(AuthenticationException):
            service.admin_reset_password(session, cible, "Reset789!")
        self._verifier_inchange(cible)

    def test_tc_usr_21_admin_reset_session_vide(self) -> None:
        _, cible, _, _, service = self._preparer_reset()
        with self.assertRaises(AuthenticationException):
            service.admin_reset_password("   ", cible, "Reset789!")
        self._verifier_inchange(cible)

    def test_tc_usr_22_admin_reset_admin_inactif(self) -> None:
        admin, cible, _, session, service = self._preparer_reset()
        admin.statut = StatutUser.INACTIF
        with self.assertRaises(AuthenticationException):
            service.admin_reset_password(session, cible, "Reset789!")
        self._verifier_inchange(cible)

    def test_tc_usr_23_admin_reset_identifiant_admin_vide(self) -> None:
        _, cible, auth, session, service = self._preparer_reset()
        auth.user_id = ""
        with self.assertRaises(AuthenticationException):
            service.admin_reset_password(session, cible, "Reset789!")
        self._verifier_inchange(cible)

    def test_tc_usr_24_admin_reset_cible_vide_ou_inconnue(self) -> None:
        _, cible, _, session, service = self._preparer_reset()
        for valeur, attendu in (("", ValidationException), ("INCONNU", UserNotFoundException)):
            with self.subTest(cible=valeur):
                with self.assertRaises(attendu):
                    service.admin_reset_password(session, valeur, "Reset789!")
                self._verifier_inchange(cible)

    def test_tc_usr_25_admin_reset_mot_de_passe_faible(self) -> None:
        _, cible, _, session, service = self._preparer_reset()
        with self.assertRaises(InvalidPasswordException):
            service.admin_reset_password(session, cible, "123")
        self._verifier_inchange(cible)

    def test_tc_usr_26_admin_reset_echec_mise_a_jour(self) -> None:
        _, cible, _, session, service = self._preparer_reset()
        panne = exc.StorageException("panne")
        with patch.object(self.repo, "update", side_effect=panne):
            with self.assertRaises(exc.StorageException):
                service.admin_reset_password(session, cible, "Reset789!")