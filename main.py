from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path
from typing import Literal

from Exceptions.application_exceptions import ApplicationException
from Repositories.abonnement_repository import AbonnementRepository
from Repositories.categorie_valeur_repository import CategorieValeurRepository
from Repositories.emprunt_repository import EmpruntRepository
from Repositories.formule_abonnement_repository import FormuleAbonnementRepository
from Repositories.membre_Repository import MembreRepository
from Repositories.objetRepository import ObjetRepository
from Repositories.reservation_repository import ReservationRepository
from Repositories.sauvegarde_repository import SauvegardeRepository
from Repositories.type_objet_repository import TypeObjetRepository
from Repositories.user_repository import UserRepository
from Services.ObjetService import ObjetService
from Services.abonnement_service import AbonnementService
from Services.auth_service import AuthService
from Services.categorie_valeur_service import CategorieValeurService
from Services.emprunt_service import EmpruntService
from Services.facture_emprunt_service import FactureEmpruntService
from Services.formule_abonnement_service import FormuleAbonnementService
from Services.membre_service import MembreService
from Services.notification_service import NotificationService
from Services.password_hasher import PasswordHasher
from Services.password_service import PasswordService
from Services.reservation_service import ReservationService
from Services.sauvegarde_service import SauvegardeService
from Services.statistiques_service import StatistiquesService
from Services.type_objet_service import TypeObjetService
from Services.user_service import UserService, ensure_default_admin
from UI.GUI.app import run_gui_app
from UI.GUI.state import GuiServices
from UI.TUI.textual_app.app import BibliothequeTextualApp

logger = logging.getLogger(__name__)

UiMode = Literal["gui", "tui"]


def configure_logging() -> None:
    """Configure la journalisation fichier dans logs/app.log."""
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


def build_services(
    data_file: str | Path = Path("data/users.json"),
    membres_file: str | Path = Path("data/membres.json"),
    formules_file: str | Path = Path("data/formules_abonnement.json"),
    abonnements_file: str | Path = Path("data/abonnements.json"),
    categories_valeur_file: str | Path = Path("data/categories_valeur.json"),
    types_objet_file: str | Path = Path("data/types_objet.json"),
    objets_file: str | Path = Path("data/objets.json"),
    emprunts_file: str | Path = Path("data/emprunts.json"),
    reservations_file: str | Path = Path("data/reservations.json"),
    sauvegardes_file: str | Path = Path("data/sauvegardes.json"),
    dossier_data: str | Path = Path("data"),
    types_fete: set[str] | list[str] | tuple[str, ...] = (),
) -> GuiServices:
    """Instancie les repositories et services, garantit l'admin par defaut."""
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
    categorie_valeur_repository = CategorieValeurRepository(categories_valeur_file)
    type_objet_repository = TypeObjetRepository(types_objet_file)
    objet_repository = ObjetRepository(objets_file)
    emprunt_repository = EmpruntRepository(emprunts_file)
    reservation_repository = ReservationRepository(reservations_file)
    sauvegarde_repository = SauvegardeRepository(sauvegardes_file)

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
    categorie_valeur_service = CategorieValeurService(
        categorie_repo=categorie_valeur_repository,
        auth_service=auth_service,
    )
    type_objet_service = TypeObjetService(
        type_objet_repo=type_objet_repository,
        auth_service=auth_service,
    )
    objet_service = ObjetService(
        objet_repo=objet_repository,
        type_objet_repo=type_objet_repository,
        categorie_repo=categorie_valeur_repository,
        auth_service=auth_service,
    )
    emprunt_service = EmpruntService(
        auth_service=auth_service,
        emprunt_repo=emprunt_repository,
        abonnement_service=abonnement_service,
        formule_service=formule_service,
        objet_service=objet_service,
        objet_repo=objet_repository,
        reservation_repo=reservation_repository,
        categorie_repo=categorie_valeur_repository,
    )

    notification_service = NotificationService(
        membre_source=membre_service,
        objet_source=objet_service,
    )

    reservation_service = ReservationService(
        reservation_repo=reservation_repository,
        emprunt_repo=emprunt_repository,
        emprunt_service=emprunt_service,
        objet_repo=objet_repository,
        membre_repo=membre_repository,
        abonnement_repo=abonnement_repository,
        auth_service=auth_service,
        types_fete=types_fete,
        type_objet_repo=type_objet_repository,
        notification_service=notification_service,
    )
    sauvegarde_service = SauvegardeService(
        sauvegarde_repo=sauvegarde_repository,
        auth_service=auth_service,
        dossier_data=dossier_data,
    )

    facture_service = FactureEmpruntService(
        membre_source=membre_service,
        objet_source=objet_service,
        user_source=user_service,
    )
    statistiques_service = StatistiquesService(
        membre_source=membre_service,
        objet_source=objet_service,
        reservation_source=reservation_service,
        emprunt_source=emprunt_service,
        abonnement_source=abonnement_service,
        formule_source=formule_service,
        user_source=user_service,
    )

    return GuiServices(
        user_service=user_service,
        auth_service=auth_service,
        password_service=password_service,
        membre_service=membre_service,
        formule_service=formule_service,
        abonnement_service=abonnement_service,
        type_objet_service=type_objet_service,
        objet_service=objet_service,
        emprunt_service=emprunt_service,
        reservation_service=reservation_service,
        sauvegarde_service=sauvegarde_service,
        categorie_valeur_service=categorie_valeur_service,
        facture_service=facture_service,
        statistiques_service=statistiques_service,
        notification_service=notification_service,
    )


