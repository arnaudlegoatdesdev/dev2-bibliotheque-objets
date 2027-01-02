from __future__ import annotations

from datetime import datetime
from typing import Any


def _unwrap(obj: Any) -> Any:
    if isinstance(obj, dict) and "_obj" in obj:
        return obj["_obj"]
    return obj


def _read(obj: Any, *keys: str) -> str:
    target = _unwrap(obj)
    if target is None:
        return ""
    for k in keys:
        val = target.get(k) if isinstance(target, dict) else getattr(target, k, None)
        if val is None or isinstance(val, bool):
            continue
        if hasattr(val, "value") and not isinstance(val, (str, bytes, dict, list)):
            val = val.value
        if hasattr(val, "isoformat"):
            return val.isoformat()[:10]
        s = str(val).strip()
        if s:
            return s
    return ""


def _read_int(obj: Any, *keys: str, default: int = 0) -> int:
    target = _unwrap(obj)
    if target is None:
        return default
    for k in keys:
        val = target.get(k) if isinstance(target, dict) else getattr(target, k, None)
        if val is None or isinstance(val, bool):
            continue
        if isinstance(val, (int, float)):
            return int(val)
        try:
            cleaned = str(val).replace("€", "").replace("EUR", "").strip()
            if cleaned:
                return int(float(cleaned))
        except ValueError:
            continue
    return default


def _read_ids_objets(emprunt: Any) -> list[str]:
    target = _unwrap(emprunt)
    if target is None:
        return []
    for key in ("ids_objets", "objets_ids", "objets", "items"):
        raw = target.get(key) if isinstance(target, dict) else getattr(target, key, None)
        if isinstance(raw, (list, tuple, set)):
            ids: list[str] = []
            for entry in raw:
                if isinstance(entry, (str, int)):
                    s = str(entry).strip()
                    if s:
                        ids.append(s)
                else:
                    oid = _read(entry, "id_objet", "id", "code")
                    if oid:
                        ids.append(oid)
            if ids:
                return ids
    single = _read(target, "id_objet", "objet_id")
    return [single] if single else []


