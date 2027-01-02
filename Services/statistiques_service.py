from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any


def _unwrap(item: Any) -> Any:
    if isinstance(item, dict) and "_obj" in item:
        return item["_obj"]
    return item


def _read_str(item: Any, *keys: str) -> str:
    target = _unwrap(item)
    if target is None:
        return ""
    for key in keys:
        val = target.get(key) if isinstance(target, dict) else getattr(target, key, None)
        if val is None or isinstance(val, bool):
            continue
        if hasattr(val, "value") and not isinstance(val, (str, bytes, dict, list)):
            val = val.value
        if hasattr(val, "isoformat"):
            return val.isoformat()[:10]
        text = str(val).strip()
        if text:
            return text
    return ""


def _read_int(item: Any, *keys: str, default: int = 0) -> int:
    target = _unwrap(item)
    if target is None:
        return default
    for key in keys:
        val = target.get(key) if isinstance(target, dict) else getattr(target, key, None)
        if val is None or isinstance(val, bool):
            continue
        if isinstance(val, (int, float)):
            return int(val)
        try:
            cleaned = str(val).replace("€", "").strip()
            if cleaned:
                return int(float(cleaned))
        except ValueError:
            continue
    return default


def _read_bool(item: Any, *keys: str) -> bool:
    target = _unwrap(item)
    if target is None:
        return False
    for key in keys:
        val = target.get(key) if isinstance(target, dict) else getattr(target, key, None)
        if val is not None:
            return bool(val)
    return False


def _read_ids_objets(item: Any) -> list[str]:
    target = _unwrap(item)
    if target is None:
        return []
    raw = target.get("ids_objets") if isinstance(target, dict) else getattr(target, "ids_objets", None)
    if isinstance(raw, (list, tuple, set)):
        return [str(x).strip().upper() for x in raw if str(x).strip()]
    single = _read_str(target, "id_objet")
    return [single.upper()] if single else []


def _fetch_list(source: Any, method_names: tuple[str, ...]) -> list[Any]:
    if source is None:
        return []
    for name in method_names:
        fn = getattr(source, name, None)
        if callable(fn):
            try:
                raw = fn()
                return list(raw or [])
            except Exception:
                continue
    return []


def _person_label(item: Any, fallback: str = "") -> str:
    target = _unwrap(item)
    if isinstance(target, dict) and isinstance(target.get("user"), dict):
        target = target["user"]
    prenom = _read_str(target, "prenom", "first_name")
    nom = _read_str(target, "nom", "last_name")
    full = f"{prenom} {nom}".strip()
    if full:
        return full
    return _read_str(target, "nom_complet", "full_name", "email", "username") or fallback


@dataclass(frozen=True)
class TopObjetStat:
    id_objet: str
    nom: str
    emprunts: int
    reservations: int

    @property
    def label(self) -> str:
        return f"{self.id_objet} — {self.nom}" if self.nom else self.id_objet

    @property
    def total(self) -> int:
        return self.emprunts + self.reservations


@dataclass(frozen=True)
class MembreStat:
    id_membre: str
    nom: str
    statut_abonnement: str
    formule: str
    emprunts_total: int
    emprunts_en_cours: int
    emprunts_en_retard: int
    emprunts_rendus: int
    reservations_total: int

    @property
    def label(self) -> str:
        return f"{self.nom} ({self.id_membre})" if self.nom and self.nom != self.id_membre else self.id_membre


@dataclass(frozen=True)
class BenevoleStat:
    identifiant: str
    nom: str
    emprunts_geres: int
    reservations_gerees: int

    @property
    def total_actions(self) -> int:
        return self.emprunts_geres + self.reservations_gerees

    @property
    def label(self) -> str:
        return f"{self.nom} ({self.identifiant})" if self.nom and self.nom != self.identifiant else self.identifiant


