from __future__ import annotations

import subprocess
from datetime import date, datetime
from pathlib import Path
from typing import Any

from textual.app import ComposeResult
from textual.containers import Container, Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen, Screen
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Header,
    Input,
    Label,
    OptionList,
    Select,
    SelectionList,
    Static,
)
from textual.widgets.option_list import Option

from Services.facture_emprunt_service import FactureEmpruntService


def _get_current_session_id(app: Any) -> str:
    session = getattr(app, "current_session", None)
    if isinstance(session, dict):
        return str(session.get("session_id", "")).strip()
    if isinstance(session, str):
        return session.strip()
    return ""


def _read_field(item: Any, *keys: str) -> str:
    if item is None:
        return ""
    target = item.get("_obj", item) if isinstance(item, dict) and "_obj" in item else item
    for key in keys:
        val = target.get(key) if isinstance(target, dict) else getattr(target, key, None)
        if val is not None and not isinstance(val, bool):
            if hasattr(val, "value") and not isinstance(val, (str, bytes, dict, list)):
                val = val.value
            if hasattr(val, "isoformat"):
                return val.isoformat()[:10]
            text = str(val).strip()
            if text:
                return text
    return ""


def _read_int(item: Any, *keys: str, default: int = 0) -> int:
    if item is None:
        return default
    target = item.get("_obj", item) if isinstance(item, dict) and "_obj" in item else item
    for key in keys:
        val = target.get(key) if isinstance(target, dict) else getattr(target, key, None)
        if val is None or isinstance(val, bool):
            continue
        if isinstance(val, int):
            return val
        if isinstance(val, float):
            return int(val)
        try:
            cleaned = str(val).replace("€", "").strip()
            if cleaned:
                return int(float(cleaned))
        except ValueError:
            continue
    return default


def _read_caution_restituer(item: Any) -> int | None:
    if item is None:
        return None
    target = item.get("_obj", item) if isinstance(item, dict) and "_obj" in item else item
    val = (
        target.get("caution_restituer")
        if isinstance(target, dict)
        else getattr(target, "caution_restituer", None)
    )
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, int):
        return max(0, val)
    if isinstance(val, float):
        return max(0, int(val))
    cleaned = str(val).replace("€", "").strip()
    if not cleaned:
        return None
    try:
        return max(0, int(float(cleaned)))
    except ValueError:
        return None


def _format_caution_restituer(item: Any) -> str:
    if not _read_field(item, "date_retour"):
        return "-"
    montant = _read_caution_restituer(item)
    return "-" if montant is None else f"{montant} €"


def _read_bool(item: Any, *keys: str) -> bool:
    if item is None:
        return False
    target = item.get("_obj", item) if isinstance(item, dict) and "_obj" in item else item
    for key in keys:
        val = target.get(key) if isinstance(target, dict) else getattr(target, key, None)
        if val is not None:
            return bool(val)
    return False


def _read_ids_objets(item: Any) -> list[str]:
    target = item.get("_obj", item) if isinstance(item, dict) and "_obj" in item else item
    raw = target.get("ids_objets") if isinstance(target, dict) else getattr(target, "ids_objets", None)
    if isinstance(raw, (list, tuple, set)):
        return [str(x).strip() for x in raw if str(x).strip()]
    return []


def _fetch_items(service: Any, method_names: tuple[str, ...]) -> list[Any]:
    if service is None:
        return []
    for name in method_names:
        fn = getattr(service, name, None)
        if callable(fn):
            try:
                raw = fn()
                items = list(raw or [])
                if items:
                    return items
            except Exception:
                continue
    return []


def _extract_person_display(obj: Any, fallback: str = "") -> str:
    target = obj.get("_obj", obj) if isinstance(obj, dict) and "_obj" in obj else obj
    if isinstance(target, dict) and isinstance(target.get("user"), dict):
        target = target["user"]
    prenom = _read_field(target, "prenom", "first_name")
    nom = _read_field(target, "nom", "last_name")
    full = f"{prenom} {nom}".strip()
    if full:
        return full
    return _read_field(target, "nom_complet", "full_name", "email", "username") or fallback


