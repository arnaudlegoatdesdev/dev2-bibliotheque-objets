from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.containers import Container, Horizontal, Vertical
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
    Static,
)
from textual.widgets.option_list import Option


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


def _get_service(app: Any, *attrs: str) -> Any:
    for attr in attrs:
        svc = getattr(app, attr, None)
        if svc is not None:
            return svc
    return None


def _fetch_reference_items(service: Any, method_names: tuple[str, ...]) -> list[Any]:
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


def _load_reference_map(
    service: Any,
    method_names: tuple[str, ...],
    id_keys: tuple[str, ...],
    label_keys: tuple[str, ...],
) -> dict[str, str]:
    labels: dict[str, str] = {}
    for item in _fetch_reference_items(service, method_names):
        rid = _read_field(item, *id_keys).strip().upper()
        if not rid:
            continue
        lbl = _read_field(item, *label_keys) or rid
        labels.setdefault(rid, lbl)
    return labels


def _format_caution(item: dict[str, Any]) -> str:
    raw = _read_field(item, "montant_caution", "caution", "caution_montant")
    if not raw:
        return "—"
    try:
        return f"{float(raw.replace(',', '.')):.2f} €"
    except ValueError:
        return raw


def _format_creation(item: dict[str, Any]) -> str:
    raw = _read_field(item, "create_at", "created_at", "date_creation")
    return raw[:10] if raw else "—"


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


class _EtatObjetModal(ModalScreen[str | None]):
    """Modale interne pour changer l'état d'un objet via OptionList."""

    _ETATS: list[tuple[str, str]] = [
        ("Bon_état", "Bon état"),
        ("Usure normale", "Usure normale"),
        ("Incomplet", "Incomplet"),
        ("Endommage", "Endommagé"),
        ("En_réparation", "En réparation"),
        ("Hors_service", "Hors service"),
    ]

    def __init__(self, target: dict[str, Any]) -> None:
        super().__init__()
        self.target = target
        self._selected_etat = _read_field(target, "etat") or "Bon_état"

    def compose(self) -> ComposeResult:
        oid = _read_field(self.target, "id_objet", "id")
        nom = _read_field(self.target, "nom")
        options = [Option(label, id=val) for val, label in self._ETATS]

        with Container(classes="modal-panel"):
            yield Static("Changer l'état de l'objet", classes="modal-title")
            yield Static(f"Objet : {nom or '—'} ({oid})", classes="modal-subtitle")
            yield Static(f"État sélectionné : {self._selected_etat}", id="etat-current")
            yield OptionList(*options, id="etat-list")
            yield Static("", id="modal-feedback", classes="modal-feedback")
            with Horizontal(classes="modal-actions"):
                yield Button("Appliquer", variant="primary", id="btn-submit")
                yield Button("Annuler", id="btn-cancel")

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_list.id == "etat-list" and event.option.id:
            self._selected_etat = str(event.option.id).strip()
            self.query_one("#etat-current", Static).update(f"État sélectionné : {self._selected_etat}")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-cancel":
            self.dismiss(None)
        elif event.button.id == "btn-submit":
            self._submit()

    def _submit(self) -> None:
        feedback = self.query_one("#modal-feedback", Static)
        try:
            oid = _read_field(self.target, "id_objet", "id")
            if not oid:
                feedback.update("Erreur : identifiant d'objet introuvable.")
                return
            opt_list = self.query_one("#etat-list", OptionList)
            if opt_list.highlighted is not None:
                opt = opt_list.get_option_at_index(opt_list.highlighted)
                if opt.id:
                    self._selected_etat = str(opt.id).strip()

            service = self.app.objet_service  # type: ignore[attr-defined]
            etat_obj = _resolve_enum_value("EtatObjet", self._selected_etat, self.app)
            if hasattr(service, "changer_etat_objet"):
                service.changer_etat_objet(oid, etat_obj)
            else:
                service.update_objet(oid, etat=etat_obj)
            self.dismiss("Succès : état de l'objet mis à jour.")
        except Exception as exc:
            feedback.update(f"Erreur : {exc}")


