from __future__ import annotations

import json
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

    def _resoudre_dossier_restauration(
        self,
        sauvegarde: Sauvegarde,
        dossier_archive: str | Path | None = None,
    ) -> Path:
        if dossier_archive is not None:
            candidat = _resoudre_dossier_cible(str(dossier_archive))
            if not candidat.exists() or not candidat.is_dir():
                raise ValidationException(
                    f"Le dossier d'archive '{candidat}' est introuvable."
                )
            return candidat

        base = _resoudre_dossier_cible(sauvegarde.url)
        if not base.exists() or not base.is_dir():
            raise ValidationException(
                f"Le dossier de sauvegarde '{base}' est introuvable."
            )

        # Si l'URL pointe déjà vers un dossier contenant directement des JSON de sauvegarde
        if base.name.startswith("sauvegarde_"):
            return base

        prefixe_id = f"_{sauvegarde.id_sauvegarde}_"
        dossiers_correspondants = [
            d
            for d in base.iterdir()
            if d.is_dir() and d.name.startswith("sauvegarde_") and prefixe_id in d.name
        ]
        if dossiers_correspondants:
            return max(dossiers_correspondants, key=lambda d: (d.name, d.stat().st_mtime))

        dossiers_sauvegarde = [
            d for d in base.iterdir() if d.is_dir() and d.name.startswith("sauvegarde_")
        ]
        if dossiers_sauvegarde:
            return max(dossiers_sauvegarde, key=lambda d: (d.name, d.stat().st_mtime))

        return base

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
    ) -> Sauvegarde:
        titre_clean = (titre or "").strip()
        if not titre_clean:
            raise ValidationException("Le titre de la sauvegarde est obligatoire.")

        matricule = self._matricule(id_session)
        now = self._maintenant()
        destination = _resoudre_dossier_cible(url)

        existants = [s.id_sauvegarde for s in self._repo.lister()]
        nouvel_id = str(next_prefixed_id("SVG", existants))

        self._copier_json_data(
            destination,
            horodatage=now,
            titre=titre_clean,
            id_sauvegarde=nouvel_id,
        )

        sauvegarde = Sauvegarde(
            id_sauvegarde=nouvel_id,
            titre=titre_clean,
            description=(description or "").strip(),
            date=now,
            url=url.strip(),
            id_benevole=matricule,
            create_at=now,
            update_at=now,
        )
        self._repo.enregistrer(sauvegarde)
        return sauvegarde

    def reexecuter_sauvegarde(self, id_sauvegarde: Any) -> Sauvegarde:
        sauvegarde = self.consulter(id_sauvegarde)
        destination = _resoudre_dossier_cible(sauvegarde.url)
        now = self._maintenant()

        self._copier_json_data(
            destination,
            horodatage=now,
            titre=sauvegarde.titre,
            id_sauvegarde=sauvegarde.id_sauvegarde,
        )

        sauvegarde.date = now
        sauvegarde.update_at = now
        self._repo.enregistrer(sauvegarde)
        return sauvegarde

    def restaurer_sauvegarde(
        self,
        id_sauvegarde: Any,
        *,
        dossier_archive: str | Path | None = None,
    ) -> list[Path]:
        """Restaure les fichiers JSON d'une sauvegarde vers le dossier de données."""
        sauvegarde = self.consulter(id_sauvegarde)
        source_dir = self._resoudre_dossier_restauration(sauvegarde, dossier_archive)

        fichiers_source = sorted(
            f
            for f in source_dir.iterdir()
            if f.is_file()
            and f.suffix.lower() == ".json"
            and not f.name.startswith(".")
            and f.name != self._repo.fichier.name
        )
        if not fichiers_source:
            raise ValidationException(
                f"Aucun fichier JSON à restaurer dans '{source_dir}'."
            )

        # Validation JSON préalable avant toute écriture sur Data/
        for source in fichiers_source:
            try:
                with source.open(encoding="utf-8") as fp:
                    json.load(fp)
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValidationException(
                    f"Fichier de sauvegarde invalide : {source.name}."
                ) from exc

        self._dossier_data.mkdir(parents=True, exist_ok=True)
        restaures: list[Path] = []

        for source in fichiers_source:
            cible = self._dossier_data / source.name
            fd, tmp_str = tempfile.mkstemp(
                prefix=f".{source.name}.",
                suffix=".tmp",
                dir=str(self._dossier_data),
            )
            os.close(fd)
            tmp_path = Path(tmp_str)
            try:
                shutil.copy2(source, tmp_path)
                os.replace(tmp_path, cible)
                restaures.append(cible)
            except Exception as exc:
                tmp_path.unlink(missing_ok=True)
                raise ValidationException(
                    f"Échec de la restauration de {source.name} vers {self._dossier_data}."
                ) from exc

        return restaures