@dataclass
class StatistiquesSnapshot:
    total_membres: int = 0
    membres_abonnement_actif: int = 0
    membres_abonnement_expire: int = 0
    membres_sans_abonnement: int = 0
    abonnements_par_formule: dict[str, int] = field(default_factory=dict)
    membres_avec_retard: int = 0
    top_membres: list[MembreStat] = field(default_factory=list)

    total_objets: int = 0
    objets_par_statut: dict[str, int] = field(default_factory=dict)

    total_reservations: int = 0
    reservations_par_statut: dict[str, int] = field(default_factory=dict)

    total_emprunts: int = 0
    emprunts_en_cours: int = 0
    emprunts_en_retard: int = 0
    emprunts_rendus: int = 0
    emprunts_prolonges: int = 0
    caution_restituee_totale: int = 0

    top_objets: list[TopObjetStat] = field(default_factory=list)

    benevoles_actifs: int = 0
    top_benevoles: list[BenevoleStat] = field(default_factory=list)

    @property
    def benevole_plus_actif(self) -> BenevoleStat | None:
        return self.top_benevoles[0] if self.top_benevoles else None

    @property
    def taux_retard_pct(self) -> float:
        if self.total_emprunts == 0:
            return 0.0
        return round((self.emprunts_en_retard / self.total_emprunts) * 100, 1)

    @property
    def taux_prolongation_pct(self) -> float:
        if self.total_emprunts == 0:
            return 0.0
        return round((self.emprunts_prolonges / self.total_emprunts) * 100, 1)

    def to_dict(self) -> dict[str, Any]:
        top_ben = self.benevole_plus_actif
        return {
            "membres": {
                "total": self.total_membres,
                "abonnement_actif": self.membres_abonnement_actif,
                "abonnement_expire": self.membres_abonnement_expire,
                "sans_abonnement": self.membres_sans_abonnement,
                "avec_retard": self.membres_avec_retard,
                "par_formule": dict(self.abonnements_par_formule),
                "top": [
                    {
                        "id_membre": m.id_membre,
                        "nom": m.nom,
                        "statut_abonnement": m.statut_abonnement,
                        "formule": m.formule,
                        "emprunts_total": m.emprunts_total,
                        "emprunts_en_retard": m.emprunts_en_retard,
                        "reservations_total": m.reservations_total,
                    }
                    for m in self.top_membres
                ],
            },
            "objets": {
                "total": self.total_objets,
                "par_statut": dict(self.objets_par_statut),
            },
            "reservations": {
                "total": self.total_reservations,
                "par_statut": dict(self.reservations_par_statut),
            },
            "emprunts": {
                "total": self.total_emprunts,
                "en_cours": self.emprunts_en_cours,
                "en_retard": self.emprunts_en_retard,
                "rendus": self.emprunts_rendus,
                "prolonges": self.emprunts_prolonges,
                "taux_retard_pct": self.taux_retard_pct,
                "taux_prolongation_pct": self.taux_prolongation_pct,
                "caution_restituee_totale": self.caution_restituee_totale,
            },
            "top_objets": [
                {
                    "id_objet": t.id_objet,
                    "nom": t.nom,
                    "emprunts": t.emprunts,
                    "reservations": t.reservations,
                }
                for t in self.top_objets
            ],
            "benevoles": {
                "actifs": self.benevoles_actifs,
                "plus_actif": (
                    {
                        "identifiant": top_ben.identifiant,
                        "nom": top_ben.nom,
                        "emprunts_geres": top_ben.emprunts_geres,
                        "reservations_gerees": top_ben.reservations_gerees,
                        "total_actions": top_ben.total_actions,
                    }
                    if top_ben
                    else None
                ),
                "classement": [
                    {
                        "identifiant": b.identifiant,
                        "nom": b.nom,
                        "emprunts_geres": b.emprunts_geres,
                        "reservations_gerees": b.reservations_gerees,
                        "total_actions": b.total_actions,
                    }
                    for b in self.top_benevoles
                ],
            },
        }

    def format_texte(self) -> str:
        top_ben = self.benevole_plus_actif
        lines = [
            "=== STATISTIQUES BIBLIOTHÈQUE D'OBJETS ===",
            (
                f"Membres : {self.total_membres} "
                f"(abos actifs : {self.membres_abonnement_actif}, "
                f"expirés : {self.membres_abonnement_expire}, "
                f"sans abo : {self.membres_sans_abonnement}, "
                f"avec retard : {self.membres_avec_retard})"
            ),
            f"Formules d'abonnement : {self.abonnements_par_formule or 'aucune'}",
            f"Objets : {self.total_objets} ({self.objets_par_statut or 'aucun'})",
            f"Réservations : {self.total_reservations} ({self.reservations_par_statut or 'aucune'})",
            (
                f"Emprunts : {self.total_emprunts} total | "
                f"En cours : {self.emprunts_en_cours} | "
                f"En retard : {self.emprunts_en_retard} ({self.taux_retard_pct}%) | "
                f"Rendus : {self.emprunts_rendus} | "
                f"Prolongés : {self.emprunts_prolonges} ({self.taux_prolongation_pct}%)"
            ),
            f"Cautions restituées : {self.caution_restituee_totale} €",
            (
                f"Bénévole le plus actif : "
                f"{top_ben.label} ({top_ben.total_actions} actions : "
                f"{top_ben.emprunts_geres} emprunts, {top_ben.reservations_gerees} réservations)"
                if top_ben
                else "Bénévole le plus actif : aucun"
            ),
            "Top membres :",
        ]
        if not self.top_membres:
            lines.append("  - Aucune donnée")
        else:
            for idx, m in enumerate(self.top_membres, start=1):
                lines.append(
                    f"  {idx}. {m.label} — abo: {m.statut_abonnement} ({m.formule}) | "
                    f"emprunts: {m.emprunts_total} (retards: {m.emprunts_en_retard}) | "
                    f"réservations: {m.reservations_total}"
                )
        lines.append("Classement bénévoles :")
        if not self.top_benevoles:
            lines.append("  - Aucune donnée")
        else:
            for idx, b in enumerate(self.top_benevoles, start=1):
                lines.append(
                    f"  {idx}. {b.label} — {b.total_actions} action(s) "
                    f"({b.emprunts_geres} emprunts, {b.reservations_gerees} réservations)"
                )
        lines.append("Top objets :")
        if not self.top_objets:
            lines.append("  - Aucune donnée")
        else:
            for idx, top in enumerate(self.top_objets, start=1):
                lines.append(
                    f"  {idx}. {top.label} — {top.emprunts} emprunt(s), {top.reservations} réservation(s)"
                )
        return "\n".join(lines)