class FactureEmpruntService:
    """Formate la facture détaillée d'un emprunt en mémoire (sans sauvegarde sur disque)."""

    def __init__(
        self,
        membre_source: Any = None,
        objet_source: Any = None,
        user_source: Any = None,
        categorie_source: Any = None,
    ) -> None:
        self._membre_source = membre_source
        self._objet_source = objet_source
        self._user_source = user_source
        self._categorie_source = categorie_source

    def _fetch_rows(self, source: Any, methods: tuple[str, ...]) -> list[Any]:
        if source is None:
            return []
        for method in methods:
            fn = getattr(source, method, None)
            if callable(fn):
                try:
                    rows = fn()
                    if rows:
                        return list(rows)
                except Exception:
                    continue
        return []

    def _membre_info(self, id_membre: str) -> tuple[str, str]:
        if not id_membre:
            return "—", ""
        target_id = id_membre.strip().lower()
        rows = self._fetch_rows(
            self._membre_source,
            ("list_membres", "lister_membres", "lister", "list_all", "get_all"),
        )
        for m in rows:
            mid = _read(m, "id_membre", "matricule", "id").lower()
            if mid == target_id:
                prenom = _read(m, "prenom", "first_name")
                nom = _read(m, "nom", "last_name")
                nom_complet = (
                    f"{prenom} {nom}".strip()
                    or _read(m, "nom_complet")
                    or id_membre
                )
                email = _read(m, "email", "courriel", "mail")
                return nom_complet, email
        return id_membre, ""

    def _benevole_nom(self, id_benevole: str) -> str:
        if not id_benevole:
            return "—"
        target_id = id_benevole.strip().lower()
        for src in (self._user_source, self._membre_source):
            rows = self._fetch_rows(
                src,
                (
                    "list_users_detailed",
                    "list_users",
                    "list_membres",
                    "lister",
                    "list_all",
                    "get_all",
                ),
            )
            for row in rows:
                for key in ("matricule", "id_utilisateur", "id_membre", "email", "id"):
                    if _read(row, key).lower() == target_id:
                        prenom = _read(row, "prenom", "first_name")
                        nom = _read(row, "nom", "last_name")
                        full = f"{prenom} {nom}".strip() or _read(
                            row, "nom_complet", "username"
                        )
                        if full:
                            return full
        return id_benevole

    def _categorie_caution_map(self) -> dict[str, int]:
        rows = self._fetch_rows(
            self._categorie_source,
            ("list_categories", "lister", "list_all", "get_all"),
        )
        mapping: dict[str, int] = {}
        for cat in rows:
            caution = _read_int(
                cat,
                "caution",
                "montant_caution",
                "montant",
                "caution_euros",
                default=0,
            )
            for key in ("id_categorie_valeur", "id_categorie", "id", "code", "nom"):
                cid = _read(cat, key).lower()
                if cid:
                    mapping[cid] = caution
        return mapping

    def _objet_details(
        self, ids_objets: list[str], overrides: dict[str, int] | None = None
    ) -> list[tuple[str, int]]:
        cat_map = self._categorie_caution_map()
        catalog: dict[str, tuple[str, int]] = {}

        rows = self._fetch_rows(
            self._objet_source,
            (
                "list_objets",
                "liste_objets",
                "lister_objets",
                "lister",
                "list_all",
                "get_all",
            ),
        )
        for o in rows:
            oid = _read(o, "id_objet", "id", "code").upper()
            if not oid:
                continue
            nom = _read(o, "nom", "titre", "libelle", "designation", "name") or oid
            caution = _read_int(
                o,
                "caution_categorie",
                "montant_caution",
                "caution",
                default=-1,
            )
            if caution < 0:
                cat_key = _read(
                    o,
                    "id_categorie_valeur",
                    "categorie_valeur_id",
                    "id_categorie",
                    "categorie_valeur",
                    "categorie",
                    "type_objet",
                ).lower()
                caution = cat_map.get(cat_key, 0)
            catalog[oid] = (nom, max(0, caution))

        details: list[tuple[str, int]] = []
        for oid in ids_objets:
            key = oid.strip().upper()
            nom, caution = catalog.get(key, (key, 0))
            if caution == 0 and overrides and key in overrides:
                caution = max(0, int(overrides[key]))
            details.append((nom, caution))
        return details

    def formater_facture(self, emprunt: Any) -> str:
        eid = _read(emprunt, "id_emprunt", "id") or "—"
        statut = _read(emprunt, "statut", "status_emprunt") or "—"
        id_membre = _read(emprunt, "id_membre", "membre_id")
        nom_membre, email_membre = self._membre_info(id_membre)
        benevole = self._benevole_nom(
            _read(emprunt, "id_benevole", "benevole_id", "matricule_benevole")
        )

        target = _unwrap(emprunt)
        raw_overrides = (
            target.get("objets_cautions")
            if isinstance(target, dict)
            else getattr(target, "objets_cautions", None)
        )
        overrides: dict[str, int] = {}
        if isinstance(raw_overrides, dict):
            for k, v in raw_overrides.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    overrides[str(k).strip().upper()] = int(v)

        ids_objets = _read_ids_objets(emprunt)
        objets = self._objet_details(ids_objets, overrides=overrides)

        date_debut = _read(emprunt, "date_debut") or "—"
        date_prevu = _read(emprunt, "date_prevu_retour") or "—"
        date_retour = _read(emprunt, "date_retour") or "Non retourné"
        etat_retour = _read(emprunt, "etat_retour") or "—"

        raw_prolonge = (
            target.get("a_ete_prolonge")
            if isinstance(target, dict)
            else getattr(target, "a_ete_prolonge", False)
        )
        prolonge = "Oui" if bool(raw_prolonge) else "Non"

        caution_estimee = sum(c for _, c in objets)
        if caution_estimee == 0:
            caution_estimee = _read_int(
                emprunt,
                "caution_totale_estimee",
                "caution_estimee",
                default=0,
            )
        caution_restituee = _read_int(
            emprunt,
            "caution_restituee",
            "caution_restituer",
            default=0,
        )

        lines = [
            "=" * 64,
            "FACTURE / REÇU D'EMPRUNT — BIBLIOTHÈQUE D'OBJETS",
            f"Référence emprunt : {eid}",
            f"Éditée le         : {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            "-" * 64,
            f"Membre            : {nom_membre}",
            f"E-mail membre     : {email_membre or '—'}",
            f"Bénévole          : {benevole}",
            f"Statut            : {statut}",
            f"Date début        : {date_debut}",
            f"Retour prévu      : {date_prevu}",
            f"Retour réel       : {date_retour}",
            f"État de retour    : {etat_retour}",
            f"Prolongé          : {prolonge}",
            "-" * 64,
            "OBJETS EMPRUNTÉS :",
        ]
        if not objets:
            lines.append("  - Aucun objet")
        else:
            for nom, caution in objets:
                lines.append(f"  - {nom} | Caution catégorie : {caution} €")

        lines.extend([
            "-" * 64,
            f"Caution totale estimée : {caution_estimee} €",
            f"Caution restituée      : {caution_restituee} €",
            "=" * 64,
        ])
        return "\n".join(lines)

    def generer_facture(self, emprunt: Any) -> str:
        """Retourne le texte de la facture sans rien écrire sur le disque."""
        return self.formater_facture(emprunt)