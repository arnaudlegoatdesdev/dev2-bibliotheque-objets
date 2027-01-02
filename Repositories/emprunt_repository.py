import json
import os
from contextlib import suppress
from datetime import date, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from Enums.EtatObjet import EtatObjet
from Enums.StatutEmprunt import StatutEmprunt
from Exceptions.application_exceptions import JsonFormatException, StorageException
from Models.Emprunt import Emprunt


class EmpruntRepository:
    def __init__(self, chemin="data/emprunts.json"):
        self._chemin = Path(chemin)

    def _lire(self):
        try:
            with self._chemin.open(encoding="utf-8") as fichier:
                lignes = json.load(fichier)
        except FileNotFoundError:
            return []
        except (json.JSONDecodeError, UnicodeError) as exc:
            raise JsonFormatException("Le fichier des emprunts est mal formaté.") from exc
        except OSError as exc:
            raise StorageException("Impossible de lire les emprunts.") from exc

        if not isinstance(lignes, list) or any(
            not isinstance(ligne, dict) or not ligne.get("id_emprunt") for ligne in lignes
        ):
            raise JsonFormatException("Le fichier des emprunts doit contenir une liste d'emprunts.")
        return lignes

    @staticmethod
    def _parse_caution_restituer(raw: Any) -> int | None:
        if raw is None or isinstance(raw, bool):
            return None
        if isinstance(raw, int):
            return max(0, raw)
        if isinstance(raw, float):
            return max(0, int(raw))
        cleaned = str(raw).replace("€", "").strip()
        if not cleaned:
            return None
        try:
            return max(0, int(float(cleaned)))
        except ValueError as exc:
            raise JsonFormatException("Le champ caution_restituer est invalide.") from exc

    @classmethod
    def _construire_emprunt(cls, ligne: dict) -> Emprunt:
        try:
            ids_objets = ligne.get("ids_objets")
            if not isinstance(ids_objets, list):
                raise JsonFormatException("Le champ ids_objets doit être une liste.")

            date_retour_raw = ligne.get("date_retour")
            date_retour = (
                date.fromisoformat(date_retour_raw)
                if date_retour_raw is not None
                else None
            )

            create_at_raw = ligne.get("create_at")
            update_at_raw = ligne.get("update_at")
            now = datetime.now()

            emprunt = Emprunt(
                id_emprunt=ligne["id_emprunt"],
                date_debut=date.fromisoformat(ligne["date_debut"]),
                date_prevu_retour=date.fromisoformat(ligne["date_prevu_retour"]),
                date_retour=date_retour,
                id_benevole=ligne["id_benevole"],
                ids_objets=list(ids_objets),
                id_membre=ligne["id_membre"],
                create_at=(
                    datetime.fromisoformat(create_at_raw)
                    if create_at_raw is not None
                    else now
                ),
                update_at=(
                    datetime.fromisoformat(update_at_raw)
                    if update_at_raw is not None
                    else now
                ),
            )

            statut_raw = ligne.get("statut")
            if statut_raw is None:
                emprunt.status_emprunt = (
                    StatutEmprunt.RETOURNE
                    if date_retour is not None
                    else StatutEmprunt.EN_COURS
                )
            else:
                emprunt.status_emprunt = StatutEmprunt(statut_raw)

            emprunt.a_ete_prolonge = bool(ligne.get("a_ete_prolonge", False))
            caution_restituer = cls._parse_caution_restituer(ligne.get("caution_restituer"))
            emprunt.caution_restituer = caution_restituer if date_retour is not None else None

            etat_retour = ligne.get("etat_retour")
            if etat_retour is not None:
                emprunt.etat_retour = EtatObjet(etat_retour)
        except JsonFormatException:
            raise
        except (KeyError, TypeError, ValueError) as exc:
            raise JsonFormatException("Un emprunt enregistré est invalide.") from exc

        return emprunt

    def lister(self):
        return [self._construire_emprunt(ligne) for ligne in self._lire()]

    def get_by_id(self, id_emprunt: str) -> Emprunt | None:
        if not isinstance(id_emprunt, str) or not id_emprunt.strip():
            return None
        cible = id_emprunt.strip()
        for ligne in self._lire():
            if ligne.get("id_emprunt") == cible:
                return self._construire_emprunt(ligne)
        return None

    def enregistrer(self, emprunt):
        caution_restituer_json = (
            None
            if emprunt.date_retour is None
            else self._parse_caution_restituer(getattr(emprunt, "caution_restituer", None))
        )
        ligne = {
            "id_emprunt": emprunt.id_emprunt,
            "date_debut": emprunt.date_debut.isoformat(),
            "date_prevu_retour": emprunt.date_prevu_retour.isoformat(),
            "date_retour": emprunt.date_retour.isoformat() if emprunt.date_retour else None,
            "id_benevole": emprunt.id_benevole,
            "ids_objets": emprunt.ids_objets,
            "id_membre": emprunt.id_membre,
            "statut": emprunt.status_emprunt.value,
            "a_ete_prolonge": emprunt.a_ete_prolonge,
            "etat_retour": emprunt.etat_retour.value if emprunt.etat_retour else None,
            "caution_restituer": caution_restituer_json,
            "create_at": emprunt.create_at.isoformat(),
            "update_at": emprunt.update_at.isoformat(),
        }
        lignes = self._lire()
        for index, ancienne_ligne in enumerate(lignes):
            if ancienne_ligne["id_emprunt"] == emprunt.id_emprunt:
                lignes[index] = ligne
                break
        else:
            lignes.append(ligne)

        temporaire = None
        try:
            self._chemin.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self._chemin.parent, delete=False,
            ) as fichier:
                temporaire = Path(fichier.name)
                json.dump(lignes, fichier, indent=2, ensure_ascii=False)
                fichier.flush()
                os.fsync(fichier.fileno())
            temporaire.replace(self._chemin)
        except (OSError, TypeError, ValueError) as exc:
            raise StorageException("Impossible de sauvegarder les emprunts.") from exc
        finally:
            if temporaire is not None:
                with suppress(OSError):
                    temporaire.unlink(missing_ok=True)