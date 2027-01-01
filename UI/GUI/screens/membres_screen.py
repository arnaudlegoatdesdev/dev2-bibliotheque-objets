from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
import html
import io
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk
from typing import Any

from UI.GUI.state import GuiServices, GuiSession
from UI.GUI.theme import COLORS

OnNavigate = Callable[[str], None]

try:
    from Exceptions.application_exceptions import ApplicationException  # type: ignore[import-not-found]
except Exception:  # pragma: no cover
    ApplicationException = Exception  # type: ignore[assignment]


def _read_attr(item: Any, *keys: str) -> Any:
    if item is None:
        return None
    target = item.get("_obj", item) if isinstance(item, dict) and "_obj" in item else item
    for key in keys:
        if isinstance(target, dict) and key in target:
            return target[key]
        if hasattr(target, key):
            return getattr(target, key)
    return None


def _read_field(item: Any, *keys: str) -> str:
    val = _read_attr(item, *keys)
    if val is None or isinstance(val, bool):
        return ""
    if hasattr(val, "value") and not isinstance(val, (str, bytes, dict, list)):
        val = val.value
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, date):
        return val.isoformat()
    if hasattr(val, "isoformat"):
        return str(val.isoformat())[:10]
    return str(val).strip()


def _format_date_only(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return "—"
    return text[:10]


def _initials(prenom: str, nom: str) -> str:
    parts = [p.strip()[:1].upper() for p in (prenom, nom) if p and p.strip()]
    return "".join(parts[:2]) or "MB"


def _get_session_id(session: GuiSession | None) -> str:
    if session is None:
        return ""
    for attr in ("id_session", "session_id"):
        val = getattr(session, attr, None)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


class _MembreDialog(tk.Toplevel):
    """Modale de création (avec abonnement) ou modification d'un membre."""

    def __init__(
        self,
        parent: tk.Misc,
        membre_service: Any,
        session: GuiSession,
        action: str,
        target_membre: dict[str, Any] | None = None,
        formule_choices: list[str] | None = None,
    ) -> None:
        toplevel = parent.winfo_toplevel()
        super().__init__(toplevel)
        self.membre_service = membre_service
        self.session = session
        self.action = action
        self.target_membre = target_membre or {}
        self.formule_choices = formule_choices or []
        self.result_message: str | None = None

        self.title("Nouveau membre" if action == "create" else "Modifier membre")
        self.configure(bg=COLORS["bg"])
        self.resizable(False, False)
        try:
            self.transient(toplevel)
        except tk.TclError:
            pass
        self.grab_set()

        self._nom_var = tk.StringVar(value=_read_field(self.target_membre, "nom"))
        self._prenom_var = tk.StringVar(value=_read_field(self.target_membre, "prenom"))
        self._tel_var = tk.StringVar(
            value=_read_field(self.target_membre, "telephone", "tel")
        )
        self._email_var = tk.StringVar(value=_read_field(self.target_membre, "email"))
        self._adresse_var = tk.StringVar(
            value=_read_field(self.target_membre, "adresse")
        )
        self._formule_var = tk.StringVar(
            value=self.formule_choices[0] if self.formule_choices else ""
        )
        self._build_form()
        self.protocol("WM_DELETE_WINDOW", self._cancel)

    def _build_form(self) -> None:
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
            text="Créer un membre" if self.action == "create" else "Modifier le membre",
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(anchor="w", pady=(0, 10))

        for label, var in (
            ("Nom", self._nom_var),
            ("Prénom", self._prenom_var),
            ("Téléphone", self._tel_var),
            ("E-mail", self._email_var),
            ("Adresse", self._adresse_var),
        ):
            tk.Label(
                card,
                text=label,
                bg=COLORS["surface"],
                fg=COLORS["muted"],
                font=("TkDefaultFont", 9, "bold"),
            ).pack(anchor="w")
            ttk.Entry(card, textvariable=var, width=48).pack(fill="x", pady=(2, 8))

        if self.action == "create" and self.formule_choices:
            tk.Label(
                card,
                text="Formule d'abonnement initiale",
                bg=COLORS["surface"],
                fg=COLORS["muted"],
                font=("TkDefaultFont", 9, "bold"),
            ).pack(anchor="w")
            ttk.Combobox(
                card,
                textvariable=self._formule_var,
                values=self.formule_choices,
                state="readonly",
                width=45,
            ).pack(fill="x", pady=(2, 10))

        self.err_lbl = tk.Label(
            card,
            text="",
            bg=COLORS["err_bg"],
            fg=COLORS["err_fg"],
            font=("TkDefaultFont", 9),
            anchor="w",
            padx=10,
            pady=6,
            wraplength=400,
        )

        btns = tk.Frame(card, bg=COLORS["surface"])
        btns.pack(fill="x", pady=(8, 0))
        ttk.Button(btns, text="Annuler", command=self._cancel).pack(
            side="right", padx=(8, 0)
        )
        ttk.Button(
            btns, text="Enregistrer", style="Accent.TButton", command=self._submit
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
        if self.membre_service is None:
            self._show_error("Service membre indisponible.")
            return
        nom = self._nom_var.get().strip()
        prenom = self._prenom_var.get().strip()
        telephone = self._tel_var.get().strip() or None
        email = self._email_var.get().strip()
        adresse = self._adresse_var.get().strip() or None
        if not nom or not prenom or not email:
            self._show_error("Nom, prénom et e-mail sont obligatoires.")
            return

        session_id = _get_session_id(self.session)
        formule_raw = self._formule_var.get().strip()
        id_formule = formule_raw.split(" - ", 1)[0].strip() if formule_raw else ""

        try:
            if self.action == "create":
                if self.formule_choices and not id_formule:
                    self._show_error("Veuillez sélectionner une formule d'abonnement.")
                    return
                fn = getattr(self.membre_service, "create_membre_with_abonnement", None)
                if not callable(fn):
                    self._show_error("Création membre indisponible.")
                    return
                created = fn(
                    session_id=session_id,
                    nom=nom,
                    prenom=prenom,
                    id_formule_abonnement=id_formule,
                    email=email,
                    telephone=telephone,
                    adresse=adresse,
                )
                membre_info = created.get("membre", {}) if isinstance(created, dict) else {}
                id_membre = membre_info.get("id_membre", "")
                self.result_message = (
                    f"Membre {prenom} {nom} créé ({id_membre})."
                    if id_membre
                    else f"Membre {prenom} {nom} créé."
                )
            else:
                id_membre = _read_field(self.target_membre, "id_membre", "id")
                if not id_membre:
                    self._show_error("Identifiant membre introuvable.")
                    return
                fn = getattr(self.membre_service, "update_membre", None) or getattr(
                    self.membre_service, "modifier_membre", None
                )
                if not callable(fn):
                    self._show_error("Modification membre indisponible.")
                    return
                try:
                    fn(
                        id_membre=id_membre,
                        nom=nom,
                        prenom=prenom,
                        telephone=telephone,
                        email=email,
                        adresse=adresse,
                        session_id=session_id,
                    )
                except TypeError:
                    fn(
                        id_membre,
                        nom=nom,
                        prenom=prenom,
                        tel=telephone,
                        email=email,
                        adresse=adresse,
                    )
                self.result_message = f"Membre {id_membre} mis à jour."
            self.grab_release()
            self.destroy()
        except ApplicationException as exc:
            self._show_error(str(exc))
        except Exception as exc:
            self._show_error(f"{type(exc).__name__}: {exc}")


class _AbonnementActionDialog(tk.Toplevel):
    """Modale de renouvellement d'abonnement."""

    def __init__(
        self,
        parent: tk.Misc,
        abonnement_service: Any,
        session: GuiSession,
        target_abonnement: dict[str, Any],
        membre_label: str,
        formule_choices: list[str] | None = None,
    ) -> None:
        toplevel = parent.winfo_toplevel()
        super().__init__(toplevel)
        self.abonnement_service = abonnement_service
        self.session = session
        self.target_abonnement = target_abonnement
        self.membre_label = membre_label
        self.formule_choices = formule_choices or []
        self.result_message: str | None = None

        self.title("Renouveler l'abonnement")
        self.configure(bg=COLORS["bg"])
        self.resizable(False, False)
        try:
            self.transient(toplevel)
        except tk.TclError:
            pass
        self.grab_set()

        current_formule = _read_field(
            target_abonnement, "id_type_abonnement", "id_formule_abonnement"
        )
        default_choice = current_formule
        for c in self.formule_choices:
            if c.startswith(current_formule + " ") or c == current_formule:
                default_choice = c
                break
        if not default_choice and self.formule_choices:
            default_choice = self.formule_choices[0]

        self._formule_var = tk.StringVar(value=default_choice)
        self._build_form()
        self.protocol("WM_DELETE_WINDOW", self._cancel)

    def _build_form(self) -> None:
        card = tk.Frame(
            self,
            bg=COLORS["surface"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=22,
            pady=18,
        )
        card.pack(fill="both", expand=True, padx=16, pady=16)

        id_abn = _read_field(self.target_abonnement, "id_abonnement")
        tk.Label(
            card,
            text=f"Renouveler {id_abn}",
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(anchor="w")
        tk.Label(
            card,
            text=f"Membre : {self.membre_label}",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9),
        ).pack(anchor="w", pady=(2, 10))

        if self.formule_choices:
            tk.Label(
                card,
                text="Formule",
                bg=COLORS["surface"],
                fg=COLORS["muted"],
                font=("TkDefaultFont", 9, "bold"),
            ).pack(anchor="w")
            ttk.Combobox(
                card,
                textvariable=self._formule_var,
                values=self.formule_choices,
                state="readonly",
                width=42,
            ).pack(fill="x", pady=(2, 12))

        self.err_lbl = tk.Label(
            card,
            text="",
            bg=COLORS["err_bg"],
            fg=COLORS["err_fg"],
            font=("TkDefaultFont", 9),
            anchor="w",
            padx=10,
            pady=6,
            wraplength=380,
        )

        btns = tk.Frame(card, bg=COLORS["surface"])
        btns.pack(fill="x")
        ttk.Button(btns, text="Annuler", command=self._cancel).pack(
            side="right", padx=(8, 0)
        )
        ttk.Button(
            btns, text="Renouveler (+1 an)", style="Accent.TButton", command=self._submit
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
        if self.abonnement_service is None:
            self._show_error("Service abonnement indisponible.")
            return

        id_abn = _read_field(self.target_abonnement, "id_abonnement")
        if not id_abn:
            self._show_error("Identifiant d'abonnement introuvable.")
            return

        session_id = _get_session_id(self.session)
        raw_formule = self._formule_var.get().strip()
        id_formule = raw_formule.split(" - ", 1)[0].strip() if raw_formule else None

        try:
            self.abonnement_service.renew_abonnement(
                session_id=session_id,
                id_abonnement=id_abn,
                id_type_abonnement=id_formule,
            )
            self.result_message = f"Abonnement {id_abn} renouvelé (+1 an)."
            self.grab_release()
            self.destroy()
        except ApplicationException as exc:
            self._show_error(str(exc))
        except Exception as exc:
            self._show_error(f"{type(exc).__name__}: {exc}")


class MembresScreen(ttk.Frame):
    """Écran Tkinter unifié de gestion des membres et de leurs abonnements (sans emoji ni icône)."""

    COLUMNS: tuple[tuple[str, str, int], ...] = (
        ("num", "N°", 50),
        ("id_membre", "ID", 92),
        ("nom", "Nom", 125),
        ("prenom", "Prénom", 120),
        ("tel", "Téléphone", 115),
        ("email", "E-mail", 185),
        ("adresse", "Adresse", 190),
        ("create_at", "Création membre", 114),
        ("formule", "Formule", 140),
        ("statut_abn", "Statut abn.", 104),
        ("date_debut", "Début abn.", 104),
        ("date_fin", "Expiration", 104),
        ("benevole", "Bénévole", 150),
    )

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

        self._membres: list[dict[str, Any]] = []
        self._filtered: list[dict[str, Any]] = []
        self._selected: dict[str, Any] | None = None
        self._iid_to_index: dict[str, int] = {}
        self._detail_vars: dict[str, tk.StringVar] = {}

        self._benevole_labels: dict[str, str] = {}
        self._formule_labels: dict[str, str] = {}
        self._formules: list[dict[str, Any]] = []
        self._latest_abn_by_membre: dict[str, dict[str, Any]] = {}
        self._benevole_filter_map: dict[str, str] = {"Tous les bénévoles": "ALL"}
        self._last_tree_width: int = 0

        self._configure_styles()
        self._build_ui()
        self._refresh_data()

    @property
    def _membre_service(self) -> Any:
        return getattr(self.services, "membre_service", None) or getattr(
            self.services, "membres_service", None
        )

    @property
    def _abonnement_service(self) -> Any:
        return getattr(self.services, "abonnement_service", None) or getattr(
            self.services, "abonnements_service", None
        )

    @property
    def _formule_service(self) -> Any:
        return (
            getattr(self.services, "formule_abonnement_service", None)
            or getattr(self.services, "formules_abonnement_service", None)
            or getattr(self.services, "formule_service", None)
        )

    @property
    def _user_service(self) -> Any:
        return getattr(self.services, "user_service", None) or getattr(
            self.services, "utilisateur_service", None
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
            text="Gestion des membres & abonnements",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 20, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_col,
            text="Consultez, recherchez, créez (avec abonnement), modifiez, renouvelez ou résiliez un abonnement.",
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 10),
        ).pack(anchor="w", pady=(2, 0))

        right_col = tk.Frame(top, bg=COLORS["bg"])
        right_col.pack(side="right")

        self._count_canvas = tk.Canvas(
            right_col,
            width=136,
            height=32,
            bg=COLORS["bg"],
            highlightthickness=0,
            bd=0,
        )
        self._count_canvas.pack(side="left", padx=(0, 10))
        self._count_canvas.create_rectangle(
            1, 1, 135, 31, fill=COLORS["surface"], outline=COLORS["border"], width=1
        )
        self._count_text = self._count_canvas.create_text(
            68,
            16,
            text="0 membre",
            fill=COLORS["text"],
            font=("TkDefaultFont", 9, "bold"),
        )
        ttk.Button(
            right_col,
            text="Rafraîchir",
            command=lambda: self._refresh_data("Liste actualisée."),
        ).pack(side="left")

        # Barre recherche + filtre bénévole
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

        self.filter_benevole_var = tk.StringVar(value="Tous les bénévoles")
        self._benevole_cb = ttk.Combobox(
            toolbar,
            textvariable=self.filter_benevole_var,
            values=("Tous les bénévoles",),
            state="readonly",
            width=30,
        )
        self._benevole_cb.pack(side="left", padx=(0, 10))
        self._benevole_cb.bind("<<ComboboxSelected>>", lambda _e: self._apply_filters())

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

        # Fiche détaillée fusionnée Membre + Abonnement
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

        self._detail_title_var = tk.StringVar(value="Aucun membre sélectionné")
        tk.Label(
            title_info,
            textvariable=self._detail_title_var,
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(anchor="w")

        self._detail_sub_var = tk.StringVar(
            value="Sélectionnez un membre pour afficher ses détails."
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

        tk.Frame(detail_card, bg=COLORS["border"], height=1).pack(
            fill="x", pady=(12, 12)
        )

        detail_grid = tk.Frame(detail_card, bg=COLORS["surface"])
        detail_grid.pack(fill="x")

        fields = (
            ("id_membre", "ID"),
            ("email", "E-mail"),
            ("tel", "Téléphone"),
            ("benevole", "Bénévole / Admin"),
            ("id_abonnement", "ID abn."),
            ("formule", "Formule"),
            ("periode", "Période abn."),
            ("adresse", "Adresse"),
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

        # Barre d'actions
        bottom_bar = tk.Frame(panel, bg=COLORS["bg"])
        bottom_bar.pack(fill="x", pady=(0, 10))

        ttk.Button(
            bottom_bar,
            text="Créer",
            style="Accent.TButton",
            command=lambda: self._open_membre_modal("create"),
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            bottom_bar,
            text="Modifier",
            command=self._on_edit_membre,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            bottom_bar,
            text="Renouveler (+1 an)",
            command=self._on_renew_abonnement,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            bottom_bar,
            text="Résilier abonnement",
            command=self._on_resilier_abonnement,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            bottom_bar,
            text="Imprimer",
            command=self._on_print_selected,
        ).pack(side="left")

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
                "email": 0.24,
                "adresse": 0.24,
                "formule": 0.16,
                "benevole": 0.16,
                "nom": 0.10,
                "prenom": 0.10,
            }
            for key, _title, base_w in self.COLUMNS:
                add = int(extra * weights.get(key, 0.0))
                self.tree.column(key, width=base_w + add)
        else:
            for key, _title, base_w in self.COLUMNS:
                self.tree.column(key, width=base_w)

    @staticmethod
    def _format_person_name(person: Any, fallback: str = "") -> str:
        prenom = _read_field(person, "prenom", "first_name")
        nom = _read_field(person, "nom", "last_name")
        full_name = f"{prenom} {nom}".strip()
        return full_name or fallback

    def _load_benevole_labels(self, membres: list[dict[str, Any]]) -> dict[str, str]:
        labels: dict[str, str] = {}
        matricules = {
            _read_field(m, "mat_benevole").upper()
            for m in membres
            if _read_field(m, "mat_benevole")
        }

        user_svc = self._user_service
        if user_svc is not None:
            raw_users: list[Any] = []
            for method_name in ("list_users_detailed", "list_users", "lister"):
                fn = getattr(user_svc, method_name, None)
                if callable(fn):
                    try:
                        raw_users = list(fn() or [])
                        break
                    except Exception:
                        raw_users = []
            for user in raw_users:
                mat = _read_field(user, "matricule", "mat_benevole").upper()
                if mat:
                    labels[mat] = self._format_person_name(user, fallback=mat)

        for mat in matricules:
            labels.setdefault(mat, mat)
        return labels

    def _load_formule_labels(self) -> tuple[dict[str, str], list[dict[str, Any]]]:
        labels: dict[str, str] = {}
        formules_list: list[dict[str, Any]] = []
        frm_svc = self._formule_service
        if frm_svc is not None and callable(getattr(frm_svc, "list_formules", None)):
            try:
                raw_formules = list(frm_svc.list_formules() or [])
            except Exception:
                raw_formules = []
            for f in raw_formules:
                f_dict = f if isinstance(f, dict) else {"_obj": f}
                formules_list.append(f_dict)
                fid = _read_field(f, "id_type_abonnement", "id_formule_abonnement")
                titre = _read_field(f, "titre", "nom", "libelle")
                if fid:
                    labels[fid.upper()] = titre or fid
        return labels, formules_list

    def _load_latest_abonnements(self) -> dict[str, dict[str, Any]]:
        abn_svc = self._abonnement_service
        if abn_svc is None or not callable(getattr(abn_svc, "list_abonnements", None)):
            return {}
        try:
            raw_abns = list(abn_svc.list_abonnements() or [])
        except Exception:
            return {}

        by_membre: dict[str, dict[str, Any]] = {}
        for abn in raw_abns:
            id_membre = _read_field(abn, "id_membre")
            if not id_membre:
                continue
            statut = _read_field(
                abn,
                "status_abonnement",
                "statut",
                "statut_abonnement",
                "etat",
                "status",
            ).lower()
            abn_dict = abn if isinstance(abn, dict) else {"_obj": abn}
            current = by_membre.get(id_membre)
            if current is None:
                by_membre[id_membre] = abn_dict
            else:
                current_statut = _read_field(
                    current,
                    "status_abonnement",
                    "statut",
                    "statut_abonnement",
                    "etat",
                    "status",
                ).lower()
                if statut == "actif" or current_statut != "actif":
                    by_membre[id_membre] = abn_dict
        return by_membre

    def _benevole_display(self, mat_benevole: str) -> str:
        clean_mat = mat_benevole.strip().upper()
        return self._benevole_labels.get(clean_mat, clean_mat) if clean_mat else "—"

    def _formule_display(self, id_formule: str) -> str:
        clean_id = id_formule.strip()
        return (
            self._formule_labels.get(clean_id.upper(), clean_id) if clean_id else "—"
        )

    def _abn_info_for_membre(self, id_membre: str) -> tuple[str, str, str, str, str, str]:
        abn = self._latest_abn_by_membre.get(id_membre)
        if not abn:
            return "—", "", "—", "Aucun", "—", "—"
        id_abn = _read_field(abn, "id_abonnement") or "—"
        id_formule = _read_field(abn, "id_type_abonnement", "id_formule_abonnement")
        formule_nom = self._formule_display(id_formule)
        statut = (
            _read_field(
                abn,
                "status_abonnement",
                "statut",
                "statut_abonnement",
                "etat",
                "status",
            )
            or "—"
        )
        date_debut = _format_date_only(_read_field(abn, "date_debut", "debut"))
        date_exp = _format_date_only(
            _read_field(abn, "date_fin", "date_expiration", "fin")
        )
        return id_abn, id_formule, formule_nom, statut, date_debut, date_exp

    def _rebuild_benevole_options(self) -> None:
        current_label = self.filter_benevole_var.get()
        benevoles = sorted(
            {
                _read_field(m, "mat_benevole").upper()
                for m in self._membres
                if _read_field(m, "mat_benevole")
            }
        )
        self._benevole_filter_map = {"Tous les bénévoles": "ALL"}
        labels = ["Tous les bénévoles"]
        for b in benevoles:
            lbl = f"Bénévole : {self._benevole_display(b)}"
            self._benevole_filter_map[lbl] = b
            labels.append(lbl)

        self._benevole_cb.configure(values=labels)
        if current_label not in self._benevole_filter_map:
            self.filter_benevole_var.set("Tous les bénévoles")

    def _set_count(self, total: int) -> None:
        label = f"{total} membre{'s' if total > 1 else ''}"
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
        self.filter_benevole_var.set("Tous les bénévoles")
        self._apply_filters("Filtres réinitialisés.")

    def _refresh_data(self, status_message: str | None = None) -> None:
        membre_svc = self._membre_service
        if membre_svc is None or not callable(getattr(membre_svc, "list_membres", None)):
            self._membres = []
            self._set_count(0)
            self._set_feedback("warn", "membre_service non configuré.")
            return

        try:
            raw = list(membre_svc.list_membres() or [])
            self._membres = [m if isinstance(m, dict) else {"_obj": m} for m in raw]
        except Exception as exc:
            self._membres = []
            status_message = f"Erreur chargement membres : {type(exc).__name__}: {exc}"

        self._benevole_labels = self._load_benevole_labels(self._membres)
        self._formule_labels, self._formules = self._load_formule_labels()
        self._latest_abn_by_membre = self._load_latest_abonnements()
        self._rebuild_benevole_options()
        self._apply_filters(status_message)

    def _apply_filters(self, status_message: str | None = None) -> None:
        query = self.search_var.get().strip().lower()
        benevole_filter = self._benevole_filter_map.get(
            self.filter_benevole_var.get(), "ALL"
        )

        result = list(self._membres)
        if benevole_filter != "ALL":
            result = [
                m
                for m in result
                if _read_field(m, "mat_benevole").upper() == benevole_filter
            ]

        if query:
            filtered_query: list[dict[str, Any]] = []
            for m in result:
                id_membre = _read_field(m, "id_membre")
                creation = _format_date_only(
                    _read_field(m, "create_at", "created_at", "date_creation")
                )
                id_abn, _fid, formule_nom, _statut, _d1, d_exp = (
                    self._abn_info_for_membre(id_membre)
                )
                benevole_nom = self._benevole_display(_read_field(m, "mat_benevole"))
                haystack = " ".join(
                    (
                        id_membre,
                        _read_field(m, "nom"),
                        _read_field(m, "prenom"),
                        _read_field(m, "email"),
                        _read_field(m, "tel", "telephone"),
                        _read_field(m, "adresse"),
                        creation,
                        id_abn,
                        formule_nom,
                        d_exp,
                        benevole_nom,
                    )
                ).lower()
                if query in haystack:
                    filtered_query.append(m)
            result = filtered_query

        self._filtered = result
        self._set_count(len(self._filtered))

        self.tree.delete(*self.tree.get_children())
        self._iid_to_index.clear()

        for index, m in enumerate(self._filtered):
            iid = f"row_{index}"
            self._iid_to_index[iid] = index
            tag = "even" if index % 2 else "odd"
            id_membre = _read_field(m, "id_membre")
            _id_abn, _fid, formule_nom, statut_abn, date_debut, date_exp = (
                self._abn_info_for_membre(id_membre)
            )
            benevole_nom = self._benevole_display(_read_field(m, "mat_benevole"))
            creation = _format_date_only(
                _read_field(m, "create_at", "created_at", "date_creation")
            )
            self.tree.insert(
                "",
                "end",
                iid=iid,
                tags=(tag,),
                values=(
                    str(index + 1),
                    id_membre or "—",
                    _read_field(m, "nom") or "—",
                    _read_field(m, "prenom") or "—",
                    _read_field(m, "tel", "telephone") or "—",
                    _read_field(m, "email") or "—",
                    _read_field(m, "adresse") or "—",
                    creation,
                    formule_nom,
                    statut_abn,
                    date_debut,
                    date_exp,
                    benevole_nom,
                ),
            )

        if self._filtered:
            self.tree.selection_set("row_0")
            self._set_selected(self._filtered[0])
        else:
            self._set_selected(None)

        summary = f"{len(self._filtered)} membre(s) affiché(s)."
        msg = f"{status_message} — {summary}" if status_message else summary
        self._set_feedback("info", msg)

    def _set_selected(self, membre: dict[str, Any] | None) -> None:
        self._selected = membre
        if not membre:
            self._detail_title_var.set("Aucun membre sélectionné")
            self._detail_sub_var.set(
                "Sélectionnez un membre pour afficher ses détails."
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

        id_membre = _read_field(membre, "id_membre")
        prenom = _read_field(membre, "prenom")
        nom = _read_field(membre, "nom")
        nom_complet = f"{prenom} {nom}".strip() or "—"
        creation = _format_date_only(
            _read_field(membre, "create_at", "created_at", "date_creation")
        )
        id_abn, _fid, formule_nom, statut_abn, date_debut, date_exp = (
            self._abn_info_for_membre(id_membre)
        )
        benevole_nom = self._benevole_display(_read_field(membre, "mat_benevole"))

        self._detail_title_var.set(nom_complet)
        self._detail_sub_var.set(
            f"{id_membre or '—'}  |  Création : {creation}  |  Bénévole : {benevole_nom}"
        )
        self._badge_canvas.itemconfigure(self._badge_text, text=_initials(prenom, nom))

        statut_upper = statut_abn.upper()
        if "ACTIF" in statut_upper:
            bg_pill, fg_pill = COLORS["ok_bg"], COLORS["ok_fg"]
        elif "SUSPEND" in statut_upper or "EXPIR" in statut_upper:
            bg_pill, fg_pill = COLORS["err_bg"], COLORS["err_fg"]
        else:
            bg_pill, fg_pill = COLORS["surface_alt"], COLORS["muted"]

        self._statut_canvas.itemconfigure(
            self._statut_rect, fill=bg_pill, outline=fg_pill
        )
        self._statut_canvas.itemconfigure(
            self._statut_text, text=statut_abn, fill=fg_pill
        )

        self._detail_vars["id_membre"].set(id_membre or "—")
        self._detail_vars["email"].set(_read_field(membre, "email") or "—")
        self._detail_vars["tel"].set(_read_field(membre, "tel", "telephone") or "—")
        self._detail_vars["benevole"].set(benevole_nom)
        self._detail_vars["id_abonnement"].set(id_abn)
        self._detail_vars["formule"].set(formule_nom)
        periode = f"{date_debut} -> {date_exp}" if id_abn != "—" else "—"
        self._detail_vars["periode"].set(periode)
        self._detail_vars["adresse"].set(_read_field(membre, "adresse") or "—")

    def _on_tree_select(self, _event: tk.Event[tk.Misc]) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        idx = self._iid_to_index.get(sel[0])
        if idx is not None and 0 <= idx < len(self._filtered):
            self._set_selected(self._filtered[idx])

    def _load_formule_choices(self) -> list[str]:
        choices: list[str] = []
        for f in self._formules:
            fid = _read_field(f, "id_type_abonnement", "id_formule_abonnement")
            titre = _read_field(f, "titre", "nom", "libelle")
            if fid:
                choices.append(f"{fid} - {titre}" if titre else fid)
        return choices

    def _get_selected_abonnement(self) -> tuple[str, dict[str, Any] | None]:
        if not self._selected:
            return "", None
        id_membre = _read_field(self._selected, "id_membre")
        return id_membre, self._latest_abn_by_membre.get(id_membre)

    def _open_membre_modal(
        self, action: str, target_membre: dict[str, Any] | None = None
    ) -> None:
        dlg = _MembreDialog(
            self,
            membre_service=self._membre_service,
            session=self.session,
            action=action,
            target_membre=target_membre,
            formule_choices=self._load_formule_choices(),
        )
        self.wait_window(dlg)
        if dlg.result_message:
            self._refresh_data(dlg.result_message)

    def _on_edit_membre(self) -> None:
        if not self._selected:
            self._set_feedback("err", "Veuillez sélectionner un membre.")
            return
        self._open_membre_modal("edit", target_membre=self._selected)

    def _on_renew_abonnement(self) -> None:
        if not self._selected:
            self._set_feedback("err", "Veuillez sélectionner un membre.")
            return
        id_membre, abn = self._get_selected_abonnement()
        if not abn:
            self._set_feedback(
                "warn", f"Aucun abonnement trouvé pour le membre {id_membre}."
            )
            return
        abn_svc = self._abonnement_service
        if abn_svc is None or not callable(getattr(abn_svc, "renew_abonnement", None)):
            self._set_feedback("err", "renew_abonnement indisponible.")
            return

        membre_label = (
            f"{_read_field(self._selected, 'prenom')} {_read_field(self._selected, 'nom')}".strip()
            or id_membre
        )
        dlg = _AbonnementActionDialog(
            self,
            abonnement_service=abn_svc,
            session=self.session,
            target_abonnement=abn,
            membre_label=membre_label,
            formule_choices=self._load_formule_choices(),
        )
        self.wait_window(dlg)
        if dlg.result_message:
            self._refresh_data(dlg.result_message)

    def _on_resilier_abonnement(self) -> None:
        if not self._selected:
            self._set_feedback("err", "Veuillez sélectionner un membre.")
            return
        id_membre, abn = self._get_selected_abonnement()
        if not abn:
            self._set_feedback(
                "warn", f"Aucun abonnement trouvé pour le membre {id_membre}."
            )
            return
        abn_svc = self._abonnement_service
        cancel_fn = getattr(abn_svc, "cancel_abonnement", None) or getattr(
            abn_svc, "resilier_abonnement", None
        )
        if not callable(cancel_fn):
            self._set_feedback("err", "Résiliation d'abonnement indisponible.")
            return
        id_abn = _read_field(abn, "id_abonnement")
        session_id = _get_session_id(self.session)
        try:
            try:
                cancel_fn(id_abn, id_session=session_id)
            except TypeError:
                cancel_fn(id_abn)
            self._refresh_data(f"Abonnement {id_abn} résilié.")
        except ApplicationException as exc:
            self._set_feedback("err", str(exc))
        except Exception as exc:
            self._set_feedback("err", f"{type(exc).__name__}: {exc}")

    def _collect_displayed_rows(self) -> tuple[list[str], list[list[str]]]:
        headers = [title for _key, title, _w in self.COLUMNS]
        rows: list[list[str]] = []
        for index, m in enumerate(self._filtered):
            id_membre = _read_field(m, "id_membre")
            _id_abn, _fid, formule_nom, statut_abn, date_debut, date_exp = (
                self._abn_info_for_membre(id_membre)
            )
            benevole_nom = self._benevole_display(_read_field(m, "mat_benevole"))
            creation = _format_date_only(
                _read_field(m, "create_at", "created_at", "date_creation")
            )
            rows.append(
                [
                    str(index + 1),
                    id_membre or "—",
                    _read_field(m, "nom") or "—",
                    _read_field(m, "prenom") or "—",
                    _read_field(m, "tel", "telephone") or "—",
                    _read_field(m, "email") or "—",
                    _read_field(m, "adresse") or "—",
                    creation,
                    formule_nom,
                    statut_abn,
                    date_debut,
                    date_exp,
                    benevole_nom,
                ]
            )
        return headers, rows

    def _active_filter_summary(self) -> str:
        parts: list[str] = []
        query = self.search_var.get().strip()
        if query:
            parts.append(f"Recherche : {query}")
        benevole_lbl = self.filter_benevole_var.get().strip()
        if benevole_lbl and benevole_lbl != "Tous les bénévoles":
            parts.append(benevole_lbl)
        return " | ".join(parts) if parts else "Aucun filtre actif"

    @staticmethod
    def _find_ttf_font() -> Path | None:
        candidates = (
            Path("C:/Windows/Fonts/arial.ttf"),
            Path("C:/Windows/Fonts/calibri.ttf"),
            Path("C:/Windows/Fonts/segoeui.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
            Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
        )
        for p in candidates:
            if p.is_file():
                return p
        return None

    @classmethod
    def _write_pdf_with_reportlab(
        cls,
        target_path: str,
        headers: list[str],
        rows: list[list[str]],
        filter_summary: str,
        generated_at: str,
    ) -> None:
        from reportlab.lib import colors  # type: ignore[import-not-found]
        from reportlab.lib.pagesizes import A4, landscape  # type: ignore[import-not-found]
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # type: ignore[import-not-found]
        from reportlab.lib.units import mm  # type: ignore[import-not-found]
        from reportlab.pdfbase import pdfmetrics  # type: ignore[import-not-found]
        from reportlab.pdfbase.ttfonts import TTFont  # type: ignore[import-not-found]
        from reportlab.platypus import (  # type: ignore[import-not-found]
            Paragraph,
            SimpleDocTemplate,
            Spacer,
            Table,
            TableStyle,
        )

        font_reg = "Helvetica"
        font_bold = "Helvetica-Bold"
        ttf_path = cls._find_ttf_font()
        if ttf_path is not None:
            try:
                pdfmetrics.registerFont(TTFont("AppSans", str(ttf_path)))
                font_reg = "AppSans"
                bold_candidates = (
                    ttf_path.with_name(ttf_path.name.replace("Regular", "Bold")),
                    ttf_path.with_name("arialbd.ttf"),
                    ttf_path.with_name("calibrib.ttf"),
                    ttf_path.with_name("segoeuib.ttf"),
                    ttf_path.with_name("DejaVuSans-Bold.ttf"),
                    ttf_path.with_name("LiberationSans-Bold.ttf"),
                )
                font_bold = "AppSans"
                for cand in bold_candidates:
                    if cand.is_file():
                        pdfmetrics.registerFont(TTFont("AppSansBold", str(cand)))
                        font_bold = "AppSansBold"
                        break
            except Exception:
                font_reg = "Helvetica"
                font_bold = "Helvetica-Bold"

        page_size = landscape(A4)
        margin_x = 12 * mm
        margin_y = 14 * mm
        usable_w = page_size[0] - 2 * margin_x

        doc = SimpleDocTemplate(
            target_path,
            pagesize=page_size,
            leftMargin=margin_x,
            rightMargin=margin_x,
            topMargin=margin_y,
            bottomMargin=margin_y,
            title="Liste des membres et abonnements",
        )

        accent_hex = COLORS.get("accent", "#1D4ED8")
        surface_alt_hex = COLORS.get("surface_alt", "#F1F5F9")
        border_hex = COLORS.get("border", "#CBD5E1")
        text_hex = COLORS.get("text", "#0F172A")
        muted_hex = COLORS.get("muted", "#475569")

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "MembresTitle",
            parent=styles["Heading1"],
            fontName=font_bold,
            fontSize=15,
            leading=19,
            textColor=colors.HexColor(accent_hex),
            spaceAfter=2,
        )
        meta_style = ParagraphStyle(
            "MembresMeta",
            parent=styles["Normal"],
            fontName=font_reg,
            fontSize=8.5,
            leading=11,
            textColor=colors.HexColor(muted_hex),
        )
        cell_style = ParagraphStyle(
            "MembresCell",
            parent=styles["Normal"],
            fontName=font_reg,
            fontSize=7.2,
            leading=9,
            textColor=colors.HexColor(text_hex),
        )
        cell_center = ParagraphStyle(
            "MembresCellCenter",
            parent=cell_style,
            alignment=1,
        )
        header_style = ParagraphStyle(
            "MembresHeader",
            parent=styles["Normal"],
            fontName=font_bold,
            fontSize=7.4,
            leading=9.2,
            textColor=colors.white,
        )
        header_center = ParagraphStyle(
            "MembresHeaderCenter",
            parent=header_style,
            alignment=1,
        )

        ratios = [
            0.035, 0.060, 0.080, 0.075, 0.075, 0.125, 0.130,
            0.065, 0.085, 0.065, 0.060, 0.060, 0.065,
        ]
        col_widths = [usable_w * r for r in ratios]

        header_cells = [
            Paragraph(html.escape(h), header_center if i == 0 else header_style)
            for i, h in enumerate(headers)
        ]
        table_data: list[list[Any]] = [header_cells]

        status_col_idx = headers.index("Statut abn.") if "Statut abn." in headers else -1
        row_styles: list[Any] = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(accent_hex)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor(border_hex)),
            ("LINEBELOW", (0, 0), (-1, 0), 1.0, colors.HexColor(accent_hex)),
        ]

        for row_idx, row in enumerate(rows, start=1):
            bg_color = (
                colors.white if row_idx % 2 == 1 else colors.HexColor(surface_alt_hex)
            )
            row_styles.append(("BACKGROUND", (0, row_idx), (-1, row_idx), bg_color))
            formatted_row = [
                Paragraph(html.escape(val), cell_center if col_i == 0 else cell_style)
                for col_i, val in enumerate(row)
            ]
            table_data.append(formatted_row)

            if status_col_idx >= 0:
                statut_val = row[status_col_idx].upper()
                if "ACTIF" in statut_val:
                    row_styles.append(
                        (
                            "TEXTCOLOR",
                            (status_col_idx, row_idx),
                            (status_col_idx, row_idx),
                            colors.HexColor("#15803D"),
                        )
                    )
                elif "SUSPEND" in statut_val or "EXPIR" in statut_val:
                    row_styles.append(
                        (
                            "TEXTCOLOR",
                            (status_col_idx, row_idx),
                            (status_col_idx, row_idx),
                            colors.HexColor("#B91C1C"),
                        )
                    )

        table = Table(table_data, colWidths=col_widths, repeatRows=1)
        table.setStyle(TableStyle(row_styles))

        banner = Table(
            [
                [
                    Paragraph("Liste des membres et abonnements", title_style),
                    Paragraph(
                        f"Généré le {html.escape(generated_at)}<br/>"
                        f"Total affiché : {len(rows)} membre(s)<br/>"
                        f"{html.escape(filter_summary)}",
                        meta_style,
                    ),
                ]
            ],
            colWidths=[usable_w * 0.52, usable_w * 0.48],
        )
        banner.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(surface_alt_hex)),
                    ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor(accent_hex)),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ]
            )
        )

        def _draw_footer(canvas_obj: Any, doc_obj: Any) -> None:
            canvas_obj.saveState()
            canvas_obj.setFont(font_reg, 8)
            canvas_obj.setFillColor(colors.HexColor(muted_hex))
            canvas_obj.drawString(
                margin_x,
                8 * mm,
                "Bibliothèque - Export membres & abonnements",
            )
            canvas_obj.drawRightString(
                page_size[0] - margin_x,
                8 * mm,
                f"Page {doc_obj.page}",
            )
            canvas_obj.restoreState()

        story = [banner, Spacer(1, 6 * mm), table]
        doc.build(story, onFirstPage=_draw_footer, onLaterPages=_draw_footer)

    @staticmethod
    def _escape_pdf_text(text: str) -> str:
        replacements = {
            "—": "-",
            "–": "-",
            "→": "->",
            "’": "'",
            "‘": "'",
            "“": '"',
            "”": '"',
            "\u00a0": " ",
        }
        cleaned = text
        for src, dst in replacements.items():
            cleaned = cleaned.replace(src, dst)
        encoded = cleaned.encode("latin-1", errors="replace").decode("latin-1")
        return (
            encoded.replace("\\", "\\\\")
            .replace("(", "\\(")
            .replace(")", "\\)")
        )

    @classmethod
    def _write_basic_pdf(
        cls,
        target_path: str,
        headers: list[str],
        rows: list[list[str]],
        filter_summary: str,
        generated_at: str,
    ) -> None:
        """Générateur PDF paysage minimal en repli (sans reportlab)."""
        page_w, page_h = 841.89, 595.28
        margin_x = 28.0
        usable_w = page_w - 2 * margin_x

        ratios = [
            0.035, 0.060, 0.080, 0.075, 0.075, 0.125, 0.130,
            0.065, 0.085, 0.065, 0.060, 0.060, 0.065,
        ]
        col_widths = [usable_w * r for r in ratios]

        def _truncate(val: str, width_pt: float) -> str:
            max_chars = max(3, int(width_pt / 4.2))
            clean = " ".join(val.split())
            return clean if len(clean) <= max_chars else clean[: max_chars - 1] + "."

        pages_streams: list[str] = []
        row_h = 16.0
        rows_per_page = 27
        chunks = [rows[i : i + rows_per_page] for i in range(0, len(rows), rows_per_page)] or [[]]

        total_pages = len(chunks)
        for p_idx, chunk in enumerate(chunks, start=1):
            cmds: list[str] = [
                f"0.94 0.96 0.99 rg {margin_x} {page_h - 68} {usable_w} 40 re f",
                f"0.11 0.31 0.85 RG 1 w {margin_x} {page_h - 68} {usable_w} 40 re S",
                f"BT /F2 13 Tf 0.11 0.31 0.85 rg {margin_x + 10} {page_h - 46} Td "
                f"({cls._escape_pdf_text('Liste des membres et abonnements')}) Tj ET",
                f"BT /F1 8 Tf 0.30 0.36 0.45 rg {margin_x + 10} {page_h - 60} Td "
                f"({cls._escape_pdf_text(f'{generated_at}  |  {len(rows)} membre(s)  |  {filter_summary}')}) Tj ET",
            ]

            y_top = page_h - 84
            cmds.append(f"0.11 0.31 0.85 rg {margin_x} {y_top - row_h} {usable_w} {row_h} re f")
            x_cur = margin_x
            for h_txt, cw in zip(headers, col_widths):
                cmds.append(
                    f"BT /F2 7 Tf 1 1 1 rg {x_cur + 3} {y_top - 11} Td "
                    f"({cls._escape_pdf_text(_truncate(h_txt, cw))}) Tj ET"
                )
                x_cur += cw

            for r_i, row in enumerate(chunk):
                y_row = y_top - (r_i + 2) * row_h
                if r_i % 2 == 1:
                    cmds.append(f"0.96 0.97 0.99 rg {margin_x} {y_row} {usable_w} {row_h} re f")
                cmds.append(f"0.80 0.84 0.90 RG 0.4 w {margin_x} {y_row} {usable_w} {row_h} re S")
                x_cur = margin_x
                for val, cw in zip(row, col_widths):
                    cmds.append(
                        f"BT /F1 7 Tf 0.06 0.09 0.16 rg {x_cur + 3} {y_row + 5} Td "
                        f"({cls._escape_pdf_text(_truncate(val, cw))}) Tj ET"
                    )
                    x_cur += cw

            cmds.append(
                f"BT /F1 8 Tf 0.35 0.40 0.48 rg {margin_x} 16 Td "
                f"({cls._escape_pdf_text(f'Page {p_idx} / {total_pages}')}) Tj ET"
            )
            pages_streams.append("\n".join(cmds))

        catalog_id = 1
        pages_id = 2
        font_reg_id = 3
        font_bold_id = 4
        next_id = 5

        page_ids: list[int] = []
        content_objs: list[tuple[int, bytes]] = []
        for stream_txt in pages_streams:
            content_id = next_id
            page_id = next_id + 1
            next_id += 2
            stream_bytes = stream_txt.encode("latin-1", errors="replace")
            content_objs.append(
                (
                    content_id,
                    f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
                    + stream_bytes
                    + b"\nendstream",
                )
            )
            page_ids.append(page_id)

        obj_map: dict[int, bytes] = {
            catalog_id: f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii"),
            pages_id: (
                f"<< /Type /Pages /Kids [{' '.join(f'{pid} 0 R' for pid in page_ids)}] "
                f"/Count {len(page_ids)} >>"
            ).encode("ascii"),
            font_reg_id: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            font_bold_id: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
        }
        for cid, cbytes in content_objs:
            obj_map[cid] = cbytes
        for pid, (cid, _cbytes) in zip(page_ids, content_objs):
            obj_map[pid] = (
                f"<< /Type /Page /Parent {pages_id} 0 R "
                f"/MediaBox [0 0 {page_w:.2f} {page_h:.2f}] "
                f"/Resources << /Font << /F1 {font_reg_id} 0 R /F2 {font_bold_id} 0 R >> >> "
                f"/Contents {cid} 0 R >>"
            ).encode("ascii")

        buf = io.BytesIO()
        buf.write(b"%PDF-1.4\n")
        offsets: dict[int, int] = {}
        for oid in range(1, next_id):
            offsets[oid] = buf.tell()
            buf.write(f"{oid} 0 obj\n".encode("ascii"))
            buf.write(obj_map[oid])
            buf.write(b"\nendobj\n")

        xref_pos = buf.tell()
        buf.write(f"xref\n0 {next_id}\n".encode("ascii"))
        buf.write(b"0000000000 65535 f \n")
        for oid in range(1, next_id):
            buf.write(f"{offsets[oid]:010d} 00000 n \n".encode("ascii"))
        buf.write(
            f"trailer\n<< /Size {next_id} /Root {catalog_id} 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n".encode("ascii")
        )
        Path(target_path).write_bytes(buf.getvalue())

    def _on_print_selected(self) -> None:
        if not self._filtered:
            self._set_feedback("warn", "Aucune ligne affichée à exporter en PDF.")
            return

        default_name = (
            f"membres_abonnements_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        )
        target_path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="Enregistrer la liste des membres en PDF",
            defaultextension=".pdf",
            initialfile=default_name,
            filetypes=[("Fichiers PDF", "*.pdf"), ("Tous les fichiers", "*.*")],
        )
        if not target_path:
            return

        headers, rows = self._collect_displayed_rows()
        generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
        filter_summary = self._active_filter_summary()

        try:
            try:
                self._write_pdf_with_reportlab(
                    target_path, headers, rows, filter_summary, generated_at
                )
            except ImportError:
                self._write_basic_pdf(
                    target_path, headers, rows, filter_summary, generated_at
                )
            self._set_feedback(
                "ok", f"PDF exporté ({len(rows)} membre(s)) : {target_path}"
            )
        except Exception as exc:
            self._set_feedback(
                "err", f"Erreur export PDF : {type(exc).__name__}: {exc}"
            )