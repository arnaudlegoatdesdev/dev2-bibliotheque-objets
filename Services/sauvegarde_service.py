from __future__ import annotations

import os
import re
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from Exceptions.application_exceptions import ValidationException
from Models.Sauvegarde import Sauvegarde
from Repositories.sauvegarde_repository import SauvegardeRepository
from Services.auth_service import AuthService
from Services.id_generator import next_prefixed_id


def _resoudre_dossier_cible(url: str) -> Path:
    valeur = (url or "").strip()
    if not valeur:
        raise ValidationException("L'URL de destination est obligatoire.")

    parsed = urlparse(valeur)
    if parsed.scheme in ("http", "https"):
        raise ValidationException(
            "La copie des fichiers JSON nécessite un dossier local ou une URL file://."
        )

    if parsed.scheme == "file":
        chemin = unquote(parsed.path)
        # Gestion des chemins Windows sous forme file:///C:/...
        if len(chemin) >= 3 and chemin[0] == "/" and chemin[2] == ":":
            chemin = chemin[1:]
        cible = Path(chemin)
    else:
        cible = Path(valeur)

    return cible

def _slug_titre(titre: str | None) -> str:
    if not titre:
        return ""
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", titre.strip()).strip("_").lower()
    return slug[:30]


def _construire_dossier_sauvegarde(
    destination: Path,
    horodatage: datetime,
    titre: str | None = None,
    id_sauvegarde: str | None = None,
) -> Path:
    stamp = horodatage.strftime("%Y-%m-%d_%H-%M-%S")
    parties = ["sauvegarde", stamp]
    if id_sauvegarde:
        parties.append(str(id_sauvegarde).strip())
    slug = _slug_titre(titre)
    if slug:
        parties.append(slug)

    dossier = destination / "_".join(parties)
    # Évite toute collision si deux sauvegardes tombent dans la même seconde
    if dossier.exists():
        index = 2
        while (destination / f"{dossier.name}_{index}").exists():
            index += 1
        dossier = destination / f"{dossier.name}_{index}"

    dossier.mkdir(parents=True, exist_ok=True)
    return dossier


class SauvegardeService:
    def __init__(
        self,
        *,
        sauvegarde_repo: SauvegardeRepository,
        auth_service: AuthService,
        dossier_data: str | Path = "Data",
        maintenant=datetime.now,
    ) -> None:
        self._repo = sauvegarde_repo
        self._auth = auth_service
        self._dossier_data = Path(dossier_data)
        self._maintenant = maintenant

    def _matricule(self, id_session: str) -> str:
        utilisateur = self._auth.get_authenticated_user(id_session)
        matricule = getattr(utilisateur, "matricule", None) or getattr(
            utilisateur, "matricule_admin", None
        )
        if not isinstance(matricule, str) or not matricule.strip():
            raise ValidationException("Matricule du bénévole introuvable.")
        return matricule.strip().upper()

    def _copier_json_data(
            self,
            destination: Path,
            *,
            horodatage: datetime | None = None,
            titre: str | None = None,
            id_sauvegarde: str | None = None,
    ) -> tuple[Path, list[Path]]:
        if not self._dossier_data.exists() or not self._dossier_data.is_dir():
            raise ValidationException(
                f"Le dossier de données '{self._dossier_data}' est introuvable."
            )

        fichiers_json = sorted(
            f
            for f in self._dossier_data.iterdir()
            if f.is_file()
            and f.suffix.lower() == ".json"
            and not f.name.startswith(".")
            and f.name != self._repo.fichier.name
        )

        now = self._maintenant() if horodatage is None else horodatage
        dossier_cible = _construire_dossier_sauvegarde(
            destination=destination,
            horodatage=now,
            titre=titre,
            id_sauvegarde=id_sauvegarde,
        )
        copies: list[Path] = []

        for source in fichiers_json:
            cible = dossier_cible / source.name
            fd, tmp_str = tempfile.mkstemp(
                prefix=f".{source.name}.",
                suffix=".tmp",
                dir=str(dossier_cible),
            )
            os.close(fd)
            tmp_path = Path(tmp_str)
            try:
                shutil.copy2(source, tmp_path)
                os.replace(tmp_path, cible)
                copies.append(cible)
            except Exception as exc:
                tmp_path.unlink(missing_ok=True)
                raise ValidationException(
                    f"Échec de la copie de {source.name} vers {dossier_cible}."
                ) from exc

        return dossier_cible, copies

    def lister(self) -> list[Sauvegarde]:
        return self._repo.lister()

    def consulter(self, id_sauvegarde: Any) -> Sauvegarde:
        sauvegarde = self._repo.get_by_id(id_sauvegarde)
        if sauvegarde is None:
            raise ValidationException("Sauvegarde introuvable.")
        return sauvegarde

    def creer_et_executer_sauvegarde(
        self,
        *,
        titre: str,
        description: str,
        url: str,
        id_session: str,
    ) -> Sauvegarde :
        matricule = self._matricule(id_session)
        now = self._maintenant()
        destination = _resoudre_dossier_cible(url)

        copies = self._copier_json_data(destination)

        existants = [s.id_sauvegarde for s in self._repo.lister()]
        nouvel_id = str(next_prefixed_id("SVG", existants))

        sauvegarde = Sauvegarde(
            id_sauvegarde=nouvel_id,
            titre=titre,
            description=description,
            date=now,
            url=url,
            id_benevole=matricule,
            create_at=now,
            update_at=now,
        )
        self._repo.enregistrer(sauvegarde)
        return sauvegarde

    def reexecuter_sauvegarde(self, id_sauvegarde: Any) -> Sauvegarde:
        sauvegarde = self.consulter(id_sauvegarde)
        destination = _resoudre_dossier_cible(sauvegarde.url)
        copies = self._copier_json_data(destination)

        now = self._maintenant()
        sauvegarde.date = now
        sauvegarde.update_at = now
        self._repo.enregistrer(sauvegarde)
        return sauvegarde