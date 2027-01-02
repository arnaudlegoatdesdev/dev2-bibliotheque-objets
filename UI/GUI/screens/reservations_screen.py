from __future__ import annotations

from collections.abc import Callable
from datetime import date, time
import subprocess
import tkinter as tk
from tkinter import ttk
from typing import Any

from datetime import date, datetime
from tkinter import filedialog
from typing import Any

from UI.GUI.components.pdf_export import export_table_pdf
from UI.GUI.theme import COLORS

from UI.GUI.state import GuiServices, GuiSession
from UI.GUI.theme import COLORS

OnNavigate = Callable[[str], None]

try:
    from Exceptions.application_exceptions import ApplicationException  # type: ignore[import-not-found]
except Exception:  # pragma: no cover
    ApplicationException = Exception  # type: ignore[assignment]


def _get_current_session_id(session: GuiSession | None) -> str:
    if session is None:
        return ""
    sid = getattr(session, "id_session", None) or getattr(session, "session_id", "")
    return str(sid or "").strip()


def _read_field(item: Any, *keys: str) -> str:
    if item is None:
        return ""
    target = item.get("_obj", item) if isinstance(item, dict) and "_obj" in item else item
    for key in keys:
        val = target.get(key) if isinstance(target, dict) else getattr(target, key, None)
        if val is not None and not isinstance(val, bool):
            if hasattr(val, "value") and not isinstance(val, (str, bytes, dict, list)):
                val = val.value
            if isinstance(val, time):
                return val.strftime("%H:%M")
            if hasattr(val, "isoformat"):
                return val.isoformat()[:10]
            text = str(val).strip()
            if text:
                return text
    return ""


def _read_ids_objets(item: Any) -> list[str]:
    if item is None:
        return []
    target = item.get("_obj", item) if isinstance(item, dict) and "_obj" in item else item
    raw = (
        target.get("ids_objets")
        if isinstance(target, dict)
        else getattr(target, "ids_objets", None)
    )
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


def _index_people_from_service(
    service: Any, keys: tuple[str, ...], out: dict[str, str]
) -> None:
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


def _load_membre_maps(services: GuiServices) -> tuple[dict[str, str], list[tuple[str, str]]]:
    labels: dict[str, str] = {}
    for attr in ("membre_service", "membres_service", "membre_repo", "user_service"):
        svc = getattr(services, attr, None)
        _index_people_from_service(
            svc,
            ("id_membre", "matricule", "id_utilisateur", "email", "id"),
            labels,
        )

    options: list[tuple[str, str]] = []
    seen_ids: set[str] = set()
    for attr in ("membre_service", "membres_service", "membre_repo"):
        svc = getattr(services, attr, None)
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


def _load_benevole_map(services: GuiServices, session: GuiSession | None) -> dict[str, str]:
    labels: dict[str, str] = {}
    for attr in ("user_service", "utilisateur_service", "auth_service", "membre_service"):
        svc = getattr(services, attr, None)
        _index_people_from_service(
            svc,
            ("matricule", "matricule_admin", "id_utilisateur", "id_membre", "email", "id"),
            labels,
        )

    if session is not None:
        user = getattr(session, "user", None)
        if user is not None:
            display = _extract_person_display(user)
            if display:
                for k in ("matricule", "matricule_admin", "id_utilisateur", "id", "email"):
                    val = _read_field(user, k).lower()
                    if val:
                        labels.setdefault(val, display)
    return labels


def _load_objet_map(services: GuiServices) -> dict[str, str]:
    labels: dict[str, str] = {}
    for attr in ("objet_service", "objets_service", "objet_repo"):
        service = getattr(services, attr, None)
        if service is None:
            continue
        raw_objets = _fetch_items(
            service, ("list_objets", "liste_objets", "lister", "list_all", "get_all")
        )
        for raw in raw_objets:
            obj = raw.get("_obj", raw) if isinstance(raw, dict) and "_obj" in raw else raw
            obj_id = _read_field(obj, "id_objet", "id").strip().upper()
            nom = _read_field(obj, "nom", "titre", "libelle", "designation").strip()
            if obj_id and nom:
                labels.setdefault(obj_id, nom)
        if labels:
            break
    return labels


def _load_objet_options(services: GuiServices) -> list[tuple[str, str]]:
    options: list[tuple[str, str]] = []
    seen: set[str] = set()
    for attr in ("objet_service", "objets_service", "objet_repo"):
        svc = getattr(services, attr, None)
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
    return date.fromisoformat(cleaned[:10])


def _parse_time(raw: str) -> time:
    cleaned = raw.strip()
    parts = cleaned.split(":")
    if len(parts) < 2:
        raise ValueError("Format d'heure attendu : HH:MM")
    return time(int(parts[0]), int(parts[1]))


def _initials(label: str) -> str:
    parts = [p.strip()[:1].upper() for p in str(label or "").split() if p.strip()]
    return "".join(parts[:2]) or "RS"


