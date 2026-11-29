from __future__ import annotations

import logging
from pathlib import Path

from Exceptions.application_exceptions import ApplicationException
from Repositories.user_repository import UserRepository
from Services.auth_service import AuthService
from Services.password_hasher import PasswordHasher
from Services.password_service import PasswordService
from Services.user_service import UserService, ensure_default_admin
from UI.TUI.textual_app.app import BibliothequeTextualApp


logger = logging.getLogger(__name__)


def configure_logging() -> None:
    """Envoie les logs dans logs/app.log afin de ne pas polluer l'interface Textual."""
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
) -> BibliothequeTextualApp:
    """Instancie les services, garantit l'admin par défaut et retourne l'application Textual."""
    repository = UserRepository(data_file)
    hasher = PasswordHasher(min_length=4)
    user_service = UserService(repository=repository, password_hasher=hasher)
    auth_service = AuthService(repository=repository, password_hasher=hasher)
    password_service = PasswordService(
        repository=repository,
        password_hasher=hasher,
        auth_service=auth_service,
    )

    ensure_default_admin(
        user_service=user_service,
        repository=repository,
        email="admin@gmail.com",
        password="1234",
    )

    return BibliothequeTextualApp(
        user_service=user_service,
        auth_service=auth_service,
        password_service=password_service,
    )


def main() -> int:
    """Point d'entrée principal : lance l'interface Textual."""
    configure_logging()
    try:
        app = build_textual_app(Path("data/users.json"))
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