def _index_people_from_service(service: Any, keys: tuple[str, ...], out: dict[str, str]) -> None:
    items = _fetch_items(
        service,
        (
            "list_membres",
            "lister_membres",
            "list_users_detailed",
            "list_users",
            "lister",
            "list_all",
            "get_all",
        ),
    )
    for item in items:
        display = _extract_person_display(item)
        if not display:
            continue
        for k in keys:
            ident = _read_field(item, k)
            if ident:
                out.setdefault(ident.strip().lower(), display)


def _load_membre_maps(app: Any) -> tuple[dict[str, str], list[tuple[str, str]]]:
    labels: dict[str, str] = {}
    for attr in ("membre_service", "membres_service", "membre_repo", "user_service"):
        svc = getattr(app, attr, None)
        _index_people_from_service(
            svc,
            ("id_membre", "matricule", "id_utilisateur", "email", "id"),
            labels,
        )

    options: list[tuple[str, str]] = []
    seen_ids: set[str] = set()
    for attr in ("membre_service", "membres_service", "membre_repo"):
        svc = getattr(app, attr, None)
        items = _fetch_items(svc, ("list_membres", "lister_membres", "lister", "list_all"))
        for item in items:
            mid = _read_field(item, "id_membre", "matricule", "id")
            if not mid or mid.lower() in seen_ids:
                continue
            seen_ids.add(mid.lower())
            name = labels.get(mid.lower()) or _extract_person_display(item, mid)
            options.append((name, mid))
        if options:
            break
    return labels, options


def _load_benevole_map(app: Any) -> dict[str, str]:
    labels: dict[str, str] = {}
    for attr in ("user_service", "utilisateur_service", "auth_service", "membre_service"):
        svc = getattr(app, attr, None)
        _index_people_from_service(
            svc,
            ("matricule", "matricule_admin", "id_utilisateur", "id_membre", "email", "id"),
            labels,
        )

    session = getattr(app, "current_session", None)
    if isinstance(session, dict):
        user = session.get("user") or {}
        display = _extract_person_display(user)
        if display:
            for k in ("matricule", "matricule_admin", "id_utilisateur", "id", "email"):
                val = str(user.get(k) or "").strip().lower()
                if val:
                    labels.setdefault(val, display)
    return labels


def _load_objet_catalog(app: Any) -> tuple[list[tuple[str, str]], dict[str, Any]]:
    options: list[tuple[str, str]] = []
    by_id: dict[str, Any] = {}
    seen: set[str] = set()
    for attr in ("objet_service", "objets_service", "objet_repo"):
        svc = getattr(app, attr, None)
        items = _fetch_items(svc, ("list_objets", "lister", "list_all", "get_all"))
        for item in items:
            oid = _read_field(item, "id_objet", "id")
            if not oid or oid.lower() in seen:
                continue
            seen.add(oid.lower())
            by_id[oid.lower()] = item
            nom = _read_field(item, "nom", "titre", "designation")
            statut = _read_field(item, "statut")
            suffix = f" [{statut}]" if statut else ""
            label = f"{nom}{suffix}" if nom else f"{oid}{suffix}"
            options.append((label, oid))
        if options:
            break
    return options, by_id


def _resolve_categorie_caution(app: Any, objet: Any) -> int:
    """Récupère le montant de caution lié à la catégorie de valeur d'un objet."""
    if objet is None:
        return 0
    direct = _read_int(objet, "caution_categorie", "montant_caution", "valeur_caution", default=-1)
    if direct >= 0:
        return direct

    target = objet.get("_obj", objet) if isinstance(objet, dict) and "_obj" in objet else objet
    for nested_key in ("categorie_valeur", "categorie", "category"):
        nested = target.get(nested_key) if isinstance(target, dict) else getattr(target, nested_key, None)
        if nested is not None:
            val = _read_int(nested, "caution", "montant_caution", "montant", "valeur", default=-1)
            if val >= 0:
                return val

    cat_id = _read_field(
        objet,
        "id_categorie_valeur",
        "categorie_valeur_id",
        "id_categorie",
        "categorie_id",
    )
    if not cat_id:
        return 0

    for attr in ("categorie_valeur_service", "categorie_service", "categorie_valeur_repo", "categorie_repo"):
        svc = getattr(app, attr, None)
        if svc is None:
            continue
        for method_name in ("get_categorie", "get_by_id", "get", "obtenir"):
            fn = getattr(svc, method_name, None)
            if callable(fn):
                try:
                    cat = fn(cat_id)
                    if cat is not None:
                        val = _read_int(cat, "caution", "montant_caution", "montant", "valeur", default=-1)
                        if val >= 0:
                            return val
                except Exception:
                    continue
        for cat in _fetch_items(svc, ("list_categories", "lister", "list_all", "get_all")):
            cid = _read_field(cat, "id_categorie_valeur", "id_categorie", "id")
            if cid and cid.strip().lower() == cat_id.strip().lower():
                val = _read_int(cat, "caution", "montant_caution", "montant", "valeur", default=-1)
                if val >= 0:
                    return val
    return 0


