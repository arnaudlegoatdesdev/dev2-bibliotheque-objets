from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class GuiSession:
    id_session: str | None = None
    matricule: str = ""
    role: str = ""


@dataclass
class GuiServices:
    user_service: Any = None
    auth_service: Any = None
    password_service: Any = None
    membre_service: Any = None
    formule_service: Any = None
    abonnement_service: Any = None
    type_objet_service: Any = None
    objet_service: Any = None
    emprunt_service: Any = None
    reservation_service: Any = None
    sauvegarde_service: Any = None
    categorie_valeur_service: Any = None
    facture_service: Any = None
    statistiques_service: Any = None
    notification_service: Any = None