class _ObjetModal(ModalScreen[str | None]):
    """Modale interne pour créer ou modifier (nom et description uniquement) un objet."""

    def __init__(self, action: str = "create", target: dict[str, Any] | None = None) -> None:
        super().__init__()
        self.action = action
        self.target = target
        self._type_map: dict[str, str] = {}
        self._cat_map: dict[str, str] = {}
        self._selected_type_id = _read_field(target, "id_type_objet", "id_type").upper()
        self._selected_cat_id = _read_field(target, "id_categorie_valeur", "id_categorie").upper()

    def compose(self) -> ComposeResult:
        is_edit = self.action == "edit"
        oid = _read_field(self.target, "id_objet", "id")
        nom = _read_field(self.target, "nom")
        description = _read_field(self.target, "description")

        if not is_edit:
            type_svc = _get_service(self.app, "type_objet_service", "types_objet_service", "type_objet_repo")
            cat_svc = _get_service(
                self.app,
                "categorie_valeur_service",
                "categories_valeur_service",
                "categorie_service",
                "categorie_valeur_repo",
            )
            self._type_map = _load_reference_map(
                type_svc,
                ("list_types_objets", "list_types_objet", "lister", "list_all"),
                ("id_type_objet", "id_type", "code", "id"),
                ("titre", "nom", "libelle", "designation"),
            )
            self._cat_map = _load_reference_map(
                cat_svc,
                ("list_categories", "list_categories_valeur", "lister_categories_valeur", "lister", "list_all"),
                ("id_categorie_valeur", "id_categorie", "categorie_id", "code", "id"),
                ("titre", "libelle", "nom", "valeur", "designation"),
            )
            if not self._selected_type_id and self._type_map:
                self._selected_type_id = next(iter(self._type_map))
            if not self._selected_cat_id and self._cat_map:
                self._selected_cat_id = next(iter(self._cat_map))

        with Container(classes="modal-panel"):
            yield Static(
                "Modifier un objet" if is_edit else "Créer un objet",
                classes="modal-title",
            )
            yield Static(
                f"Objet sélectionné : {nom or '—'} ({oid or 'auto'}) — Nom et description uniquement"
                if is_edit
                else "Définissez le nom, la description, le type et la catégorie de valeur.",
                classes="modal-subtitle",
            )

            yield Label("Nom")
            yield Input(value=nom, placeholder="Ex. Perceuse sans fil", id="o-nom")

            yield Label("Description")
            yield Input(value=description, placeholder="Description courte", id="o-desc")

            if not is_edit:
                yield Label("Type d'objet")
                yield Static(f"Sélection : {self._type_map.get(self._selected_type_id, 'Aucun')}", id="o-type-current")
                if self._type_map:
                    yield OptionList(
                        *(Option(f"{lbl} ({rid})", id=rid) for rid, lbl in self._type_map.items()),
                        id="o-type-list",
                    )
                else:
                    yield Static("Aucun type d'objet disponible.", id="o-type-empty")

                yield Label("Catégorie de valeur")
                yield Static(f"Sélection : {self._cat_map.get(self._selected_cat_id, 'Aucune')}", id="o-cat-current")
                if self._cat_map:
                    yield OptionList(
                        *(Option(f"{lbl} ({rid})", id=rid) for rid, lbl in self._cat_map.items()),
                        id="o-cat-list",
                    )
                else:
                    yield Static("Aucune catégorie de valeur disponible.", id="o-cat-empty")

            yield Static("", id="modal-feedback", classes="modal-feedback")
            with Horizontal(classes="modal-actions"):
                yield Button("Valider", variant="primary", id="btn-submit")
                yield Button("Annuler", id="btn-cancel")

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        oid = str(event.option.id or "").strip().upper()
        if not oid:
            return
        if event.option_list.id == "o-type-list":
            self._selected_type_id = oid
            self.query_one("#o-type-current", Static).update(f"Sélection : {self._type_map.get(oid, oid)}")
        elif event.option_list.id == "o-cat-list":
            self._selected_cat_id = oid
            self.query_one("#o-cat-current", Static).update(f"Sélection : {self._cat_map.get(oid, oid)}")

    def _highlighted_id(self, list_id: str, fallback: str) -> str:
        matches = self.query(f"#{list_id}")
        if not matches:
            return fallback
        widget = matches.first()
        if isinstance(widget, OptionList) and widget.highlighted is not None:
            opt = widget.get_option_at_index(widget.highlighted)
            if opt.id:
                return str(opt.id).strip().upper()
        return fallback

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-cancel":
            self.dismiss(None)
        elif event.button.id == "btn-submit":
            self._submit()

    def _submit(self) -> None:
        feedback = self.query_one("#modal-feedback", Static)
        try:
            nom = self.query_one("#o-nom", Input).value.strip()
            description = self.query_one("#o-desc", Input).value.strip()
            if not nom:
                feedback.update("Erreur : le nom est obligatoire.")
                return

            service = self.app.objet_service  # type: ignore[attr-defined]
            if self.action == "edit":
                oid = _read_field(self.target, "id_objet", "id")
                if not oid:
                    feedback.update("Erreur : identifiant introuvable.")
                    return
                service.update_objet(id_objet=oid, nom=nom, description=description)
                self.dismiss("Succès : objet modifié.")
            else:
                type_id = self._highlighted_id("o-type-list", self._selected_type_id)
                cat_id = self._highlighted_id("o-cat-list", self._selected_cat_id)
                if not type_id:
                    feedback.update("Erreur : sélectionnez un type d'objet.")
                    return
                if not cat_id:
                    feedback.update("Erreur : sélectionnez une catégorie de valeur.")
                    return
                session_id = _get_current_session_id(self.app)
                service.create_objet(
                    nom=nom,
                    description=description,
                    id_type_objet=type_id,
                    id_categorie_valeur=cat_id,
                    session_id=session_id,
                )
                self.dismiss("Succès : objet créé.")
        except Exception as exc:
            feedback.update(f"Erreur : {exc}")


