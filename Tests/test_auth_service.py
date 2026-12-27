import unittest
from datetime import date
from unittest.mock import patch

from Enums.RoleUser import RoleUser
from Enums.StatutUser import StatutUser
from Exceptions.application_exceptions import (
    AuthenticationException,
    AuthorizationException,
    InvalidPasswordException,
    UserNotFoundException,
    ValidationException,
)
from Models.Administrateur import Administrateur
from Models.Benevole import Benevole
from Models.User import User
from Repositories.user_repository import UserRepository
from Services.auth_service import AuthService
from Services.password_hasher import PasswordHasher


class _MemoUserRepo(UserRepository):
    """Dépôt en mémoire pour tester AuthService sans toucher au JSON."""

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


def _fake_verify(plain_password: str, hashed_password: str) -> bool:
    if hashed_password == "boom":
        raise InvalidPasswordException("Hash corrompu.")
    return hashed_password == f"hash::{plain_password}"


class TestAuthService(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = _MemoUserRepo()
        self.patch_verify = patch.object(
            PasswordHasher, "verify_password", side_effect=_fake_verify
        )
        self.hasher = PasswordHasher.__new__(PasswordHasher)
        self.patch_verify.start()
        self.auth = AuthService(self.repo, password_hasher=self.hasher)

        self.admin = Administrateur(
            "ADM-2026-0001",
            "U-ADM",
            "Admin",
            "Root",
            date(1990, 1, 1),
            "admin@mail.be",
            "hash::Admin123!",
            "0470000001",
            "admin.png",
        )
        self.benevole = Benevole(
            "BEN-2026-0001",
            "U-BEN",
            "Lea",
            "Martin",
            date(1999, 5, 10),
            "lea@mail.be",
            "hash::Ben123!",
            "0470000002",
            "ben.png",
        )
        self.base_user = User(
            "U-USR",
            "Dupont",
            "Jean",
            date(2000, 3, 12),
            "jean@mail.be",
            "hash::Usr123!",
            "0470000003",
            "usr.png",
        )
        self.repo.add(self.admin)
        self.repo.add(self.benevole)
        self.repo.add(self.base_user)

    def tearDown(self) -> None:
        self.patch_verify.stop()

    def test_tc_auth_01_init_repo_invalide(self) -> None:
        with self.assertRaises(ValidationException):
            AuthService(object(), password_hasher=self.hasher)  # type: ignore[arg-type]

    def test_tc_auth_02_get_role_et_is_administrator(self) -> None:
        self.assertEqual(self.auth.get_role(self.admin), RoleUser.ADMINISTRATEUR.value)
        self.assertTrue(self.auth.is_administrator(self.admin))
        self.assertEqual(self.auth.get_role(self.benevole), RoleUser.BENEVOLE.value)
        self.assertFalse(self.auth.is_administrator(self.benevole))
        self.assertEqual(self.auth.get_role(self.base_user), "utilisateur")
        with self.assertRaises(ValidationException):
            self.auth.get_role("pas-un-user")  # type: ignore[arg-type]

    def test_tc_auth_03_login_ok_sans_secret(self) -> None:
        payload = self.auth.login("  ADMIN@MAIL.BE ", "Admin123!")
        self.assertTrue(payload["authenticated"])
        self.assertTrue(payload["is_admin"])
        self.assertEqual(payload["role"], RoleUser.ADMINISTRATEUR.value)
        self.assertIn(payload["session_id"], self.auth._active_sessions)
        self.assertNotIn("password", payload["user"])
        self.assertEqual(payload["user"]["matricule"], "ADM-2026-0001")

    def test_tc_auth_04_login_echec_ne_cree_pas_de_session(self) -> None:
        for email, pwd in [
            ("", "Admin123!"),
            ("inconnu@mail.be", "Admin123!"),
            ("admin@mail.be", "MauvaisMdp"),
        ]:
            with self.assertRaises(AuthenticationException):
                self.auth.login(email, pwd)
        self.assertEqual(self.auth._active_sessions, {})

    def test_tc_auth_05_login_hash_invalide_leve_authentication(self) -> None:
        self.base_user.password = "boom"
        with self.assertRaises(AuthenticationException):
            self.auth.login("jean@mail.be", "Usr123!")
        self.assertEqual(self.auth._active_sessions, {})

    def test_tc_auth_06_login_compte_inactif_refuse(self) -> None:
        self.benevole.statut = StatutUser.INACTIF
        with self.assertRaises(AuthenticationException):
            self.auth.login("lea@mail.be", "Ben123!")
        self.assertEqual(self.auth._active_sessions, {})

    def test_tc_auth_07_get_current_user_purge_si_inactif_ou_supprime(self) -> None:
        sid_ben = self.auth.login("lea@mail.be", "Ben123!")["session_id"]
        self.assertEqual(self.auth.get_current_user(sid_ben).id_user, "U-BEN")

        self.benevole.statut = StatutUser.INACTIF
        with self.assertRaises(AuthenticationException):
            self.auth.get_current_user(sid_ben)
        self.assertNotIn(sid_ben, self.auth._active_sessions)

        sid_usr = self.auth.login("jean@mail.be", "Usr123!")["session_id"]
        self.repo._users.pop("U-USR")
        with self.assertRaises(AuthenticationException):
            self.auth.get_current_user(sid_usr)
        self.assertNotIn(sid_usr, self.auth._active_sessions)

    def test_tc_auth_08_logout_ok_et_validation(self) -> None:
        sid = self.auth.login("jean@mail.be", "Usr123!")["session_id"]
        self.auth.logout(sid)
        self.assertNotIn(sid, self.auth._active_sessions)
        # Idempotent si session déjà fermée
        self.auth.logout(sid)
        with self.assertRaises(ValidationException):
            self.auth.logout("   ")

    def test_tc_auth_09_get_authenticated_user_et_utilisateur_supprime(self) -> None:
        sid = self.auth.login("jean@mail.be", "Usr123!")["session_id"]
        self.assertEqual(self.auth.get_authenticated_user(sid).id_user, "U-USR")

        self.repo._users.pop("U-USR")
        with self.assertRaises(UserNotFoundException):
            self.auth.get_authenticated_user(sid)

    def test_tc_auth_10_require_administrator_autorise_et_refuse(self) -> None:
        sid_admin = self.auth.login("admin@mail.be", "Admin123!")["session_id"]
        sid_ben = self.auth.login("lea@mail.be", "Ben123!")["session_id"]

        admin = self.auth.require_administrator(sid_admin)
        self.assertEqual(admin.id_user, "U-ADM")

        with self.assertRaises(AuthorizationException):
            self.auth.require_administrator(sid_ben)