def build_textual_app(
    data_file: str | Path = Path("data/users.json"),
    membres_file: str | Path = Path("data/membres.json"),
    formules_file: str | Path = Path("data/formules_abonnement.json"),
    abonnements_file: str | Path = Path("data/abonnements.json"),
    categories_valeur_file: str | Path = Path("data/categories_valeur.json"),
    types_objet_file: str | Path = Path("data/types_objet.json"),
    objets_file: str | Path = Path("data/objets.json"),
    emprunts_file: str | Path = Path("data/emprunts.json"),
    reservations_file: str | Path = Path("data/reservations.json"),
    sauvegardes_file: str | Path = Path("data/sauvegardes.json"),
    dossier_data: str | Path = Path("data"),
    types_fete: set[str] | list[str] | tuple[str, ...] = (),
    services: GuiServices | None = None,
) -> BibliothequeTextualApp:
    """Retourne l'application Textual branchee sur les services partages."""
    active_services = services or build_services(
        data_file=data_file,
        membres_file=membres_file,
        formules_file=formules_file,
        abonnements_file=abonnements_file,
        categories_valeur_file=categories_valeur_file,
        types_objet_file=types_objet_file,
        objets_file=objets_file,
        emprunts_file=emprunts_file,
        reservations_file=reservations_file,
        sauvegardes_file=sauvegardes_file,
        dossier_data=dossier_data,
        types_fete=types_fete,
    )
    return BibliothequeTextualApp(
        user_service=active_services.user_service,
        auth_service=active_services.auth_service,
        password_service=active_services.password_service,
        membre_service=active_services.membre_service,
        formule_service=active_services.formule_service,
        abonnement_service=active_services.abonnement_service,
        type_objet_service=active_services.type_objet_service,
        objet_service=active_services.objet_service,
        emprunt_service=active_services.emprunt_service,
        reservation_service=active_services.reservation_service,
        sauvegarde_service=active_services.sauvegarde_service,
        categorie_valeur_service=active_services.categorie_valeur_service,
        facture_service=active_services.facture_service,
        statistiques_service=active_services.statistiques_service,
        notification_service=active_services.notification_service,
    )


def run_gui(services: GuiServices | None = None) -> None:
    """Lance l'interface graphique Tkinter."""
    active_services = services or build_services()
    run_gui_app(services=active_services)


def run_tui(services: GuiServices | None = None) -> None:
    """Lance l'interface terminal Textual."""
    app = build_textual_app(services=services)
    app.run()


def _prompt_ui_mode(default_mode: Literal["gui", "tui"] = "gui") -> UiMode:
    """Demande interactivement quelle interface lancer."""
    if not sys.stdin or not sys.stdin.isatty():
        return default_mode

    print("\nChoisissez l'interface a lancer :")
    print("  1) GUI (Tkinter)")
    print("  2) TUI (Textual)")

    choices: dict[str, UiMode] = {
        "1": "gui",
        "gui": "gui",
        "tkinter": "gui",
        "2": "tui",
        "tui": "tui",
        "textual": "tui",
    }

    while True:
        try:
            raw = input(f"Votre choix [1/2, defaut={default_mode}]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return default_mode

        if not raw:
            return default_mode
        if raw in choices:
            return choices[raw]
        print("Choix invalide. Entrez 1 (GUI) ou 2 (TUI).")


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    env_mode = (os.getenv("APP_UI") or os.getenv("UI_MODE") or "").strip().lower()
    default_ui = env_mode if env_mode in {"gui", "tui"} else "ask"

    parser = argparse.ArgumentParser(
        description="Bibliotheque d'objets - GUI (Tkinter) / TUI (Textual)"
    )
    parser.add_argument(
        "--ui",
        choices=("ask", "gui", "tui"),
        default=default_ui,
        help=(
            "Interface a lancer : 'gui' (Tkinter), 'tui' (Textual) "
            "ou 'ask' (choix interactif au lancement). Defaut : ask."
        ),
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Point d'entree principal : demande GUI/TUI ou utilise --ui / APP_UI."""
    configure_logging()
    args = _parse_args(argv)

    try:
        selected_ui: UiMode = (
            _prompt_ui_mode(default_mode="gui") if args.ui == "ask" else args.ui
        )
        services = build_services()
        if selected_ui == "tui":
            run_tui(services)
        else:
            run_gui(services)
        return 0
    except ApplicationException as exc:
        logger.error("Erreur applicative interceptee : %s", exc.message)
        print(f"Erreur : {exc.message}")
        return 1
    except Exception:
        logger.exception("Erreur fatale non geree dans main().")
        print("Une erreur interne inattendue est survenue.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())