def _compute_caution_from_objets(app: Any, ids_objets: list[str], catalog: dict[str, Any]) -> int:
    total = 0
    for oid in ids_objets:
        objet = catalog.get(oid.strip().lower())
        if objet is None:
            for attr in ("objet_service", "objets_service", "objet_repo"):
                svc = getattr(app, attr, None)
                if svc is None:
                    continue
                for method_name in ("get_objet", "get_by_id", "get"):
                    fn = getattr(svc, method_name, None)
                    if callable(fn):
                        try:
                            objet = fn(oid)
                            if objet is not None:
                                break
                        except Exception:
                            continue
                if objet is not None:
                    break
        total += _resolve_categorie_caution(app, objet)
    return total


def _parse_ids_input(raw: str) -> list[str]:
    parts = [p.strip() for p in raw.replace(";", ",").replace("\n", ",").split(",")]
    tokens: list[str] = []
    for p in parts:
        for t in p.split():
            if t.strip():
                tokens.append(t.strip())
    return tokens


def _parse_date_opt(raw: str) -> date | None:
    cleaned = raw.strip()
    if not cleaned:
        return None
    if "/" in cleaned:
        d, m, y = cleaned.split("/")
        return date(int(y), int(m), int(d))
    return date.fromisoformat(cleaned)


def _resolve_enum_value(enum_name: str, raw_value: str, app: Any) -> Any:
    cleaned = raw_value.strip()
    if not cleaned:
        return cleaned
    norm = cleaned.lower().replace("_", " ").replace("é", "e").replace("è", "e").replace("ê", "e")
    for holder in (app, globals()):
        enum_cls = holder.get(enum_name) if isinstance(holder, dict) else getattr(holder, enum_name, None)
        if enum_cls is not None and hasattr(enum_cls, "__members__"):
            for name, member in enum_cls.__members__.items():
                val = str(getattr(member, "value", name))
                val_norm = val.lower().replace("_", " ").replace("é", "e").replace("è", "e").replace("ê", "e")
                if val.upper() == cleaned.upper() or name.upper() == cleaned.upper() or val_norm == norm:
                    return member
    return cleaned


