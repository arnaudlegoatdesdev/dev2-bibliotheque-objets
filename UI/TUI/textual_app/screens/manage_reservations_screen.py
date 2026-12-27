from __future__ import annotations

from datetime import date, time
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
    Select,
    Static,
)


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


def _load_objet_options(app: Any) -> list[tuple[str, str]]:
    options: list[tuple[str, str]] = []
    seen: set[str] = set()
    for attr in ("objet_service", "objets_service", "objet_repo"):
        svc = getattr(app, attr, None)
        items = _fetch_items(svc, ("list_objets", "lister", "list_all", "get_all"))
        for item in items:
            oid = _read_field(item, "id_objet", "id")
            if not oid or oid.lower() in seen:
                continue
            seen.add(oid.lower())
            nom = _read_field(item, "nom", "titre", "designation")
            statut = _read_field(item, "statut")
            suffix = f" [{statut}]" if statut else ""
            label = f"{nom}{suffix}" if nom else f"{oid}{suffix}"
            options.append((label, oid))
        if options:
            break
    return options


def _parse_date_opt(raw: str) -> date | None:
    cleaned = raw.strip()
    if not cleaned:
        return None
    if "/" in cleaned:
        d, m, y = cleaned.split("/")
        return date(int(y), int(m), int(d))
    return date.fromisoformat(cleaned)


def _parse_time(raw: str) -> time:
    cleaned = raw.strip()
    parts = cleaned.split(":")
    if len(parts) < 2:
        raise ValueError("Format d'heure attendu : HH:MM")
    return time(int(parts[0]), int(parts[1]))


