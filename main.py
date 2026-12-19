from __future__ import annotations

import logging
from pathlib import Path

from Exceptions.application_exceptions import ApplicationException
from Services.abonnement_service import AbonnementService
from Services.auth_service import AuthService
from Services.emprunt_service import EmpruntService
from Services.formule_abonnement_service import FormuleAbonnementService
from Services.membre_service import MembreService
from Services.password_hasher import PasswordHasher
from Services.password_service import PasswordService
from Services.user_service import UserService, ensure_default_admin
from UI.TUI.textual_app.app import BibliothequeTextualApp

from Repositories.abonnement_repository import AbonnementRepository
from Repositories.formule_abonnement_repository import FormuleAbonnementRepository
from Repositories.membre_Repository import MembreRepository
from Repositories.emprunt_repository import EmpruntRepository
from Repositories.objetRepository import objetRepository
from Repositories.user_repository import UserRepository

logger = logging.getLogger(__name__)


def configure_logging() -> None:
    log_dir = Path("logs")
    log_dir.mkdir(parents=True, exist_ok=True)

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    root_logger.handlers.clear()

    file_handler = logging.FileHandler(log_dir / "app.log", encoding="utf-8")
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    )
    root_logger.addHandler(file_handler)


def build_textual_app(
    data_file: str | Path = Path("data/users.json"),
    membres_file: str | Path = Path("data/membres.json"),
    formules_file: str | Path = Path("data/formules_abonnement.json"),
    abonnements_file: str | Path = Path("data/abonnements.json"),
) -> BibliothequeTextualApp:
    """Instancie les services, garantit l'admin par défaut et retourne l'application Textual."""
    user_repository = UserRepository(data_file)
    hasher = PasswordHasher(min_length=4)
    user_service = UserService(repository=user_repository, password_hasher=hasher)
    auth_service = AuthService(repository=user_repository, password_hasher=hasher)
    password_service = PasswordService(
        repository=user_repository,
        password_hasher=hasher,
        auth_service=auth_service,
    )

    ensure_default_admin(
        user_service=user_service,
        repository=user_repository,
        email="admin@gmail.com",
        password="1234",
    )

    membre_repository = MembreRepository(membres_file)
    formule_repository = FormuleAbonnementRepository(formules_file)
    abonnement_repository = AbonnementRepository(abonnements_file)
    formule_service = FormuleAbonnementService(
        formule_repo=formule_repository,
        auth_service=auth_service,
    )
    membre_service = MembreService(
        membre_repo=membre_repository,
        abonnement_repo=abonnement_repository,
        formule_repo=formule_repository,
        auth_service=auth_service,
    )
    abonnement_service = AbonnementService(
        abonnement_repo=abonnement_repository,
        formule_repo=formule_repository,
        membre_repo=membre_repository,
        auth_service=auth_service,
    )

    app = BibliothequeTextualApp(
        user_service=user_service,
        auth_service=auth_service,
        password_service=password_service,
        membre_service=membre_service,
        formule_service=formule_service,
        abonnement_service=abonnement_service,
    )

    catalogue = objetRepository()
    app.emprunt_service = EmpruntService(
        auth_service=auth_service,
        membre_repo=membre_repository,
        chercher_objet=catalogue.find_objet_by_id,
        sauvegarder_objet=catalogue.sauvegarder_objet,
        abonnement_repo=abonnement_repository,
        formule_repo=formule_repository,
        emprunt_repo=EmpruntRepository(),
    )
    return app


def main() -> int:
    """Point d'entrée principal : lance l'interface Textual."""
    configure_logging()
    try:
        app = build_textual_app()
        app.run()
        return 0
    except ApplicationException as exc:
        logger.error("Erreur applicative interceptée : %s", exc.message)
        print(f"Erreur : {exc.message}")
        return 1
    except Exception:
        logger.exception("Erreur fatale non gérée dans main().")
        print("Une erreur interne inattendue est survenue.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