class StatistiquesService:
    """Calcule les indicateurs clés membres, objets, réservations, emprunts et bénévoles."""

    def __init__(
        self,
        membre_source: Any = None,
        objet_source: Any = None,
        reservation_source: Any = None,
        emprunt_source: Any = None,
        abonnement_source: Any = None,
        formule_source: Any = None,
        user_source: Any = None,
    ) -> None:
        self._membre_source = membre_source
        self._objet_source = objet_source
        self._reservation_source = reservation_source
        self._emprunt_source = emprunt_source
        self._abonnement_source = abonnement_source
        self._formule_source = formule_source
        self._user_source = user_source

    @classmethod
    def from_app(cls, app: Any) -> StatistiquesService:
        return cls(
            membre_source=getattr(app, "membre_service", None) or getattr(app, "membre_repo", None),
            objet_source=getattr(app, "objet_service", None) or getattr(app, "objet_repo", None),
            reservation_source=getattr(app, "reservation_service", None) or getattr(app, "reservation_repo", None),
            emprunt_source=getattr(app, "emprunt_service", None) or getattr(app, "emprunt_repo", None),
            abonnement_source=getattr(app, "abonnement_service", None) or getattr(app, "abonnement_repo", None),
            formule_source=getattr(app, "formule_service", None) or getattr(app, "formule_repo", None),
            user_source=getattr(app, "user_service", None) or getattr(app, "auth_service", None),
        )

    def _build_formule_map(self) -> dict[str, str]:
        formules = _fetch_list(
            self._formule_source,
            ("lister", "list_formules", "list_all", "get_all"),
        )
        mapping: dict[str, str] = {}
        for f in formules:
            fid = _read_str(f, "id_formule", "id").lower()
            nom = _read_str(f, "nom", "titre", "libelle")
            if fid and nom:
                mapping[fid] = nom
        return mapping

    def _build_abonnement_by_membre(self, formule_map: dict[str, str]) -> dict[str, tuple[str, str]]:
        abos = _fetch_list(
            self._abonnement_source,
            ("lister", "list_abonnements", "list_all", "get_all"),
        )
        by_membre: dict[str, tuple[str, str]] = {}
        for abo in abos:
            mid = _read_str(abo, "id_membre", "membre_id").lower()
            if not mid:
                continue
            statut_raw = (_read_str(abo, "statut", "status") or "actif").lower()
            if any(k in statut_raw for k in ("expir", "inactif", "resili", "annul")):
                statut = "Expiré"
            else:
                statut = "Actif"
            fid = _read_str(abo, "id_formule", "formule_id").lower()
            formule = formule_map.get(fid) or _read_str(abo, "nom_formule", "formule") or fid or "Standard"
            if mid not in by_membre or statut == "Actif":
                by_membre[mid] = (statut, formule)
        return by_membre

    def _build_benevole_names(self, membres: list[Any]) -> dict[str, str]:
        names: dict[str, str] = {}
        sources = [self._user_source, self._membre_source]
        for src in sources:
            rows = _fetch_list(
                src,
                ("list_users_detailed", "list_users", "list_membres", "lister_membres", "lister", "list_all"),
            )
            for row in rows:
                label = _person_label(row)
                if not label:
                    continue
                for key in ("matricule", "matricule_admin", "id_utilisateur", "id_membre", "email", "id"):
                    ident = _read_str(row, key).lower()
                    if ident:
                        names.setdefault(ident, label)
        for m in membres:
            label = _person_label(m)
            if not label:
                continue
            for key in ("id_membre", "matricule", "email"):
                ident = _read_str(m, key).lower()
                if ident:
                    names.setdefault(ident, label)
        return names

    def calculer(self, top_limit: int = 10) -> StatistiquesSnapshot:
        membres = _fetch_list(
            self._membre_source,
            ("list_membres", "lister_membres", "lister", "list_all", "get_all"),
        )
        objets = _fetch_list(
            self._objet_source,
            ("list_objets", "liste_objets", "lister", "list_all", "get_all"),
        )
        reservations = _fetch_list(
            self._reservation_source,
            ("lister", "list_reservations", "list_all", "get_all"),
        )
        emprunts = _fetch_list(
            self._emprunt_source,
            ("liste_emprunts", "lister", "list_emprunts", "list_all", "get_all"),
        )

        formule_map = self._build_formule_map()
        abo_by_membre = self._build_abonnement_by_membre(formule_map)
        benevole_names = self._build_benevole_names(membres)

        # Membres & abonnements
        membre_names: dict[str, str] = {}
        membre_abo_info: dict[str, tuple[str, str]] = {}
        abo_actifs = abo_expires = sans_abo = 0
        formule_counts: Counter[str] = Counter()

        for m in membres:
            mid = _read_str(m, "id_membre", "matricule", "id").upper()
            if not mid:
                continue
            membre_names[mid] = _person_label(m, mid)

            if mid.lower() in abo_by_membre:
                statut_abo, formule_nom = abo_by_membre[mid.lower()]
            else:
                raw_abo = (
                    _read_str(m, "statut_abonnement", "abonnement_statut", "statut_abo")
                    or ("actif" if _read_bool(m, "abonnement_actif", "est_abonne") else "")
                ).lower()
                formule_nom = (
                    _read_str(m, "formule_abonnement", "formule", "nom_formule", "id_formule")
                    or "Standard"
                )
                if any(k in raw_abo for k in ("actif", "valide", "en_cours")):
                    statut_abo = "Actif"
                elif any(k in raw_abo for k in ("expir", "inactif", "resili")):
                    statut_abo = "Expiré"
                else:
                    statut_abo = "Sans abonnement"

            membre_abo_info[mid] = (statut_abo, formule_nom)
            if statut_abo == "Actif":
                abo_actifs += 1
                formule_counts[formule_nom] += 1
            elif statut_abo == "Expiré":
                abo_expires += 1
            else:
                sans_abo += 1

        # Catalogue objets + répartition par statut
        objet_noms: dict[str, str] = {}
        objet_statuts: Counter[str] = Counter()
        for obj in objets:
            oid = _read_str(obj, "id_objet", "id").upper()
            nom = _read_str(obj, "nom", "titre", "libelle", "designation")
            if oid:
                objet_noms[oid] = nom
            statut = _read_str(obj, "statut", "status") or "Inconnu"
            objet_statuts[statut] += 1

        # Réservations
        resa_statuts: Counter[str] = Counter()
        resa_par_objet: Counter[str] = Counter()
        resa_par_membre: Counter[str] = Counter()
        resa_par_benevole: Counter[str] = Counter()

        for resa in reservations:
            statut = (_read_str(resa, "statut", "status") or "Inconnu").upper()
            resa_statuts[statut] += 1

            mid = _read_str(resa, "id_membre", "membre_id").upper()
            if mid:
                resa_par_membre[mid] += 1
                membre_names.setdefault(mid, mid)

            bid = _read_str(resa, "id_benevole", "benevole_id", "matricule_benevole", "id_admin").lower()
            if bid:
                resa_par_benevole[bid] += 1

            for oid in _read_ids_objets(resa):
                resa_par_objet[oid] += 1

        # Emprunts
        en_cours = en_retard = rendus = prolonges = caution_totale = 0
        emp_par_objet: Counter[str] = Counter()
        emp_par_membre: Counter[str] = Counter()
        emp_cours_membre: Counter[str] = Counter()
        emp_retard_membre: Counter[str] = Counter()
        emp_rendu_membre: Counter[str] = Counter()
        emp_par_benevole: Counter[str] = Counter()

        for emp in emprunts:
            raw_statut = (_read_str(emp, "statut", "status_emprunt") or "").lower()
            date_retour = _read_str(emp, "date_retour")
            mid = _read_str(emp, "id_membre", "membre_id").upper()
            if mid:
                membre_names.setdefault(mid, mid)

            if date_retour or raw_statut in {"retourné", "retourne", "rendu", "termine", "terminé"}:
                rendus += 1
                if mid:
                    emp_rendu_membre[mid] += 1
            elif raw_statut in {"en_retard", "en retard", "retard"}:
                en_retard += 1
                if mid:
                    emp_retard_membre[mid] += 1
            else:
                en_cours += 1
                if mid:
                    emp_cours_membre[mid] += 1

            if mid:
                emp_par_membre[mid] += 1

            if _read_bool(emp, "a_ete_prolonge"):
                prolonges += 1

            if date_retour:
                caution_totale += max(0, _read_int(emp, "caution_restituee", default=0))

            bid = _read_str(emp, "id_benevole", "benevole_id", "matricule_benevole", "id_admin").lower()
            if bid:
                emp_par_benevole[bid] += 1

            for oid in _read_ids_objets(emp):
                emp_par_objet[oid] += 1

        # Top objets
        all_oids = set(emp_par_objet.keys()) | set(resa_par_objet.keys())
        top_objets = sorted(
            (
                TopObjetStat(
                    id_objet=oid,
                    nom=objet_noms.get(oid, ""),
                    emprunts=emp_par_objet.get(oid, 0),
                    reservations=resa_par_objet.get(oid, 0),
                )
                for oid in all_oids
            ),
            key=lambda t: (t.total, t.emprunts, t.id_objet),
            reverse=True,
        )[: max(1, top_limit)]

        # Top membres
        all_mids = set(membre_names.keys()) | set(emp_par_membre.keys()) | set(resa_par_membre.keys())
        membres_avec_retard = sum(1 for mid in all_mids if emp_retard_membre.get(mid, 0) > 0)
        top_membres = sorted(
            (
                MembreStat(
                    id_membre=mid,
                    nom=membre_names.get(mid, mid),
                    statut_abonnement=membre_abo_info.get(mid, ("—", "—"))[0],
                    formule=membre_abo_info.get(mid, ("—", "—"))[1],
                    emprunts_total=emp_par_membre.get(mid, 0),
                    emprunts_en_cours=emp_cours_membre.get(mid, 0),
                    emprunts_en_retard=emp_retard_membre.get(mid, 0),
                    emprunts_rendus=emp_rendu_membre.get(mid, 0),
                    reservations_total=resa_par_membre.get(mid, 0),
                )
                for mid in all_mids
            ),
            key=lambda m: (
                m.emprunts_total + m.reservations_total,
                m.emprunts_total,
                m.emprunts_en_retard,
            ),
            reverse=True,
        )[: max(1, top_limit)]

        # Classement bénévoles (qui travaille le plus)
        all_bids = set(emp_par_benevole.keys()) | set(resa_par_benevole.keys())
        top_benevoles = sorted(
            (
                BenevoleStat(
                    identifiant=bid.upper(),
                    nom=benevole_names.get(bid, bid.upper()),
                    emprunts_geres=emp_par_benevole.get(bid, 0),
                    reservations_gerees=resa_par_benevole.get(bid, 0),
                )
                for bid in all_bids
            ),
            key=lambda b: (b.total_actions, b.emprunts_geres, b.reservations_gerees),
            reverse=True,
        )

        return StatistiquesSnapshot(
            total_membres=len(membres) or len(all_mids),
            membres_abonnement_actif=abo_actifs,
            membres_abonnement_expire=abo_expires,
            membres_sans_abonnement=sans_abo,
            abonnements_par_formule=dict(formule_counts),
            membres_avec_retard=membres_avec_retard,
            top_membres=top_membres,
            total_objets=len(objets),
            objets_par_statut=dict(objet_statuts),
            total_reservations=len(reservations),
            reservations_par_statut=dict(resa_statuts),
            total_emprunts=len(emprunts),
            emprunts_en_cours=en_cours,
            emprunts_en_retard=en_retard,
            emprunts_rendus=rendus,
            emprunts_prolonges=prolonges,
            caution_restituee_totale=caution_totale,
            top_objets=top_objets,
            benevoles_actifs=len(top_benevoles),
            top_benevoles=top_benevoles,
        )