class _CreerEmpruntModal(ModalScreen[str | None]):
    """Modale de création d'un emprunt."""

    def __init__(self) -> None:
        super().__init__()
        self._membres: list[tuple[str, str]] = []
        self._objets: list[tuple[str, str]] = []
        self._objets_by_id: dict[str, Any] = {}

    def compose(self) -> ComposeResult:
        _, self._membres = _load_membre_maps(self.app)
        self._objets, self._objets_by_id = _load_objet_catalog(self.app)

        with Container(classes="modal-panel"):
            yield Static("Nouvel emprunt", classes="modal-title")
            yield Static(
                "Sélectionnez le membre et un ou plusieurs objets. La caution est calculée selon la catégorie de valeur.",
                classes="modal-subtitle",
            )

            yield Label("Membre")
            if self._membres:
                yield Select(
                    options=self._membres,
                    value=self._membres[0][1],
                    allow_blank=False,
                    id="e-membre-select",
                )
            else:
                yield Input(placeholder="Ex. MEM-2026-0001", id="e-membre-input")

            yield Label("Objets (cochez un ou plusieurs exemplaires)")
            if self._objets:
                yield SelectionList[str](
                    *((label, oid, False) for label, oid in self._objets),
                    id="e-objets-list",
                )
            else:
                yield Input(placeholder="Ex. OBJ-0001, OBJ-0002", id="e-objets-input")

            yield Static("Caution estimée (catégorie de valeur) : 0 €", id="e-caution-preview")

            yield Label("Date de début (YYYY-MM-DD, optionnel)")
            yield Input(placeholder="Laisser vide pour aujourd'hui", id="e-date")

            feedback_msg = ""
            if getattr(self.app, "emprunt_service", None) is None:
                feedback_msg = "Avertissement : service emprunt non initialisé."
            yield Static(feedback_msg, id="modal-feedback", classes="modal-feedback")
            with Horizontal(classes="modal-actions"):
                yield Button("Créer", variant="primary", id="btn-submit")
                yield Button("Annuler", id="btn-cancel")

    def _selected_ids_objets(self) -> list[str]:
        if self._objets:
            sel_list = self.query_one("#e-objets-list", SelectionList)
            return [str(v).strip() for v in sel_list.selected if str(v).strip()]
        return _parse_ids_input(self.query_one("#e-objets-input", Input).value)

    def _update_caution_preview(self) -> None:
        ids_objets = self._selected_ids_objets()
        montant = _compute_caution_from_objets(self.app, ids_objets, self._objets_by_id)
        self.query_one("#e-caution-preview", Static).update(
            f"Caution estimée (catégorie de valeur) : {montant} €"
        )

    def on_selection_list_selected_changed(self, event: SelectionList.SelectedChanged) -> None:
        if event.selection_list.id == "e-objets-list":
            self._update_caution_preview()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "e-objets-input":
            self._update_caution_preview()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-cancel":
            self.dismiss(None)
            return
        if event.button.id == "btn-submit":
            feedback = self.query_one("#modal-feedback", Static)
            try:
                if self._membres:
                    raw_membre = self.query_one("#e-membre-select", Select).value
                    id_membre = "" if raw_membre is Select.BLANK or raw_membre is None else str(raw_membre).strip()
                else:
                    id_membre = self.query_one("#e-membre-input", Input).value.strip()

                ids_objets = self._selected_ids_objets()
                date_debut = _parse_date_opt(self.query_one("#e-date", Input).value)
                if not id_membre:
                    feedback.update("Erreur : veuillez sélectionner un membre.")
                    return
                if not ids_objets:
                    feedback.update("Erreur : sélectionnez au moins un objet.")
                    return

                caution = _compute_caution_from_objets(self.app, ids_objets, self._objets_by_id)
                session_id = _get_current_session_id(self.app)
                service = getattr(self.app, "emprunt_service", None)
                if service is None:
                    feedback.update("Erreur : service emprunt indisponible.")
                    return
                emprunt = service.creer_emprunt(
                    id_membre=id_membre,
                    ids_objets=ids_objets,
                    id_session=session_id,
                    date_debut=date_debut,
                )
                eid = _read_field(emprunt, "id_emprunt", "id")
                self.dismiss(f"Succès : emprunt {eid} créé (caution estimée : {caution} €).")
            except Exception as exc:
                feedback.update(f"Erreur : {exc}")