class ManageObjetsScreen(Screen[None]):
    """Écran de gestion des objets."""

    BINDINGS = [("escape", "app.pop_screen", "Retour")]

    def __init__(self) -> None:
        super().__init__()
        self._items: list[dict[str, Any]] = []
        self._filtered: list[dict[str, Any]] = []
        self._selected: dict[str, Any] | None = None
        self._type_labels: dict[str, str] = {}
        self._cat_labels: dict[str, str] = {}
        self._cat_cautions: dict[str, str] = {}
        self._user_labels: dict[str, str] = {}

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(classes="manage-panel"):
            yield Label("Gestion des objets", classes="title")
            yield Static(
                "Consultez, recherchez, créez, modifiez ou changez l'état des objets.",
                classes="subtitle",
            )
            with Horizontal(classes="toolbar-row"):
                yield Input(
                    placeholder="Rechercher (ID, nom, description, type, catégorie, bénévole)...",
                    id="search-input",
                    classes="search-input",
                )
                yield Select(
                    options=[
                        ("Statut : Tous", "ALL"),
                        ("Disponible", "DISPONIBLE"),
                        ("Indisponible", "INDISPONIBLE"),
                        ("Emprunté", "EMPRUNTE"),
                        ("Réservé", "RESERVE"),
                    ],
                    value="ALL",
                    allow_blank=False,
                    id="filter-select",
                    classes="filter-select",
                )
                yield Button("Réinitialiser", id="btn-reset")

            yield DataTable(id="manage-table", classes="manage-table", cursor_type="row")
            yield Static("Sélectionnez un objet pour afficher ses détails.", id="detail-box", classes="detail-box")

            with Horizontal(classes="action-row"):
                yield Button("Créer", variant="primary", id="btn-create")
                yield Button("Modifier", id="btn-edit")
                yield Button("Changer état", id="btn-etat")
                yield Button("Rafraîchir", id="btn-refresh")
                yield Button("Retour", id="btn-back")

            yield Static("", id="manage-feedback", classes="feedback")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#manage-table", DataTable).add_columns(
            "ID",
            "Nom",
            "Type",
            "Catégorie",
            "Caution",
            "État",
            "Statut",
            "Bénévole",
            "Création",
            "Mise à jour",
        )
        self._refresh_data()

    def _load_reference_maps(self) -> None:
        type_svc = _get_service(self.app, "type_objet_service", "types_objet_service", "type_objet_repo")
        cat_svc = _get_service(
            self.app,
            "categorie_valeur_service",
            "categories_valeur_service",
            "categorie_service",
            "categorie_valeur_repo",
        )
        self._type_labels = _load_reference_map(
            type_svc,
            ("list_types_objets", "list_types_objet", "lister", "list_all"),
            ("id_type_objet", "id_type", "code", "id"),
            ("titre", "nom", "libelle", "designation"),
        )
        self._cat_labels = _load_reference_map(
            cat_svc,
            ("list_categories", "list_categories_valeur", "lister_categories_valeur", "lister", "list_all"),
            ("id_categorie", "id_categorie_valeur", "categorie_id", "code", "id"),
            ("titre", "libelle", "nom", "valeur", "designation"),
        )

        # La caution est portée par la catégorie de valeur, pas par l'objet
        cautions = _load_reference_map(
            cat_svc,
            ("list_categories", "list_categories_valeur", "lister_categories_valeur", "lister", "list_all"),
            ("id_categorie_valeur", "id_categorie", "categorie_id", "code", "id"),
            ("montant_caution", "caution", "caution_montant", "montant"),
        )
        # Sans montant trouvé, la fonction renvoie l'ID : on écarte ces cas
        self._cat_cautions = {cid: val for cid, val in cautions.items() if val.upper() != cid}

        user_svc = getattr(self.app, "user_service", None)
        users: dict[str, str] = {}
        if user_svc is not None and callable(getattr(user_svc, "list_users_detailed", None)):
            try:
                raw_users = user_svc.list_users_detailed() or []
            except Exception:
                raw_users = []
            for u in raw_users:
                uid = _read_field(u, "matricule", "id_utilisateur", "id").upper()
                if uid:
                    nom = f"{_read_field(u, 'prenom')} {_read_field(u, 'nom')}".strip()
                    users[uid] = nom or uid
        self._user_labels = users

    def _type_label(self, item: dict[str, Any]) -> str:
        target = item.get("_obj", item) if isinstance(item, dict) and "_obj" in item else item
        nested = (
            target.get("type_objet")
            if isinstance(target, dict)
            else getattr(target, "type_objet", None)
        )
        if isinstance(nested, dict):
            lbl = _read_field(nested, "titre", "nom", "libelle")
            if lbl:
                return lbl
        tid = _read_field(item, "id_type_objet", "id_type").strip().upper()
        return self._type_labels.get(tid, tid) if tid else "—"

    def _cat_label(self, item: dict[str, Any]) -> str:
        target = item.get("_obj", item) if isinstance(item, dict) and "_obj" in item else item
        for nested_key in ("categorie_valeur", "categorie", "cat_valeur"):
            nested = (
                target.get(nested_key)
                if isinstance(target, dict)
                else getattr(target, nested_key, None)
            )
            if isinstance(nested, dict):
                lbl = _read_field(nested, "titre", "libelle", "nom", "valeur")
                if lbl:
                    return lbl
                nid = _read_field(nested, "id_categorie", "id_categorie_valeur", "id").strip().upper()
                if nid:
                    return self._cat_labels.get(nid, nid)
            elif nested is not None and not isinstance(nested, (list, tuple, set)):
                nid = str(nested).strip().upper()
                if nid:
                    return self._cat_labels.get(nid, nid)

        cid = _read_field(
            item,
            "id_categorie",
            "id_categorie_valeur",
            "categorie_valeur_id",
            "categorie_id",
            "id_cat",
        ).strip().upper()
        return self._cat_labels.get(cid, cid) if cid else "—"

    def _caution_label(self, item: dict[str, Any]) -> str:
        cid = _read_field(item, "id_categorie_valeur", "id_categorie").upper()
        return _format_caution({"montant_caution": self._cat_cautions.get(cid, "")})

    def _benevole_label(self, item: dict[str, Any]) -> str:
        mat = _read_field(item, "mat_benevole").upper()
        return self._user_labels.get(mat, mat) if mat else "—"

    def _refresh_data(self, status_message: str | None = None) -> None:
        service = getattr(self.app, "objet_service", None)
        try:
            if service is None:
                raw = []
            elif hasattr(service, "list_objets"):
                raw = service.list_objets()
            elif hasattr(service, "lister"):
                raw = service.lister()
            else:
                raw = []
            self._items = [x if isinstance(x, dict) else {"_obj": x} for x in (raw or [])]
        except Exception as exc:
            self._items = []
            status_message = f"Erreur chargement objets : {exc}"
        self._load_reference_maps()

        self._apply_filters(status_message)

    def _apply_filters(self, status_message: str | None = None) -> None:
        query = self.query_one("#search-input", Input).value.strip().lower()
        raw_filter = self.query_one("#filter-select", Select).value
        statut_filter = "ALL" if raw_filter is Select.BLANK or raw_filter is None else str(raw_filter).upper()
        result = list(self._items)

        if statut_filter != "ALL":
            result = [x for x in result if _read_field(x, "statut").upper() == statut_filter]

        if query:
            result = [
                x
                for x in result
                if query in _read_field(x, "id_objet", "id").lower()
                or query in _read_field(x, "nom").lower()
                or query in _read_field(x, "description").lower()
                or query in self._type_label(x).lower()
                or query in self._cat_label(x).lower()
                or query in self._caution_label(x).lower()
                or query in self._benevole_label(x).lower()
            ]

        self._filtered = result
        table = self.query_one("#manage-table", DataTable)
        table.clear()
        for item in self._filtered:
            table.add_row(
                _read_field(item, "id_objet", "id"),
                _read_field(item, "nom"),
                self._type_label(item),
                self._cat_label(item),
                self._caution_label(item),
                _read_field(item, "etat") or "—",
                _read_field(item, "statut") or "—",
                self._benevole_label(item),
                _format_creation(item),
                _read_field(item, "update_at", "updated_at")[:10] or "—",
            )

        self._set_selected(self._filtered[0] if self._filtered else None)
        summary = f"{len(self._filtered)} objet(s) affiché(s)."
        msg = f"{status_message} — {summary}" if status_message else summary
        self.query_one("#manage-feedback", Static).update(msg)

    def _set_selected(self, item: dict[str, Any] | None) -> None:
        self._selected = item
        detail = self.query_one("#detail-box", Static)
        if not item:
            detail.update("Sélectionnez un objet pour afficher ses détails.")
            return
        detail.update(
            f"ID : {_read_field(item, 'id_objet', 'id') or '—'} | "
            f"Nom : {_read_field(item, 'nom') or '—'} | "
            f"Caution : {self._caution_label(item)} | "
            f"État : {_read_field(item, 'etat') or '—'} | "
            f"Statut : {_read_field(item, 'statut') or '—'}\n"
            f"Type : {self._type_label(item)} | "
            f"Catégorie : {self._cat_label(item)} | "
            f"Bénévole : {self._benevole_label(item)}\n"
            f"Création : {_format_creation(item)} | "
            f"Mise à jour : {_read_field(item, 'update_at', 'updated_at')[:10] or '—'} | "
            f"Description : {_read_field(item, 'description') or '—'}"
        )

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        idx = event.cursor_row
        self._set_selected(self._filtered[idx] if idx is not None and 0 <= idx < len(self._filtered) else None)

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
            self.app.push_screen(_ObjetModal("create"), lambda msg: self._refresh_data(msg) if msg else None)
        elif bid == "btn-edit":
            if not self._selected:
                self.query_one("#manage-feedback", Static).update("Veuillez sélectionner un objet.")
                return
            self.app.push_screen(_ObjetModal("edit", self._selected), lambda msg: self._refresh_data(msg) if msg else None)
        elif bid == "btn-etat":
            if not self._selected:
                self.query_one("#manage-feedback", Static).update("Veuillez sélectionner un objet.")
                return
            self.app.push_screen(_EtatObjetModal(self._selected), lambda msg: self._refresh_data(msg) if msg else None)