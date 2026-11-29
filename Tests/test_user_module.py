from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from Enums.RoleUser import RoleUser
from Enums.StatutUser import StatutUser
from Exceptions.application_exceptions import (
    AdministratorRequiredException,
    AuthenticationException,
    InvalidPasswordException,
    JsonFormatException,
    StorageException,
    UserAlreadyExistsException,
    UserNotFoundException,
    ValidationException,
)
from Repositories.user_repository import UserRepository
from Services.auth_service import AuthService
from Services.password_hasher import PasswordHasher
from Services.password_service import PasswordService
from Services.user_service import UserService


class TestUserModule(unittest.TestCase):
    """Tests simples pour les utilisateurs, l'authentification et les mots de passe."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.json_path = Path(self.temp_dir.name) / "users_test.json"

        self.repo = UserRepository(self.json_path)
        self.hasher = PasswordHasher(min_length=8)
        self.user_service = UserService(self.repo, self.hasher)
        self.auth_service = AuthService(self.repo, self.hasher)
        self.password_service = PasswordService(
            self.repo,
            self.hasher,
            self.auth_service,
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _creer_user(
        self,
        email: str = "alice@example.com",
        password: str = "MotDePasse123!",
        nom: str = "Dupont",
        prenom: str = "Alice",
        telephone: str = "0470112233",
        image: str = "avatars/alice.png",
        role: RoleUser | None = None,
    ) -> dict:
        res = self.user_service.create_user(
            nom=nom,
            prenom=prenom,
            date_naissance=date(2000, 5, 14),
            email=email,
            password=password,
            telephone=telephone,
            image=image,
            role=role,
        )
        return res["user"]

    def _login(self, email: str, password: str) -> str:
        res = self.auth_service.login(email, password)
        return res["session_id"]

    # --- 1. Création d'utilisateur ---

    def test_creation_ok_et_mot_de_passe_hache(self) -> None:
        res = self.user_service.create_user(
            nom="Martin",
            prenom="Lucas",
            date_naissance="1999-03-10",
            email="Lucas.Martin@Example.com",
            password="SecretPass2026!",
            telephone="0471223344",
            image="img/lucas.png",
        )

        self.assertTrue(res["success"])
        user = res["user"]
        self.assertEqual(user["email"], "lucas.martin@example.com")
        self.assertEqual(user["statut"], StatutUser.ACTIF)
        self.assertNotIn("password", user)

        data = json.loads(self.json_path.read_text(encoding="utf-8"))
        self.assertEqual(len(data), 1)
        self.assertNotEqual(data[0]["password"], "SecretPass2026!")

    def test_matricules_et_ids_differents(self) -> None:
        admin = self._creer_user(email="admin@example.com", role=RoleUser.ADMINISTRATEUR)
        benevole = self._creer_user(email="ben@example.com", role=RoleUser.BENEVOLE)

        self.assertNotEqual(admin["id_user"], benevole["id_user"])
        self.assertNotEqual(admin["matricule"], benevole["matricule"])
        self.assertTrue(str(admin["matricule"]).startswith("ADM-"))
        self.assertTrue(str(benevole["matricule"]).startswith("BEN-"))

    def test_creation_email_deja_pris(self) -> None:
        self._creer_user(email="doublon@example.com")

        with self.assertRaises(UserAlreadyExistsException):
            self._creer_user(email="DOUBLON@example.com")

    def test_creation_champ_manquant(self) -> None:
        with self.assertRaises(ValidationException):
            self.user_service.create_user(
                nom="",
                prenom="Alice",
                date_naissance=date(2000, 1, 1),
                email="alice@example.com",
                password="Password123!",
                telephone="0470000000",
                image="img/a.png",
            )

    # --- 2. Connexion ---

    def test_login_ok(self) -> None:
        user = self._creer_user(email="auth@example.com", password="ValidPassword99")
        session = self.auth_service.login("auth@example.com", "ValidPassword99")

        self.assertTrue(session["authenticated"])
        self.assertTrue(bool(session["session_id"]))
        self.assertEqual(session["user"]["id_user"], user["id_user"])
        self.assertNotIn("password", session["user"])

    def test_login_erreurs(self) -> None:
        self._creer_user(email="user@example.com", password="CorrectPassword1")

        # Mauvais mot de passe
        with self.assertRaises(AuthenticationException):
            self.auth_service.login("user@example.com", "FauxMotDePasse")

        # Email inconnu
        with self.assertRaises(AuthenticationException):
            self.auth_service.login("inconnu@example.com", "CorrectPassword1")

        # Compte inactif
        inactif = self._creer_user(email="inactif@example.com", password="Password123!")
        entite = self.repo.get_by_id(inactif["id_user"])
        entite.statut = StatutUser.INACTIF
        self.repo.update(entite)

        with self.assertRaises(AuthenticationException):
            self.auth_service.login("inactif@example.com", "Password123!")

    # --- 3. Modification téléphone et image ---

    def test_modifier_telephone_et_image(self) -> None:
        user = self._creer_user(
            email="profil@example.com",
            nom="Durand",
            telephone="0470111111",
            image="ancien.png",
        )
        session_id = self._login("profil@example.com", "MotDePasse123!")

        res = self.user_service.update_user_profile(
            id_user=user["id_user"],
            telephone="0470999999",
            image="nouveau.png",
            session_id=session_id,
            auth_service=self.auth_service,
        )

        self.assertTrue(res["success"])
        maj = self.repo.get_by_id(user["id_user"])
        self.assertEqual(maj.telephone, "0470999999")
        self.assertEqual(maj.image, "nouveau.png")
        # Le nom ne doit pas changer
        self.assertEqual(maj.nom, "Durand")

    # --- 4. Changement de mot de passe ---

    def test_changer_mot_de_passe_ok(self) -> None:
        self._creer_user(email="pw@example.com", password="OldPassword123")
        session_id = self._login("pw@example.com", "OldPassword123")

        res = self.password_service.change_password(
            session_id=session_id,
            current_password="OldPassword123",
            new_password="NewPassword456",
            confirm_password="NewPassword456",
        )
        self.assertTrue(res["success"])

        # L'ancien mot de passe ne marche plus, le nouveau marche
        with self.assertRaises(AuthenticationException):
            self.auth_service.login("pw@example.com", "OldPassword123")

        nouvelle_session = self.auth_service.login("pw@example.com", "NewPassword456")
        self.assertTrue(nouvelle_session["authenticated"])

    def test_changer_mot_de_passe_erreurs(self) -> None:
        self._creer_user(email="pwerr@example.com", password="ValidPassword123")
        session_id = self._login("pwerr@example.com", "ValidPassword123")

        # Mot de passe actuel faux
        with self.assertRaises(InvalidPasswordException):
            self.password_service.change_password(
                session_id=session_id,
                current_password="MauvaisActuel",
                new_password="NewPassword456",
                confirm_password="NewPassword456",
            )

        # Confirmation différente
        with self.assertRaises(InvalidPasswordException):
            self.password_service.change_password(
                session_id=session_id,
                current_password="ValidPassword123",
                new_password="NewPassword456",
                confirm_password="AutrePassword456",
            )

        # Mot de passe trop court
        with self.assertRaises(InvalidPasswordException):
            self.password_service.change_password(
                session_id=session_id,
                current_password="ValidPassword123",
                new_password="123",
                confirm_password="123",
            )

    # --- 5. Reset mot de passe par admin ---

    def test_admin_reset_mot_de_passe_ok(self) -> None:
        self._creer_user(
            email="admin@example.com",
            password="AdminPassword123",
            role=RoleUser.ADMINISTRATEUR,
        )
        cible = self._creer_user(
            email="cible@example.com",
            password="AncienPassword123",
            role=RoleUser.BENEVOLE,
        )
        admin_session = self._login("admin@example.com", "AdminPassword123")

        res = self.password_service.admin_reset_password(
            session_id=admin_session,
            target_user_id=cible["id_user"],
            new_password="ResetPassword789",
        )
        self.assertTrue(res["success"])

        with self.assertRaises(AuthenticationException):
            self.auth_service.login("cible@example.com", "AncienPassword123")

        session_cible = self.auth_service.login("cible@example.com", "ResetPassword789")
        self.assertTrue(session_cible["authenticated"])

    def test_admin_reset_erreurs(self) -> None:
        self._creer_user(
            email="ben@example.com",
            password="BenPassword123",
            role=RoleUser.BENEVOLE,
        )
        self._creer_user(
            email="admin@example.com",
            password="AdminPassword123",
            role=RoleUser.ADMINISTRATEUR,
        )
        cible = self._creer_user(
            email="cible@example.com",
            password="CiblePassword123",
            role=RoleUser.BENEVOLE,
        )

        ben_session = self._login("ben@example.com", "BenPassword123")
        admin_session = self._login("admin@example.com", "AdminPassword123")

        # Bénévole interdit
        with self.assertRaises(AuthenticationException):
            self.password_service.admin_reset_password(
                session_id=ben_session,
                target_user_id=cible["id_user"],
                new_password="NewPassword123",
            )

        # Cible introuvable
        with self.assertRaises(UserNotFoundException):
            self.password_service.admin_reset_password(
                session_id=admin_session,
                target_user_id="id-inexistant",
                new_password="NewPassword123",
            )

    # --- 6. Activation et désactivation par matricule ---

    def test_activer_et_desactiver_par_matricule(self) -> None:
        admin = self._creer_user(
            email="admin@example.com",
            password="AdminPassword123",
            role=RoleUser.ADMINISTRATEUR,
        )
        cible = self._creer_user(
            email="membre@example.com",
            password="MembrePassword123",
            role=RoleUser.BENEVOLE,
        )
        admin_session = self._login("admin@example.com", "AdminPassword123")
        matricule_cible = str(cible.get("matricule") or "")

        # Désactiver
        res_off = self.user_service.set_user_status_by_matricule(
            matricule=matricule_cible,
            statut=StatutUser.INACTIF,
            admin_id=admin["id_user"],
            session_id=admin_session,
            auth_service=self.auth_service,
        )
        self.assertTrue(res_off["success"])
        self.assertEqual(self.repo.get_by_id(cible["id_user"]).statut, StatutUser.INACTIF)

        with self.assertRaises(AuthenticationException):
            self.auth_service.login("membre@example.com", "MembrePassword123")

        # Réactiver
        res_on = self.user_service.set_user_status_by_matricule(
            matricule=matricule_cible.lower(),
            statut=StatutUser.ACTIF,
            admin_id=admin["id_user"],
            session_id=admin_session,
            auth_service=self.auth_service,
        )
        self.assertTrue(res_on["success"])
        self.assertEqual(self.repo.get_by_id(cible["id_user"]).statut, StatutUser.ACTIF)
        self.assertTrue(
            self.auth_service.login("membre@example.com", "MembrePassword123")["authenticated"]
        )

    def test_statut_matricule_erreurs(self) -> None:
        admin = self._creer_user(
            email="admin@example.com",
            password="AdminPassword123",
            role=RoleUser.ADMINISTRATEUR,
        )
        benevole = self._creer_user(
            email="ben@example.com",
            password="BenPassword123",
            role=RoleUser.BENEVOLE,
        )
        cible = self._creer_user(
            email="cible@example.com",
            password="CiblePassword123",
            role=RoleUser.BENEVOLE,
        )

        admin_session = self._login("admin@example.com", "AdminPassword123")
        ben_session = self._login("ben@example.com", "BenPassword123")
        matricule_cible = str(cible.get("matricule") or "")

        with self.assertRaises(UserNotFoundException):
            self.user_service.set_user_status_by_matricule(
                matricule="BEN-9999-9999",
                statut=StatutUser.INACTIF,
                admin_id=admin["id_user"],
                session_id=admin_session,
                auth_service=self.auth_service,
            )

        with self.assertRaises(ValidationException):
            self.user_service.set_user_status_by_matricule(
                matricule="  ",
                statut=StatutUser.INACTIF,
                admin_id=admin["id_user"],
                session_id=admin_session,
                auth_service=self.auth_service,
            )

        with self.assertRaises(AdministratorRequiredException):
            self.user_service.set_user_status_by_matricule(
                matricule=matricule_cible,
                statut=StatutUser.INACTIF,
                admin_id=benevole["id_user"],
                session_id=ben_session,
                auth_service=self.auth_service,
            )

    # --- 7. Fichier JSON et exceptions ---

    def test_fichier_manquant_recree_auto(self) -> None:
        self.json_path.unlink()
        users = self.repo.list_users()
        self.assertEqual(users, [])
        self.assertTrue(self.json_path.exists())

    def test_json_vide_ou_invalide(self) -> None:
        self.json_path.write_text("", encoding="utf-8")
        with self.assertRaises(JsonFormatException):
            self.repo.list_users()

        self.json_path.write_text("{pas du json", encoding="utf-8")
        with self.assertRaises(JsonFormatException):
            self.repo.list_users()

    def test_erreur_ecriture_disque(self) -> None:
        with patch("os.replace", side_effect=OSError("Erreur disque")):
            with self.assertRaises(StorageException):
                self._creer_user(email="disque@example.com")


if __name__ == "__main__":
    unittest.main()