class _RetourEmpruntModal(ModalScreen[str | None]):
    """Modale d'enregistrement du retour d'un emprunt."""

    _ETATS: list[tuple[str, str]] = [
        ("Bon_état", "Bon état"),
        ("Usure normale", "Usure normale"),
        ("Incomplet", "Incomplet"),
        ("Endommage", "Endommagé"),
        ("En_réparation", "En réparation"),
        ("Hors_service", "Hors service"),
    ]

    def __init__(self, target: dict[str, Any], membre_label: str = "") -> None:
        super().__init__()
        self.target = target
        self.membre_label = membre_label
        self._selected_etat = "Bon_état"
        self._caution_max = 0

    def compose(self) -> ComposeResult:
        eid = _read_field(self.target, "id_emprunt", "id")
        _, objets_by_id = _load_objet_catalog(self.app)
        ids_objets = _read_ids_objets(self.target)
        self._caution_max = _compute_caution_from_objets(self.app, ids_objets, objets_by_id)

        subtitle = f"Emprunt : {eid}" + (f" — {self.membre_label}" if self.membre_label else "")
        options = [Option(label, id=val) for val, label in self._ETATS]
        with Container(classes="modal-panel"):
            yield Static("Enregistrer le retour", classes="modal-title")
            yield Static(subtitle, classes="modal-subtitle")

            yield Label("État de retour")
            yield OptionList(*options, id="retour-etat-list")

            yield Label("Date de retour (YYYY-MM-DD, optionnel)")
            yield Input(placeholder="Laisser vide pour aujourd'hui", id="retour-date")

            yield Label(f"Caution restituée (€) — max {self._caution_max} €")
            yield Input(
                value=str(self._caution_max),
                placeholder="0",
                type="integer",
                id="retour-caution-montant",
            )

            yield Static("", id="modal-feedback", classes="modal-feedback")
            with Horizontal(classes="modal-actions"):
                yield Button("Valider retour", variant="primary", id="btn-submit")
                yield Button("Annuler", id="btn-cancel")

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_list.id == "retour-etat-list" and event.option.id:
            self._selected_etat = str(event.option.id)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-cancel":
            self.dismiss(None)
            return
        if event.button.id == "btn-submit":
            feedback = self.query_one("#modal-feedback", Static)
            try:
                eid = _read_field(self.target, "id_emprunt", "id")
                opt_list = self.query_one("#retour-etat-list", OptionList)
                if opt_list.highlighted is not None:
                    opt = opt_list.get_option_at_index(opt_list.highlighted)
                    if opt.id:
                        self._selected_etat = str(opt.id)
                date_retour = _parse_date_opt(self.query_one("#retour-date", Input).value)

                caution_raw = self.query_one("#retour-caution-montant", Input).value.strip()
                caution_restituee = int(caution_raw) if caution_raw else 0
                if caution_restituee < 0:
                    feedback.update("Erreur : la caution restituée doit être positive ou nulle.")
                    return
                if self._caution_max > 0 and caution_restituee > self._caution_max:
                    feedback.update(
                        f"Erreur : la restitution ({caution_restituee} €) dépasse la caution ({self._caution_max} €)."
                    )
                    return

                etat_val = _resolve_enum_value("EtatObjet", self._selected_etat, self.app)
                service = getattr(self.app, "emprunt_service", None)
                if service is None:
                    feedback.update("Erreur : service emprunt indisponible.")
                    return
                service.enregistrer_retour(
                    id_emprunt=eid,
                    nouvel_etat=etat_val,
                    date_du_retour=date_retour,
                    caution_restituee=caution_restituee,
                )
                self.dismiss(f"Succès : retour enregistré pour {eid} (caution restituée : {caution_restituee} €).")
            except ValueError:
                feedback.update("Erreur : le montant de caution restituée doit être un entier valide.")
            except Exception as exc:
                feedback.update(f"Erreur : {exc}")