class _ReservationFormDialog(tk.Toplevel):
    """Modale Tkinter (sans emoji ni icône) pour créer ou modifier une réservation."""

    def __init__(
        self,
        parent: tk.Misc,
        services: GuiServices,
        session: GuiSession,
        action: str = "create",
        target: dict[str, Any] | None = None,
    ) -> None:
        toplevel = parent.winfo_toplevel()
        super().__init__(toplevel)
        self.services = services
        self.session = session
        self.action = action
        self.target = target or {}
        self.result_message: str | None = None

        self._membre_map: dict[str, str] = {}
        self._objet_map: dict[str, str] = {}

        is_edit = action == "edit"
        self.title("Modifier une réservation" if is_edit else "Nouvelle réservation")
        self.configure(bg=COLORS["bg"])
        self.resizable(False, False)
        try:
            self.transient(toplevel)
        except tk.TclError:
            pass
        self.grab_set()

        self._membre_var = tk.StringVar()
        self._objet_var = tk.StringVar()
        self._date_var = tk.StringVar()
        self._hdebut_var = tk.StringVar()
        self._hfin_var = tk.StringVar()

        self._build_form()
        self.protocol("WM_DELETE_WINDOW", self._cancel)

    def _build_form(self) -> None:
        is_edit = self.action == "edit"
        rid = _read_field(self.target, "id_reservation", "id")
        membre = _read_field(self.target, "id_membre")
        objets = _read_ids_objets(self.target)
        current_objet = objets[0] if objets else ""
        retrait = _read_field(self.target, "date_prevu_emprunt")
        h_debut = _read_field(self.target, "heure_debut")[:5]
        h_fin = _read_field(self.target, "heure_fin")[:5]

        membre_labels, membres = _load_membre_maps(self.services)
        objets_opts = _load_objet_options(self.services)

        if membre and all(val.lower() != membre.lower() for _, val in membres):
            membres.insert(0, (membre_labels.get(membre.lower(), membre), membre))
        if current_objet and all(val.lower() != current_objet.lower() for _, val in objets_opts):
            objets_opts.insert(0, (current_objet, current_objet))

        self._membre_map = {f"{label} ({val})": val for label, val in membres}
        self._objet_map = {f"{label} ({val})": val for label, val in objets_opts}

        card = tk.Frame(
            self,
            bg=COLORS["surface"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=22,
            pady=18,
        )
        card.pack(fill="both", expand=True, padx=16, pady=16)

        tk.Label(
            card,
            text="Modifier une réservation" if is_edit else "Nouvelle réservation",
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(anchor="w")
        tk.Label(
            card,
            text=(
                f"Réservation : {rid}"
                if is_edit
                else "Sélectionnez membre, objet, date et permanence."
            ),
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9),
        ).pack(anchor="w", pady=(2, 12))

        if not is_edit:
            tk.Label(
                card,
                text="Membre",
                bg=COLORS["surface"],
                fg=COLORS["muted"],
                font=("TkDefaultFont", 9, "bold"),
            ).pack(anchor="w")
            if self._membre_map:
                mem_displays = list(self._membre_map.keys())
                default_mem = next(
                    (k for k, v in self._membre_map.items() if v.lower() == membre.lower()),
                    mem_displays[0],
                )
                self._membre_var.set(default_mem)
                ttk.Combobox(
                    card,
                    textvariable=self._membre_var,
                    values=mem_displays,
                    state="readonly",
                    width=48,
                ).pack(fill="x", pady=(3, 10))
            else:
                self._membre_var.set(membre)
                ttk.Entry(card, textvariable=self._membre_var, width=51).pack(
                    fill="x", pady=(3, 10)
                )

        tk.Label(
            card,
            text="Objet",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        if self._objet_map:
            obj_displays = list(self._objet_map.keys())
            default_obj = next(
                (k for k, v in self._objet_map.items() if v.lower() == current_objet.lower()),
                obj_displays[0],
            )
            self._objet_var.set(default_obj)
            ttk.Combobox(
                card,
                textvariable=self._objet_var,
                values=obj_displays,
                state="readonly",
                width=48,
            ).pack(fill="x", pady=(3, 10))
        else:
            self._objet_var.set(current_objet)
            ttk.Entry(card, textvariable=self._objet_var, width=51).pack(
                fill="x", pady=(3, 10)
            )

        self._date_var.set(retrait)
        tk.Label(
            card,
            text="Date de retrait (YYYY-MM-DD)",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        ttk.Entry(card, textvariable=self._date_var, width=51).pack(fill="x", pady=(3, 10))

        self._hdebut_var.set(h_debut or "09:00")
        self._hfin_var.set(h_fin or "12:00")
        row_h = tk.Frame(card, bg=COLORS["surface"])
        row_h.pack(fill="x", pady=(0, 10))
        row_h.columnconfigure(0, weight=1)
        row_h.columnconfigure(1, weight=1)

        left = tk.Frame(row_h, bg=COLORS["surface"])
        left.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        tk.Label(
            left,
            text="Heure début (HH:MM)",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        ttk.Entry(left, textvariable=self._hdebut_var, width=22).pack(fill="x", pady=(3, 0))

        right = tk.Frame(row_h, bg=COLORS["surface"])
        right.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        tk.Label(
            right,
            text="Heure fin (HH:MM)",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        ttk.Entry(right, textvariable=self._hfin_var, width=22).pack(fill="x", pady=(3, 0))

        self.err_lbl = tk.Label(
            card,
            text="",
            bg=COLORS["err_bg"],
            fg=COLORS["err_fg"],
            font=("TkDefaultFont", 9),
            anchor="w",
            padx=10,
            pady=6,
            wraplength=420,
        )

        btns = tk.Frame(card, bg=COLORS["surface"])
        btns.pack(fill="x", pady=(8, 0))
        ttk.Button(btns, text="Annuler", command=self._cancel).pack(side="right", padx=(8, 0))
        ttk.Button(
            btns, text="Valider", style="Accent.TButton", command=self._submit
        ).pack(side="right")

    def _show_error(self, msg: str) -> None:
        self.err_lbl.configure(text=msg)
        if not self.err_lbl.winfo_manager():
            self.err_lbl.pack(fill="x", pady=(0, 8))

    def _cancel(self) -> None:
        self.result_message = None
        self.grab_release()
        self.destroy()

    def _submit(self) -> None:
        service = getattr(self.services, "reservation_service", None) or getattr(
            self.services, "reservations_service", None
        )
        if service is None:
            self._show_error("Service réservation indisponible.")
            return

        raw_obj = self._objet_var.get().strip()
        id_objet = self._objet_map.get(raw_obj, raw_obj)
        try:
            retrait = _parse_date_opt(self._date_var.get())
            h_debut = _parse_time(self._hdebut_var.get())
            h_fin = _parse_time(self._hfin_var.get())
        except Exception as exc:
            self._show_error(f"Erreur : {exc}")
            return

        if retrait is None or not id_objet:
            self._show_error("L'objet et la date de retrait sont obligatoires.")
            return

        session_id = _get_current_session_id(self.session)
        try:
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
                self.result_message = f"Succès : réservation {rid} modifiée."
            else:
                raw_mem = self._membre_var.get().strip()
                id_membre = self._membre_map.get(raw_mem, raw_mem)
                if not id_membre:
                    self._show_error("Le membre est obligatoire.")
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
                self.result_message = f"Succès : réservation {rid} créée."

            self.grab_release()
            self.destroy()
        except ApplicationException as exc:
            self._show_error(str(exc))
        except Exception as exc:
            self._show_error(f"{type(exc).__name__}: {exc}")


class _ListeImprimableDialog(tk.Toplevel):
    """Aperçu de la liste imprimable avec boutons bien visibles et ancrés en bas."""

    def __init__(self, parent: tk.Misc, text_content: str) -> None:
        toplevel = parent.winfo_toplevel()
        super().__init__(toplevel)
        self._text_content = text_content

        self.title("Liste imprimable des réservations")
        self.configure(bg=COLORS["bg"])
        self.geometry("820x520")
        self.minsize(640, 420)
        try:
            self.transient(toplevel)
        except tk.TclError:
            pass
        self.grab_set()

        self._build_ui()
        self.update_idletasks()
        self.protocol("WM_DELETE_WINDOW", self._close)

    def _build_ui(self) -> None:
        card = tk.Frame(
            self,
            bg=COLORS["surface"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=18,
            pady=16,
        )
        card.pack(fill="both", expand=True, padx=14, pady=14)

        tk.Label(
            card,
            text="Liste imprimable des réservations",
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(side="top", anchor="w", pady=(0, 10))

        btns = tk.Frame(card, bg=COLORS["surface"])
        btns.pack(side="bottom", fill="x", pady=(6, 0))

        self._status_lbl = tk.Label(
            card,
            text="",
            bg=COLORS["surface_alt"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 9),
            anchor="w",
            padx=10,
            pady=6,
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        self._status_lbl.pack(side="bottom", fill="x", pady=(0, 8))

        text_frame = tk.Frame(
            card,
            bg=COLORS["surface_alt"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        text_frame.pack(side="top", fill="both", expand=True, pady=(0, 8))

        txt = tk.Text(
            text_frame,
            wrap="none",
            bg=COLORS["surface_alt"],
            fg=COLORS["text"],
            font=("TkFixedFont", 9),
            relief="flat",
            padx=10,
            pady=10,
        )
        txt.insert("1.0", self._text_content)
        txt.configure(state="disabled")

        y_scroll = ttk.Scrollbar(text_frame, orient="vertical", command=txt.yview)
        x_scroll = ttk.Scrollbar(text_frame, orient="horizontal", command=txt.xview)
        txt.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)
        txt.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")
        text_frame.rowconfigure(0, weight=1)
        text_frame.columnconfigure(0, weight=1)

        tk.Button(
            btns,
            text="Fermer",
            command=self._close,
            bg=COLORS["surface_alt"],
            fg=COLORS["text"],
            activebackground=COLORS["border"],
            activeforeground=COLORS["text"],
            relief="solid",
            bd=1,
            padx=16,
            pady=6,
            font=("TkDefaultFont", 10),
            cursor="hand2",
        ).pack(side="right")

        tk.Button(
            btns,
            text="Imprimer",
            command=self._send_printer,
            bg=COLORS["accent"],
            fg="#FFFFFF",
            activebackground=COLORS["accent"],
            activeforeground="#FFFFFF",
            relief="flat",
            bd=0,
            padx=18,
            pady=6,
            font=("TkDefaultFont", 10, "bold"),
            cursor="hand2",
        ).pack(side="right", padx=(0, 8))

    def _send_printer(self) -> None:
        try:
            proc = subprocess.run(
                ["lp", "-t", "Reservations_Liste"],
                input=self._text_content,
                capture_output=True,
                text=True,
                check=False,
                timeout=10,
            )
            if proc.returncode == 0:
                self._status_lbl.configure(text="Liste envoyée à l'imprimante.")
            else:
                err = (proc.stderr or proc.stdout or "commande lp indisponible").strip()
                self._status_lbl.configure(text=f"Impression impossible : {err}")
        except Exception as exc:
            self._status_lbl.configure(text=f"Impression impossible : {exc}")

    def _close(self) -> None:
        self.grab_release()
        self.destroy()


class ReservationsScreen(ttk.Frame):
    """Écran Tkinter de gestion des réservations (sans emoji ni icône)."""

    COLUMNS: tuple[tuple[str, str, int], ...] = (
        ("num", "N°", 50),
        ("id_reservation", "ID", 98),
        ("membre", "Membre", 165),
        ("objets", "Objets", 230),
        ("date_prevu_emprunt", "Retrait", 106),
        ("permanence", "Permanence", 118),
        ("date_prevu_retour", "Retour prévu", 112),
        ("statut", "Statut", 108),
        ("benevole", "Bénévole", 155),
    )

    _FILTER_MAP: dict[str, str] = {
        "Tous": "ALL",
        "Confirmée": "CONFIRMEE",
        "Terminée": "TERMINEE",
        "Annulée": "ANNULEE",
        "Expirée": "EXPIREE",
    }

    def __init__(
        self,
        parent: tk.Misc,
        services: GuiServices,
        session: GuiSession | None = None,
        on_navigate: OnNavigate | None = None,
    ) -> None:
        super().__init__(parent, style="App.TFrame")
        self.services = services
        self.session = session if session is not None else GuiSession()
        self.on_navigate = on_navigate

        self._items: list[dict[str, Any]] = []
        self._filtered: list[dict[str, Any]] = []
        self._selected: dict[str, Any] | None = None
        self._iid_to_index: dict[str, int] = {}
        self._detail_vars: dict[str, tk.StringVar] = {}

        self._membre_labels: dict[str, str] = {}
        self._benevole_labels: dict[str, str] = {}
        self._objet_labels: dict[str, str] = {}
        self._last_tree_width: int = 0

        self._configure_styles()
        self._build_ui()
        self._refresh_data()

    @property
    def _reservation_service(self) -> Any:
        return getattr(self.services, "reservation_service", None) or getattr(
            self.services, "reservations_service", None
        )

    def _configure_styles(self) -> None:
        style = ttk.Style(self)
        style.configure(
            "Modern.Treeview",
            background=COLORS["surface"],
            fieldbackground=COLORS["surface"],
            foreground=COLORS["text"],
            rowheight=28,
            borderwidth=0,
            font=("TkDefaultFont", 10),
        )
        style.configure(
            "Modern.Treeview.Heading",
            background=COLORS["surface_alt"],
            foreground=COLORS["muted"],
            relief="flat",
            padding=(4, 6),
            font=("TkDefaultFont", 9, "bold"),
        )
        style.map(
            "Modern.Treeview",
            background=[("selected", COLORS["accent"])],
            foreground=[("selected", "#FFFFFF")],
        )

    def _build_ui(self) -> None:
        panel = tk.Frame(self, bg=COLORS["bg"], padx=24, pady=18)
        panel.pack(fill="both", expand=True)

        # En-tête
        top = tk.Frame(panel, bg=COLORS["bg"])
        top.pack(fill="x", pady=(0, 14))

        title_col = tk.Frame(top, bg=COLORS["bg"])
        title_col.pack(side="left")
        tk.Label(
            title_col,
            text="Gestion des réservations",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 20, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_col,
            text="Planification, modification, validation de retrait et annulation.",
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 10),
        ).pack(anchor="w", pady=(2, 0))

        right_col = tk.Frame(top, bg=COLORS["bg"])
        right_col.pack(side="right")

        self._count_canvas = tk.Canvas(
            right_col,
            width=144,
            height=32,
            bg=COLORS["bg"],
            highlightthickness=0,
            bd=0,
        )
        self._count_canvas.pack(side="left", padx=(0, 10))
        self._count_canvas.create_rectangle(
            1, 1, 143, 31, fill=COLORS["surface"], outline=COLORS["border"], width=1
        )
        self._count_text = self._count_canvas.create_text(
            72,
            16,
            text="0 réservation",
            fill=COLORS["text"],
            font=("TkDefaultFont", 9, "bold"),
        )
        ttk.Button(
            right_col,
            text="Rafraîchir",
            command=lambda: self._refresh_data("Liste actualisée."),
        ).pack(side="left")

        # Barre recherche + filtre
        toolbar = tk.Frame(
            panel,
            bg=COLORS["surface"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=14,
            pady=10,
        )
        toolbar.pack(fill="x", pady=(0, 12))

        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(toolbar, textvariable=self.search_var, width=42)
        search_entry.pack(side="left", padx=(0, 10))
        search_entry.bind("<Return>", lambda _e: self._apply_filters())

        self.filter_statut_var = tk.StringVar(value="Tous")
        statut_cb = ttk.Combobox(
            toolbar,
            textvariable=self.filter_statut_var,
            values=tuple(self._FILTER_MAP.keys()),
            state="readonly",
            width=18,
        )
        statut_cb.pack(side="left", padx=(0, 10))
        statut_cb.bind("<<ComboboxSelected>>", lambda _e: self._apply_filters())

        ttk.Button(
            toolbar,
            text="Filtrer",
            style="Accent.TButton",
            command=self._apply_filters,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(toolbar, text="Réinitialiser", command=self._reset_filters).pack(
            side="left"
        )

        # Tableau principal (pleine largeur)
        table_card = tk.Frame(
            panel,
            bg=COLORS["surface"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=2,
            pady=2,
        )
        table_card.pack(fill="both", expand=True, pady=(0, 12))

        cols = [c[0] for c in self.COLUMNS]
        self.tree = ttk.Treeview(
            table_card,
            columns=cols,
            show="headings",
            selectmode="browse",
            style="Modern.Treeview",
        )
        self.tree.tag_configure("odd", background=COLORS["surface"])
        self.tree.tag_configure("even", background=COLORS["surface_alt"])

        for key, title, width in self.COLUMNS:
            col_anchor = "center" if key == "num" else "w"
            self.tree.heading(key, text=title, anchor=col_anchor)
            self.tree.column(
                key,
                width=width,
                minwidth=max(44, min(width, 90)),
                anchor=col_anchor,
                stretch=True,
            )

        y_scroll = ttk.Scrollbar(table_card, orient="vertical", command=self.tree.yview)
        x_scroll = ttk.Scrollbar(table_card, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")
        table_card.rowconfigure(0, weight=1)
        table_card.columnconfigure(0, weight=1)

        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.tree.bind("<Configure>", self._on_tree_resize)

        # Fiche détaillée
        detail_shell = tk.Frame(
            panel,
            bg=COLORS["surface"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        detail_shell.pack(fill="x", pady=(0, 12))

        tk.Frame(detail_shell, bg=COLORS["accent"], width=4).pack(side="left", fill="y")

        detail_card = tk.Frame(detail_shell, bg=COLORS["surface"], padx=18, pady=14)
        detail_card.pack(side="left", fill="both", expand=True)

        detail_header = tk.Frame(detail_card, bg=COLORS["surface"])
        detail_header.pack(fill="x")

        self._badge_canvas = tk.Canvas(
            detail_header,
            width=42,
            height=42,
            bg=COLORS["surface"],
            highlightthickness=0,
            bd=0,
        )
        self._badge_canvas.pack(side="left", padx=(0, 12))
        self._badge_canvas.create_oval(
            2, 2, 40, 40, fill=COLORS["surface_alt"], outline=COLORS["border"], width=1
        )
        self._badge_text = self._badge_canvas.create_text(
            21,
            21,
            text="—",
            fill=COLORS["accent"],
            font=("TkDefaultFont", 10, "bold"),
        )

        title_info = tk.Frame(detail_header, bg=COLORS["surface"])
        title_info.pack(side="left", fill="x", expand=True)

        self._detail_title_var = tk.StringVar(value="Aucune réservation sélectionnée")
        tk.Label(
            title_info,
            textvariable=self._detail_title_var,
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(anchor="w")

        self._detail_sub_var = tk.StringVar(
            value="Sélectionnez une réservation pour afficher ses détails."
        )
        tk.Label(
            title_info,
            textvariable=self._detail_sub_var,
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9),
        ).pack(anchor="w", pady=(1, 0))

        self._statut_canvas = tk.Canvas(
            detail_header,
            width=136,
            height=26,
            bg=COLORS["surface"],
            highlightthickness=0,
            bd=0,
        )
        self._statut_canvas.pack(side="right")
        self._statut_rect = self._statut_canvas.create_rectangle(
            1, 1, 135, 25, fill=COLORS["surface_alt"], outline=COLORS["border"], width=1
        )
        self._statut_text = self._statut_canvas.create_text(
            68,
            13,
            text="—",
            fill=COLORS["muted"],
            font=("TkDefaultFont", 8, "bold"),
        )

        tk.Frame(detail_card, bg=COLORS["border"], height=1).pack(fill="x", pady=(12, 12))

        detail_grid = tk.Frame(detail_card, bg=COLORS["surface"])
        detail_grid.pack(fill="x")

        fields = (
            ("membre", "Membre"),
            ("benevole", "Bénévole"),
            ("retrait", "Retrait"),
            ("permanence", "Permanence"),
            ("retour", "Retour prévu"),
            ("cloture", "Clôture"),
            ("objets", "Objets"),
        )
        for idx, (key, label) in enumerate(fields):
            row = idx // 4
            col = idx % 4
            detail_grid.columnconfigure(col, weight=1)
            cell = tk.Frame(detail_grid, bg=COLORS["surface"])
            cell.grid(
                row=row,
                column=col,
                sticky="w",
                padx=(0, 20 if col < 3 else 0),
                pady=(0, 8 if row == 0 else 0),
            )
            tk.Label(
                cell,
                text=label.upper(),
                bg=COLORS["surface"],
                fg=COLORS["muted"],
                font=("TkDefaultFont", 8, "bold"),
            ).pack(anchor="w")
            var = tk.StringVar(value="—")
            self._detail_vars[key] = var
            tk.Label(
                cell,
                textvariable=var,
                bg=COLORS["surface"],
                fg=COLORS["text"],
                font=("TkDefaultFont", 10),
                wraplength=240,
                justify="left",
            ).pack(anchor="w", pady=(1, 0))

        # Barre d'actions (alignée sur le TUI)
        bottom_bar = tk.Frame(panel, bg=COLORS["bg"])
        bottom_bar.pack(fill="x", pady=(0, 10))

        ttk.Button(
            bottom_bar,
            text="Créer",
            style="Accent.TButton",
            command=self._on_create,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(bottom_bar, text="Modifier", command=self._on_edit).pack(
            side="left", padx=(0, 6)
        )
        ttk.Button(
            bottom_bar, text="Valider retrait", command=self._on_retrait
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            bottom_bar, text="Annuler résa", command=self._on_cancel_resa
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            bottom_bar, text="Expirer échues", command=self._on_expire
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            bottom_bar,  # ou actions_left selon ton écran
            text="Exporter PDF",
            command=self._on_export_pdf,
        ).pack(side="left", padx=(6, 0))

        # Feedback discret
        self.feedback_label = tk.Label(
            panel,
            text="",
            bg=COLORS["surface_alt"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 9),
            anchor="w",
            padx=12,
            pady=7,
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        self.feedback_label.pack(fill="x")

    def _on_tree_resize(self, event: tk.Event[tk.Misc]) -> None:
        available = int(getattr(event, "width", 0) or 0)
        if available <= 120 or available == self._last_tree_width:
            return
        self._last_tree_width = available

        base_total = sum(w for _k, _t, w in self.COLUMNS)
        if base_total <= 0:
            return

        if available > base_total:
            extra = available - base_total
            weights = {
                "objets": 0.36,
                "membre": 0.28,
                "benevole": 0.24,
                "permanence": 0.12,
            }
            for key, _title, base_w in self.COLUMNS:
                add = int(extra * weights.get(key, 0.0))
                self.tree.column(key, width=base_w + add)
        else:
            for key, _title, base_w in self.COLUMNS:
                self.tree.column(key, width=base_w)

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

    @staticmethod
    def _permanence_label(item: dict[str, Any]) -> str:
        hd = _read_field(item, "heure_debut")[:5]
        hf = _read_field(item, "heure_fin")[:5]
        return f"{hd} - {hf}" if hd and hf else "—"

    def _set_count(self, total: int) -> None:
        label = f"{total} réservation{'s' if total > 1 else ''}"
        self._count_canvas.itemconfigure(self._count_text, text=label)

    def _set_feedback(self, level: str, message: str) -> None:
        prefix, bg, fg = {
            "ok": ("[OK]", COLORS["ok_bg"], COLORS["ok_fg"]),
            "warn": ("[WARN]", COLORS["warn_bg"], COLORS["warn_fg"]),
            "err": ("[ERR]", COLORS["err_bg"], COLORS["err_fg"]),
        }.get(level, ("[INFO]", COLORS["surface_alt"], COLORS["text"]))
        self.feedback_label.configure(
            text=f"{prefix} {message}",
            bg=bg,
            fg=fg,
            highlightbackground=fg,
        )

    def _reset_filters(self) -> None:
        self.search_var.set("")
        self.filter_statut_var.set("Tous")
        self._apply_filters("Filtres réinitialisés.")

    def _refresh_data(self, status_message: str | None = None) -> None:
        self._membre_labels, _ = _load_membre_maps(self.services)
        self._benevole_labels = _load_benevole_map(self.services, self.session)
        self._objet_labels = _load_objet_map(self.services)
        service = self._reservation_service
        try:
            if service is None:
                raw: list[Any] = []
            elif hasattr(service, "lister"):
                raw = list(service.lister() or [])
            else:
                raw = []
            self._items = [x if isinstance(x, dict) else {"_obj": x} for x in raw]
        except Exception as exc:
            self._items = []
            status_message = f"Erreur chargement réservations : {exc}"
        self._apply_filters(status_message)

    def _apply_filters(self, status_message: str | None = None) -> None:
        query = self.search_var.get().strip().lower()
        mode = self._FILTER_MAP.get(self.filter_statut_var.get(), "ALL")
        result = list(self._items)

        if mode != "ALL":
            result = [
                x for x in result if _read_field(x, "statut", "status").upper() == mode
            ]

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
        self._set_count(len(self._filtered))

        self.tree.delete(*self.tree.get_children())
        self._iid_to_index.clear()

        for index, item in enumerate(self._filtered):
            iid = f"row_{index}"
            self._iid_to_index[iid] = index
            tag = "even" if index % 2 else "odd"
            self.tree.insert(
                "",
                "end",
                iid=iid,
                tags=(tag,),
                values=(
                    str(index + 1),
                    _read_field(item, "id_reservation", "id") or "—",
                    self._membre_label(item),
                    self._objets_label(item),
                    _read_field(item, "date_prevu_emprunt") or "—",
                    self._permanence_label(item),
                    _read_field(item, "date_prevu_retour") or "—",
                    _read_field(item, "statut", "status") or "—",
                    self._benevole_label(item),
                ),
            )

        if self._filtered:
            self.tree.selection_set("row_0")
            self._set_selected(self._filtered[0])
        else:
            self._set_selected(None)

        summary = f"{len(self._filtered)} réservation(s) affichée(s)."
        msg = f"{status_message} — {summary}" if status_message else summary
        self._set_feedback("info", msg)

    def _set_selected(self, item: dict[str, Any] | None) -> None:
        self._selected = item
        if not item:
            self._detail_title_var.set("Aucune réservation sélectionnée")
            self._detail_sub_var.set(
                "Sélectionnez une réservation pour afficher ses détails."
            )
            self._badge_canvas.itemconfigure(self._badge_text, text="—")
            self._statut_canvas.itemconfigure(
                self._statut_rect, fill=COLORS["surface_alt"], outline=COLORS["border"]
            )
            self._statut_canvas.itemconfigure(
                self._statut_text, text="—", fill=COLORS["muted"]
            )
            for var in self._detail_vars.values():
                var.set("—")
            return

        rid = _read_field(item, "id_reservation", "id") or "—"
        statut_txt = _read_field(item, "statut", "status") or "—"
        statut_up = statut_txt.upper()
        membre_lbl = self._membre_label(item)
        benevole_lbl = self._benevole_label(item)

        self._detail_title_var.set(f"{rid} — {membre_lbl}")
        self._detail_sub_var.set(f"Bénévole : {benevole_lbl}")
        self._badge_canvas.itemconfigure(self._badge_text, text=_initials(membre_lbl))

        if "CONF" in statut_up:
            bg_pill, fg_pill = COLORS["surface_alt"], COLORS["accent"]
        elif "TERM" in statut_up:
            bg_pill, fg_pill = COLORS["ok_bg"], COLORS["ok_fg"]
        else:
            bg_pill, fg_pill = COLORS["err_bg"], COLORS["err_fg"]

        self._statut_canvas.itemconfigure(
            self._statut_rect, fill=bg_pill, outline=fg_pill
        )
        self._statut_canvas.itemconfigure(
            self._statut_text, text=statut_txt, fill=fg_pill
        )

        self._detail_vars["membre"].set(membre_lbl)
        self._detail_vars["benevole"].set(benevole_lbl)
        self._detail_vars["retrait"].set(_read_field(item, "date_prevu_emprunt") or "—")
        self._detail_vars["permanence"].set(self._permanence_label(item))
        self._detail_vars["retour"].set(_read_field(item, "date_prevu_retour") or "—")
        self._detail_vars["cloture"].set(_read_field(item, "date_cloture") or "—")
        self._detail_vars["objets"].set(self._objets_label(item))

    def _on_tree_select(self, _event: tk.Event[tk.Misc]) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        idx = self._iid_to_index.get(sel[0])
        if idx is not None and 0 <= idx < len(self._filtered):
            self._set_selected(self._filtered[idx])

    def _on_create(self) -> None:
        dlg = _ReservationFormDialog(self, self.services, self.session, action="create")
        self.wait_window(dlg)
        if dlg.result_message:
            self._refresh_data(dlg.result_message)

    def _on_edit(self) -> None:
        if not self._selected:
            self._set_feedback("err", "Veuillez sélectionner une réservation.")
            return
        dlg = _ReservationFormDialog(
            self,
            self.services,
            self.session,
            action="edit",
            target=self._selected,
        )
        self.wait_window(dlg)
        if dlg.result_message:
            self._refresh_data(dlg.result_message)

    def _on_retrait(self) -> None:
        service = self._reservation_service
        if not self._selected or service is None:
            self._set_feedback("warn", "Sélectionnez une réservation.")
            return
        try:
            rid = _read_field(self._selected, "id_reservation", "id")
            membre = _read_field(self._selected, "id_membre")
            objets = _read_ids_objets(self._selected)
            _, emprunt = service.valider_retrait(
                id_reservation=rid,
                id_membre=membre,
                ids_objets=objets,
                id_session=_get_current_session_id(self.session),
            )
            eid = _read_field(emprunt, "id_emprunt", "id")
            self._refresh_data(f"Retrait validé -> emprunt {eid}.")
        except Exception as exc:
            self._set_feedback("err", f"Erreur : {exc}")

    def _on_cancel_resa(self) -> None:
        service = self._reservation_service
        if not self._selected or service is None:
            self._set_feedback("warn", "Sélectionnez une réservation.")
            return
        try:
            rid = _read_field(self._selected, "id_reservation", "id")
            service.annuler_reservation(rid, _get_current_session_id(self.session))
            self._refresh_data(f"Réservation {rid} annulée.")
        except Exception as exc:
            self._set_feedback("err", f"Erreur : {exc}")

    def _on_expire(self) -> None:
        service = self._reservation_service
        if service is None:
            return
        try:
            service.expirer_reservations_echues()
            self._refresh_data("Réservations échues expirées.")
        except Exception as exc:
            self._set_feedback("err", f"Erreur : {exc}")

    def _on_print(self) -> None:
        service = self._reservation_service
        if service is None or not hasattr(service, "liste_imprimable"):
            self._set_feedback("err", "liste_imprimable indisponible.")
            return
        try:
            texte = service.liste_imprimable()
        except Exception as exc:
            self._set_feedback("err", f"Erreur : {exc}")
            return
        dlg = _ListeImprimableDialog(self, text_content=texte)
        self.wait_window(dlg)

    def _active_filter_summary(self) -> str:
        parts: list[str] = []
        search_var = getattr(self, "search_var", None)
        if search_var is not None:
            query = search_var.get().strip()
            if query:
                parts.append(f"Recherche : {query}")
        statut_var = getattr(self, "filter_statut_var", None)
        if statut_var is not None:
            statut = statut_var.get().strip()
            if statut and not statut.lower().startswith("tous"):
                parts.append(f"Statut : {statut}")
        return " | ".join(parts) if parts else "Aucun filtre actif"

    def _collect_displayed_rows(self) -> tuple[list[str], list[list[str]]]:
        headers = [title for _key, title, _width in self.COLUMNS]
        items = self._filtered if getattr(self, "_filtered", None) is not None else self._items

        rows: list[list[str]] = []
        for index, item in enumerate(items):
            rid = _read_resa_field(item, "id_reservation", "id") or "—"
            membre_lbl = self._membre_label(item)
            objets_lbl = self._objets_label(item)
            retrait = _format_resa_date(_read_resa_field(item, "date_prevu_emprunt"))
            permanence = self._permanence_label(item)
            retour = _format_resa_date(_read_resa_field(item, "date_prevu_retour"))
            statut = _read_resa_field(item, "statut", "status") or "—"
            benevole_lbl = self._benevole_label(item)

            row_by_key = {
                "num": str(index + 1),
                "id_reservation": rid,
                "membre": membre_lbl,
                "objets": objets_lbl,
                "date_prevu_emprunt": retrait,
                "permanence": permanence,
                "date_prevu_retour": retour,
                "statut": statut,
                "benevole": benevole_lbl,
            }
            rows.append(
                [row_by_key.get(key, "—") for key, _title, _width in self.COLUMNS]
            )
        return headers, rows

    def _on_export_pdf(self) -> None:
        headers, rows = self._collect_displayed_rows()
        if not rows:
            self._set_feedback("warn", "Aucune réservation affichée à exporter en PDF.")
            return

        default_name = (
            f"reservations_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        )
        target_path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="Enregistrer les réservations en PDF",
            defaultextension=".pdf",
            initialfile=default_name,
            filetypes=[("Fichiers PDF", "*.pdf"), ("Tous les fichiers", "*.*")],
        )
        if not target_path:
            return

        ratios = tuple(max(0.05, width / 100.0) for _key, _title, width in self.COLUMNS)
        status_col = "Statut" if "Statut" in headers else None

        try:
            engine = export_table_pdf(
                target_path=target_path,
                title="Liste des réservations",
                footer_label="Bibliothèque - Export réservations",
                headers=headers,
                rows=rows,
                filter_summary=self._active_filter_summary(),
                generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
                colors_cfg=COLORS,
                ratios=ratios,
                status_column=status_col,
                landscape_mode=True,
            )
            self._set_feedback(
                "ok", f"PDF exporté ({engine}, {len(rows)} réservation(s)) : {target_path}"
            )
        except Exception as exc:
            self._set_feedback(
                "err", f"Erreur export PDF : {type(exc).__name__}: {exc}"
            )


def _read_resa_field(item: Any, *keys: str) -> str:
    target = item.get("_obj", item) if isinstance(item, dict) and "_obj" in item else item
    for key in keys:
        val = None
        if isinstance(target, dict) and key in target:
            val = target[key]
        elif hasattr(target, key):
            val = getattr(target, key)
        if val is None or isinstance(val, bool):
            continue
        if hasattr(val, "value") and not isinstance(val, (str, bytes, dict, list)):
            val = val.value
        if isinstance(val, datetime):
            return val.strftime("%Y-%m-%d")
        if isinstance(val, date):
            return val.isoformat()
        text = str(val).strip()
        if text:
            return text
    return ""

def _format_resa_date(raw: str) -> str:
    text = (raw or "").strip()
    return text[:10] if text else "—"