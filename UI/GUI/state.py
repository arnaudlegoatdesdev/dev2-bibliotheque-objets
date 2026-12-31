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
    user_service: Any
    auth_service: Any
    password_service: Any
    membre_service: Any
    formule_service: Any
    abonnement_service: Any
    type_objet_service: Any
    objet_service: Any
    emprunt_service: Any
    reservation_service: Any
    sauvegarde_service: Any
    categorie_valeur_service: Any
    facture_service: Any
    statistiques_service: Any
    notification_service: Any