class _ProlongerEmpruntModal(ModalScreen[str | None]):
    """Modale de prolongation d'un emprunt."""

    def __init__(self, target: dict[str, Any], membre_label: str = "") -> None:
        super().__init__()
        self.target = target
        self.membre_label = membre_label

    def compose(self) -> ComposeResult:
        eid = _read_field(self.target, "id_emprunt", "id")
        subtitle = f"Emprunt : {eid}" + (f" — {self.membre_label}" if self.membre_label else "")
        with Container(classes="modal-panel"):
            yield Static("Prolonger l'emprunt", classes="modal-title")
            yield Static(subtitle, classes="modal-subtitle")
            yield Label("Nombre de jours (optionnel)")
            yield Input(placeholder="Laisser vide pour durée par défaut", id="prolong-jours")
            yield Static("", id="modal-feedback", classes="modal-feedback")
            with Horizontal(classes="modal-actions"):
                yield Button("Prolonger", variant="primary", id="btn-submit")
                yield Button("Annuler", id="btn-cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-cancel":
            self.dismiss(None)
            return
        if event.button.id == "btn-submit":
            feedback = self.query_one("#modal-feedback", Static)
            try:
                eid = _read_field(self.target, "id_emprunt", "id")
                raw = self.query_one("#prolong-jours", Input).value.strip()
                jours = int(raw) if raw else None
                service = getattr(self.app, "emprunt_service", None)
                if service is None:
                    feedback.update("Erreur : service emprunt indisponible.")
                    return
                service.prolonger_emprunt(id_emprunt=eid, jours=jours)
                self.dismiss(f"Succès : emprunt {eid} prolongé.")
            except Exception as exc:
                feedback.update(f"Erreur : {exc}")


def _load_objet_map(app: Any) -> dict[str, str]:
    labels: dict[str, str] = {}
    service = getattr(app, "objet_service", None)
    if service is None:
        return labels

    raw_objets: list[Any] = []
    for method_name in ("list_objets", "liste_objets", "lister", "list_all"):
        fn = getattr(service, method_name, None)
        if callable(fn):
            try:
                raw_objets = list(fn() or [])
                break
            except Exception:
                continue

    for raw in raw_objets:
        obj = raw.get("_obj", raw) if isinstance(raw, dict) and "_obj" in raw else raw
        obj_id = _read_field(obj, "id_objet", "id").strip().upper()
        nom = _read_field(obj, "nom", "titre", "libelle").strip()
        if obj_id and nom:
            labels[obj_id] = nom
    return labels
class _FacturePreviewModal(ModalScreen[None]):
    """Aperçu d'une facture d'emprunt avec impression système directe."""

    BINDINGS = [("escape", "dismiss", "Fermer")]

    DEFAULT_CSS = """
    _FacturePreviewModal {
        align: center middle;
    }
    _FacturePreviewModal #invoice-box {
        width: 86;
        max-width: 95%;
        height: 82%;
        padding: 1 2;
        border: round $accent;
        background: $surface;
    }
    _FacturePreviewModal .invoice-scroll {
        height: 1fr;
        border: solid $panel-lighten-2;
        padding: 1;
        margin-bottom: 1;
    }
    _FacturePreviewModal .invoice-actions {
        height: auto;
        align: right middle;
    }
    _FacturePreviewModal Button {
        margin-left: 1;
    }
    """

    def __init__(self, invoice_text: str, reference: str = "Emprunt") -> None:
        super().__init__()
        self._invoice_text = invoice_text
        self._reference = reference

    def compose(self) -> ComposeResult:
        with Vertical(id="invoice-box"):
            yield Label(f"Facture — {self._reference}", classes="title")
            with VerticalScroll(classes="invoice-scroll"):
                yield Static(self._invoice_text, markup=False)
            yield Static("", id="invoice-status", classes="feedback")
            with Horizontal(classes="invoice-actions"):
                yield Button("Imprimer", variant="primary", id="btn-send-printer")
                yield Button("Fermer", id="btn-close")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        bid = event.button.id
        if bid == "btn-close":
            self.dismiss(None)
        elif bid == "btn-send-printer":
            status = self.query_one("#invoice-status", Static)
            try:
                proc = subprocess.run(
                    ["lp", "-t", f"Facture_{self._reference}"],
                    input=self._invoice_text,
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=10,
                )
                if proc.returncode == 0:
                    status.update("Facture envoyée à l'imprimante.")
                else:
                    err = (proc.stderr or proc.stdout or "commande lp indisponible").strip()
                    status.update(f"Impression impossible : {err}")
            except Exception as exc:
                status.update(f"Impression impossible : {exc}")


class ManageEmpruntsScreen(Screen[None]):
    """Écran de gestion des emprunts."""

    BINDINGS = [("escape", "app.pop_screen", "Retour")]

    def __init__(self) -> None:
        super().__init__()
        self._items: list[dict[str, Any]] = []
        self._filtered: list[dict[str, Any]] = []
        self._selected: dict[str, Any] | None = None
        self._membre_labels: dict[str, str] = {}
        self._benevole_labels: dict[str, str] = {}
        self._objet_labels: dict[str, str] = {}

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(classes="manage-panel"):
            yield Label("Gestion des emprunts", classes="title")
            yield Static(
                "Suivi des prêts, retours, cautions restituées et prolongations.",
                classes="subtitle",
            )
            with Horizontal(classes="toolbar-row"):
                yield Input(
                    placeholder="Rechercher (ID, membre, objet, bénévole)...",
                    id="search-input",
                    classes="search-input",
                )
                yield Select(
                    options=[
                        ("Tous", "ALL"),
                        ("En cours", "EN_COURS"),
                        ("En retard", "RETARD"),
                        ("Rendus", "RENDU"),
                    ],
                    value="ALL",
                    allow_blank=False,
                    id="filter-select",
                    classes="filter-select",
                )
                yield Button("Réinitialiser", id="btn-reset")

            yield DataTable(id="manage-table", classes="manage-table", cursor_type="row")
            yield Static(
                "Sélectionnez un emprunt pour afficher ses détails ou imprimer sa facture.",
                id="detail-box",
                classes="detail-box",
            )

            with Horizontal(classes="action-row"):
                yield Button("Créer", variant="primary", id="btn-create")
                yield Button("Retour", id="btn-retour")
                yield Button("Prolonger", id="btn-prolonger")
                yield Button("Imprimer facture", id="btn-print-invoice", disabled=True)
                yield Button("Rafraîchir", id="btn-refresh")
                yield Button("Fermer", id="btn-back")

            yield Static("", id="manage-feedback", classes="feedback")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#manage-table", DataTable).add_columns(
            "ID",
            "Statut",
            "Membre",
            "Objets",
            "Début",
            "Retour prévu",
            "Retour réel",
            "État retour",
            "Caution restituée",
            "Prolongé",
            "Bénévole",
        )
        self._refresh_data()

    def on_screen_resume(self) -> None:
        self._refresh_data()

    def _membre_label(self, item: dict[str, Any]) -> str:
        mid = _read_field(item, "id_membre")
        if not mid:
            return "—"
        return self._membre_labels.get(mid.strip().lower(), mid)

    def _benevole_label(self, item: dict[str, Any]) -> str:
        mat = _read_field(item, "id_benevole")
        if not mat:
            return "—"
        return self._benevole_labels.get(mat.strip().lower(), mat)

    def _objets_label(self, item: dict[str, Any]) -> str:
        ids = _read_ids_objets(item)
        if not ids:
            return "—"
        formatted: list[str] = []
        for oid in ids:
            clean_id = str(oid).strip()
            if not clean_id:
                continue
            nom = self._objet_labels.get(clean_id.upper())
            formatted.append(nom or clean_id)
        return ", ".join(formatted) if formatted else "—"

    def _statut_emprunt(self, item: dict[str, Any]) -> str:
        target = item.get("_obj", item) if isinstance(item, dict) and "_obj" in item else item
        raw = _read_field(target, "statut", "status_emprunt")
        raw_val = str(getattr(raw, "value", raw) or "").strip().lower()

        if raw_val in {"retourné", "retourne", "rendu"}:
            return "RENDU"
        if raw_val in {"en_retard", "en retard", "retard"}:
            return "RETARD"
        return "EN_COURS"

    def _statut_label(self, code: str) -> str:
        return {
            "EN_COURS": "En cours",
            "RETARD": "En retard",
            "RENDU": "Retourné",
        }.get(code, code)

    def _get_facture_service(self) -> FactureEmpruntService:
        existing = getattr(self.app, "facture_service", None)
        if isinstance(existing, FactureEmpruntService):
            return existing
        return FactureEmpruntService(
            membre_source=getattr(self.app, "membre_service", None) or getattr(self.app, "membre_repo", None),
            objet_source=getattr(self.app, "objet_service", None) or getattr(self.app, "objet_repo", None),
            user_source=getattr(self.app, "user_service", None) or getattr(self.app, "auth_service", None),
        )

    def _refresh_data(self, status_message: str | None = None) -> None:
        self._membre_labels, _ = _load_membre_maps(self.app)
        self._benevole_labels = _load_benevole_map(self.app)
        self._objet_labels = _load_objet_map(self.app)
        service = getattr(self.app, "emprunt_service", None)
        try:
            if service is None:
                raw = []
            elif hasattr(service, "liste_emprunts"):
                raw = service.liste_emprunts()
            elif hasattr(service, "lister"):
                raw = service.lister()
            else:
                raw = []
            self._items = [x if isinstance(x, dict) else {"_obj": x} for x in (raw or [])]
        except Exception as exc:
            self._items = []
            status_message = f"Erreur chargement emprunts : {exc}"
        self._apply_filters(status_message)

    def _apply_filters(self, status_message: str | None = None) -> None:
        query = self.query_one("#search-input", Input).value.strip().lower()
        mode = str(self.query_one("#filter-select", Select).value or "ALL").upper()
        result = list(self._items)

        if mode != "ALL":
            result = [x for x in result if self._statut_emprunt(x) == mode]

        if query:
            result = [
                x
                for x in result
                if query in _read_field(x, "id_emprunt", "id").lower()
                or query in self._membre_label(x).lower()
                or query in self._benevole_label(x).lower()
                or query in self._objets_label(x).lower()
            ]

        self._filtered = result
        table = self.query_one("#manage-table", DataTable)
        table.clear()
        for item in self._filtered:
            caution_restituer_txt = _format_caution_restituer(item)
            prolonge = _read_bool(item, "a_ete_prolonge")
            statut_code = self._statut_emprunt(item)
            table.add_row(
                _read_field(item, "id_emprunt", "id"),
                self._statut_label(statut_code),
                self._membre_label(item),
                self._objets_label(item),
                _read_field(item, "date_debut") or "—",
                _read_field(item, "date_prevu_retour") or "—",
                _read_field(item, "date_retour") or "—",
                _read_field(item, "etat_retour") or "—",
                caution_restituer_txt,
                "Oui" if prolonge else "Non",
                self._benevole_label(item),
            )

        self._set_selected(self._filtered[0] if self._filtered else None)
        summary = f"{len(self._filtered)} emprunt(s) affiché(s)."
        msg = f"{status_message} — {summary}" if status_message else summary
        self.query_one("#manage-feedback", Static).update(msg)

    def _set_selected(self, item: dict[str, Any] | None) -> None:
        self._selected = item
        self.query_one("#btn-print-invoice", Button).disabled = item is None
        detail = self.query_one("#detail-box", Static)
        if not item:
            detail.update("Sélectionnez un emprunt pour afficher ses détails ou imprimer sa facture.")
            return
        caution_restituer_txt = _format_caution_restituer(item)
        statut_txt = self._statut_label(self._statut_emprunt(item))
        detail.update(
            f"ID : {_read_field(item, 'id_emprunt', 'id') or '—'} | "
            f"Statut : {statut_txt} | "
            f"Membre : {self._membre_label(item)} | "
            f"Bénévole : {self._benevole_label(item)}\n"
            f"Objets : {self._objets_label(item)} | "
            f"Caution restituée : {caution_restituer_txt} | "
            f"Début : {_read_field(item, 'date_debut') or '—'} | "
            f"Prévu : {_read_field(item, 'date_prevu_retour') or '—'} | "
            f"Retour : {_read_field(item, 'date_retour') or '—'}"
        )

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        idx = event.cursor_row
        self._set_selected(
            self._filtered[idx] if idx is not None and 0 <= idx < len(self._filtered) else None
        )

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        idx = event.cursor_row
        self._set_selected(
            self._filtered[idx] if idx is not None and 0 <= idx < len(self._filtered) else None
        )

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "search-input":
            self._apply_filters()

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "filter-select":
            self._apply_filters()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "btn-back":
            self.app.pop_screen()
        elif bid == "btn-refresh":
            self._refresh_data("Liste actualisée.")
        elif bid == "btn-reset":
            self.query_one("#search-input", Input).value = ""
            self.query_one("#filter-select", Select).value = "ALL"
            self._apply_filters("Filtres réinitialisés.")
        elif bid == "btn-create":
            self.app.push_screen(
                _CreerEmpruntModal(),
                lambda msg: self._refresh_data(msg) if msg else None,
            )
        elif bid == "btn-retour":
            if not self._selected:
                self.query_one("#manage-feedback", Static).update("Veuillez sélectionner un emprunt.")
                return
            if _read_field(self._selected, "date_retour"):
                self.query_one("#manage-feedback", Static).update("Cet emprunt est déjà retourné.")
                return
            self.app.push_screen(
                _RetourEmpruntModal(self._selected, self._membre_label(self._selected)),
                lambda msg: self._refresh_data(msg) if msg else None,
            )
        elif bid == "btn-prolonger":
            if not self._selected:
                self.query_one("#manage-feedback", Static).update("Veuillez sélectionner un emprunt.")
                return
            self.app.push_screen(
                _ProlongerEmpruntModal(self._selected, self._membre_label(self._selected)),
                lambda msg: self._refresh_data(msg) if msg else None,
            )
        elif bid == "btn-print-invoice":
            if not self._selected:
                self.query_one("#manage-feedback", Static).update(
                    "Veuillez d'abord sélectionner un emprunt pour imprimer sa facture."
                )
                return
            try:
                facture_service = self._get_facture_service()
                texte = facture_service.generer_facture(self._selected)
            except Exception as exc:
                self.query_one("#manage-feedback", Static).update(
                    f"Erreur génération facture : {exc}"
                )
                return
            ref = _read_field(self._selected, "id_emprunt", "id") or "Emprunt"
            self.query_one("#manage-feedback", Static).update(f"Facture prête pour {ref}.")
            self.app.push_screen(_FacturePreviewModal(texte, ref))