class _ReservationFormModal(ModalScreen[str | None]):
    """Modale création ou modification d'une réservation."""

    def __init__(self, action: str = "create", target: dict[str, Any] | None = None) -> None:
        super().__init__()
        self.action = action
        self.target = target
        self._membres: list[tuple[str, str]] = []
        self._objets: list[tuple[str, str]] = []

    def compose(self) -> ComposeResult:
        is_edit = self.action == "edit"
        rid = _read_field(self.target, "id_reservation", "id")
        membre = _read_field(self.target, "id_membre")
        objets = _read_ids_objets(self.target)
        current_objet = objets[0] if objets else ""
        retrait = _read_field(self.target, "date_prevu_emprunt")
        h_debut = _read_field(self.target, "heure_debut")[:5]
        h_fin = _read_field(self.target, "heure_fin")[:5]

        membre_labels, self._membres = _load_membre_maps(self.app)
        self._objets = _load_objet_options(self.app)

        if membre and all(val.lower() != membre.lower() for _, val in self._membres):
            self._membres.insert(0, (membre_labels.get(membre.lower(), membre), membre))
        if current_objet and all(val.lower() != current_objet.lower() for _, val in self._objets):
            self._objets.insert(0, (current_objet, current_objet))

        with Container(classes="modal-panel"):
            yield Static(
                "Modifier une réservation" if is_edit else "Nouvelle réservation",
                classes="modal-title",
            )
            yield Static(
                f"Réservation : {rid}" if is_edit else "Sélectionnez membre, objet, date et permanence.",
                classes="modal-subtitle",
            )

            if not is_edit:
                yield Label("Membre")
                if self._membres:
                    mem_values = {val for _, val in self._membres}
                    mem_value = membre if membre in mem_values else self._membres[0][1]
                    yield Select(
                        options=self._membres,
                        value=mem_value,
                        allow_blank=False,
                        id="r-membre-select",
                    )
                else:
                    yield Input(value=membre, placeholder="Ex. MEM-2026-0001", id="r-membre-input")

            yield Label("Objet")
            if self._objets:
                obj_values = {val for _, val in self._objets}
                obj_value = current_objet if current_objet in obj_values else self._objets[0][1]
                yield Select(
                    options=self._objets,
                    value=obj_value,
                    allow_blank=False,
                    id="r-objet-select",
                )
            else:
                yield Input(value=current_objet, placeholder="Ex. OBJ-0001", id="r-objet-input")

            yield Label("Date de retrait (YYYY-MM-DD)")
            yield Input(value=retrait, placeholder="Ex. 2026-12-26", id="r-date")

            yield Label("Heure début permanence (HH:MM)")
            yield Input(value=h_debut, placeholder="Ex. 09:00", id="r-hdebut")

            yield Label("Heure fin permanence (HH:MM)")
            yield Input(value=h_fin, placeholder="Ex. 12:00", id="r-hfin")

            feedback_msg = ""
            if getattr(self.app, "reservation_service", None) is None:
                feedback_msg = "Avertissement : service réservation non initialisé."
            yield Static(feedback_msg, id="modal-feedback", classes="modal-feedback")
            with Horizontal(classes="modal-actions"):
                yield Button("Valider", variant="primary", id="btn-submit")
                yield Button("Annuler", id="btn-cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-cancel":
            self.dismiss(None)
            return
        if event.button.id == "btn-submit":
            feedback = self.query_one("#modal-feedback", Static)
            try:
                if self._objets:
                    raw_obj = self.query_one("#r-objet-select", Select).value
                    id_objet = "" if raw_obj is Select.BLANK or raw_obj is None else str(raw_obj).strip()
                else:
                    id_objet = self.query_one("#r-objet-input", Input).value.strip()

                retrait = _parse_date_opt(self.query_one("#r-date", Input).value)
                h_debut = _parse_time(self.query_one("#r-hdebut", Input).value)
                h_fin = _parse_time(self.query_one("#r-hfin", Input).value)
                if retrait is None or not id_objet:
                    feedback.update("Erreur : l'objet et la date de retrait sont obligatoires.")
                    return

                session_id = _get_current_session_id(self.app)
                service = getattr(self.app, "reservation_service", None)
                if service is None:
                    feedback.update("Erreur : service réservation indisponible.")
                    return
                if self.action == "edit":
                    rid = _read_field(self.target, "id_reservation", "id")
                    service.modifier_reservation(
                        rid,
                        session_id,
                        retrait=retrait,
                        heure_debut=h_debut,
                        heure_fin=h_fin,
                        id_objet=id_objet,
                    )
                    self.dismiss(f"Succès : réservation {rid} modifiée.")
                else:
                    if self._membres:
                        raw_mem = self.query_one("#r-membre-select", Select).value
                        id_membre = "" if raw_mem is Select.BLANK or raw_mem is None else str(raw_mem).strip()
                    else:
                        id_membre = self.query_one("#r-membre-input", Input).value.strip()

                    if not id_membre:
                        feedback.update("Erreur : le membre est obligatoire.")
                        return
                    resa = service.creer_reservation(
                        id_membre=id_membre,
                        id_objet=id_objet,
                        id_session=session_id,
                        retrait=retrait,
                        heure_debut=h_debut,
                        heure_fin=h_fin,
                    )
                    rid = _read_field(resa, "id_reservation", "id")
                    self.dismiss(f"Succès : réservation {rid} créée.")
            except Exception as exc:
                feedback.update(f"Erreur : {exc}")


def _load_objet_map(app: Any) -> dict[str, str]:
    labels: dict[str, str] = {}
    for attr in ("objet_service", "objets_service", "objet_repo"):
        service = getattr(app, attr, None)
        if service is None:
            continue

        raw_objets: list[Any] = []
        for method_name in ("list_objets", "liste_objets", "lister", "list_all", "get_all"):
            fn = getattr(service, method_name, None)
            if callable(fn):
                try:
                    raw_objets = list(fn() or [])
                    if raw_objets:
                        break
                except Exception:
                    continue

        for raw in raw_objets:
            obj = raw.get("_obj", raw) if isinstance(raw, dict) and "_obj" in raw else raw
            obj_id = _read_field(obj, "id_objet", "id").strip().upper()
            nom = _read_field(obj, "nom", "titre", "libelle", "designation").strip()
            if obj_id and nom:
                labels.setdefault(obj_id, nom)
        if labels:
            break
    return labels


class ManageReservationsScreen(Screen[None]):
    """Écran de gestion des réservations."""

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
            yield Label("Gestion des réservations", classes="title")
            yield Static(
                "Planification, modification, validation de retrait et annulation.",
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
                        ("Confirmée", "CONFIRMEE"),
                        ("Terminée", "TERMINEE"),
                        ("Annulée", "ANNULEE"),
                        ("Expirée", "EXPIREE"),
                    ],
                    value="ALL",
                    allow_blank=False,
                    id="filter-select",
                    classes="filter-select",
                )
                yield Button("Réinitialiser", id="btn-reset")

            yield DataTable(id="manage-table", classes="manage-table", cursor_type="row")
            yield Static(
                "Sélectionnez une réservation pour afficher ses détails.",
                id="detail-box",
                classes="detail-box",
            )

            with Horizontal(classes="action-row"):
                yield Button("Créer", variant="primary", id="btn-create")
                yield Button("Modifier", id="btn-edit")
                yield Button("Valider retrait", id="btn-retrait")
                yield Button("Annuler résa", id="btn-cancel-resa")
                yield Button("Expirer échues", id="btn-expire")
                yield Button("Imprimable", id="btn-print")
                yield Button("Rafraîchir", id="btn-refresh")
                yield Button("Fermer", id="btn-back")

            yield Static("", id="manage-feedback", classes="feedback")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#manage-table", DataTable).add_columns(
            "ID",
            "Membre",
            "Objets",
            "Retrait",
            "Permanence",
            "Retour prévu",
            "Statut",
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
            nom = self._objet_labels.get(clean_id.upper())
            formatted.append(f"{clean_id} — {nom}" if nom else clean_id)
        return ", ".join(formatted)

    def _refresh_data(self, status_message: str | None = None) -> None:
        self._membre_labels, _ = _load_membre_maps(self.app)
        self._benevole_labels = _load_benevole_map(self.app)
        self._objet_labels = _load_objet_map(self.app)
        service = getattr(self.app, "reservation_service", None)
        try:
            if service is None:
                raw = []
            elif hasattr(service, "lister"):
                raw = service.lister()
            else:
                raw = []
            self._items = [x if isinstance(x, dict) else {"_obj": x} for x in (raw or [])]
        except Exception as exc:
            self._items = []
            status_message = f"Erreur chargement réservations : {exc}"
        self._apply_filters(status_message)

    def _apply_filters(self, status_message: str | None = None) -> None:
        query = self.query_one("#search-input", Input).value.strip().lower()
        mode = str(self.query_one("#filter-select", Select).value or "ALL").upper()
        result = list(self._items)

        if mode != "ALL":
            result = [x for x in result if _read_field(x, "statut", "status").upper() == mode]

        if query:
            result = [
                x
                for x in result
                if query in _read_field(x, "id_reservation", "id").lower()
                or query in self._membre_label(x).lower()
                or query in self._benevole_label(x).lower()
                or query in self._objets_label(x).lower()
            ]

        self._filtered = result
        table = self.query_one("#manage-table", DataTable)
        table.clear()
        for item in self._filtered:
            hd = _read_field(item, "heure_debut")[:5]
            hf = _read_field(item, "heure_fin")[:5]
            perm = f"{hd} - {hf}" if hd and hf else "—"
            table.add_row(
                _read_field(item, "id_reservation", "id"),
                self._membre_label(item),
                self._objets_label(item),
                _read_field(item, "date_prevu_emprunt") or "—",
                perm,
                _read_field(item, "date_prevu_retour") or "—",
                _read_field(item, "statut", "status") or "—",
                self._benevole_label(item),
            )

        self._set_selected(self._filtered[0] if self._filtered else None)
        summary = f"{len(self._filtered)} réservation(s) affichée(s)."
        msg = f"{status_message} — {summary}" if status_message else summary
        self.query_one("#manage-feedback", Static).update(msg)

    def _set_selected(self, item: dict[str, Any] | None) -> None:
        self._selected = item
        detail = self.query_one("#detail-box", Static)
        if not item:
            detail.update("Sélectionnez une réservation pour afficher ses détails.")
            return
        detail.update(
            f"ID : {_read_field(item, 'id_reservation', 'id') or '—'} | "
            f"Statut : {_read_field(item, 'statut', 'status') or '—'} | "
            f"Membre : {self._membre_label(item)} | "
            f"Bénévole : {self._benevole_label(item)}\n"
            f"Objets : {self._objets_label(item)} | "
            f"Retrait : {_read_field(item, 'date_prevu_emprunt') or '—'} | "
            f"Retour prévu : {_read_field(item, 'date_prevu_retour') or '—'}"
        )

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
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
        service = getattr(self.app, "reservation_service", None)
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
                _ReservationFormModal("create"),
                lambda msg: self._refresh_data(msg) if msg else None,
            )
        elif bid == "btn-edit":
            if not self._selected:
                self.query_one("#manage-feedback", Static).update("Veuillez sélectionner une réservation.")
                return
            self.app.push_screen(
                _ReservationFormModal("edit", self._selected),
                lambda msg: self._refresh_data(msg) if msg else None,
            )
        elif bid == "btn-retrait":
            if not self._selected or service is None:
                return
            try:
                rid = _read_field(self._selected, "id_reservation", "id")
                membre = _read_field(self._selected, "id_membre")
                objets = _read_ids_objets(self._selected)
                _, emprunt = service.valider_retrait(
                    id_reservation=rid,
                    id_membre=membre,
                    ids_objets=objets,
                    id_session=_get_current_session_id(self.app),
                )
                eid = _read_field(emprunt, "id_emprunt", "id")
                self._refresh_data(f"Retrait validé -> emprunt {eid}.")
            except Exception as exc:
                self.query_one("#manage-feedback", Static).update(f"Erreur : {exc}")
        elif bid == "btn-cancel-resa":
            if not self._selected or service is None:
                return
            try:
                rid = _read_field(self._selected, "id_reservation", "id")
                service.annuler_reservation(rid, _get_current_session_id(self.app))
                self._refresh_data(f"Réservation {rid} annulée.")
            except Exception as exc:
                self.query_one("#manage-feedback", Static).update(f"Erreur : {exc}")
        elif bid == "btn-expire":
            if service is None:
                return
            try:
                service.expirer_reservations_echues()
                self._refresh_data("Réservations échues expirées.")
            except Exception as exc:
                self.query_one("#manage-feedback", Static).update(f"Erreur : {exc}")
        elif bid == "btn-print":
            if service is None or not hasattr(service, "liste_imprimable"):
                return
            try:
                texte = service.liste_imprimable()
                self.query_one("#detail-box", Static).update(texte)
                self.query_one("#manage-feedback", Static).update("Liste imprimable affichée.")
            except Exception as exc:
                self.query_one("#manage-feedback", Static).update(f"Erreur : {exc}")