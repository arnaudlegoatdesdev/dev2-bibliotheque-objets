from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
import tkinter as tk
from tkinter import ttk
from typing import Any

from UI.GUI.state import GuiServices, GuiSession
from UI.GUI.theme import COLORS
from datetime import datetime
from tkinter import filedialog
from UI.GUI.components.pdf_export import export_table_pdf
from UI.TUI.textual_app.screens.manage_membres_screen import _read_field

OnNavigate = Callable[[str], None]

try:
    from Enums.EtatObjet import EtatObjet  # type: ignore[import-not-found]
except Exception:  # pragma: no cover
    EtatObjet = None  # type: ignore[assignment]

try:
    from Enums.StatutObjet import StatutObjet  # type: ignore[import-not-found]
except Exception:  # pragma: no cover
    StatutObjet = None  # type: ignore[assignment]

try:
    from Exceptions.application_exceptions import ApplicationException  # type: ignore[import-not-found]
except Exception:  # pragma: no cover
    ApplicationException = Exception  # type: ignore[assignment]


def _enum_values(enum_cls: Any, fallbacks: tuple[str, ...]) -> list[str]:
    if enum_cls is not None:
        try:
            vals = [str(getattr(m, "value", m.name)) for m in enum_cls]
            if vals:
                return vals
        except Exception:
            pass
    return list(fallbacks)


def _resolve_enum_member(enum_cls: Any, raw: str) -> Any:
    cleaned = str(raw or "").strip()
    if not cleaned or enum_cls is None:
        return cleaned
    upper = cleaned.upper()
    try:
        for member in enum_cls:
            val = str(getattr(member, "value", member.name))
            if val.upper() == upper or str(member.name).upper() == upper:
                return member
    except Exception:
        pass
    return cleaned


def _format_date_only(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    if not text or text == "—":
        return "—"
    if "T" in text:
        text = text.split("T", 1)[0]
    elif " " in text:
        text = text.split(" ", 1)[0]
    return text[:10] if len(text) >= 10 and text[4:5] == "-" else text


def _initials(nom: str) -> str:
    parts = [p.strip()[:1].upper() for p in str(nom or "").split() if p.strip()]
    return "".join(parts[:2]) or "OB"


def _extract_objet_id(item: dict[str, Any] | None) -> str:
    if not isinstance(item, dict):
        return ""
    for key in ("id_objet", "id", "objet_id"):
        val = item.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    return ""


def _format_caution(raw: Any) -> str:
    if raw is None or isinstance(raw, bool):
        return "—"
    try:
        if isinstance(raw, float) and raw.is_integer():
            amount = int(raw)
        elif isinstance(raw, int):
            amount = raw
        else:
            text = str(raw).strip().replace("EUR", "").replace("€", "").strip()
            if not text:
                return "—"
            amount = int(float(text))
        return f"{amount} EUR"
    except (ValueError, TypeError):
        text = str(raw).strip()
        return text if text else "—"


class _ObjetDialog(tk.Toplevel):
    """Fenêtre modale Tkinter (sans emoji ni icône) pour créer ou modifier un objet."""

    def __init__(
        self,
        parent: tk.Misc,
        service: Any,
        session: GuiSession,
        action: str,
        target_item: dict[str, Any] | None = None,
        type_choices: list[str] | None = None,
        categorie_choices: list[str] | None = None,
    ) -> None:
        toplevel = parent.winfo_toplevel()
        super().__init__(toplevel)
        self.service = service
        self.session = session
        self.action = action
        self.target_item = target_item or {}
        self.type_choices = type_choices or []
        self.categorie_choices = categorie_choices or []
        self.result_message: str | None = None

        self.title("Créer un objet" if action == "create" else "Modifier un objet")
        self.configure(bg=COLORS["bg"])
        self.resizable(False, False)
        try:
            self.transient(toplevel)
        except tk.TclError:
            pass
        self.grab_set()

        self._nom_var = tk.StringVar()
        self._type_var = tk.StringVar()
        self._cat_var = tk.StringVar()
        self._etat_var = tk.StringVar()
        self._statut_var = tk.StringVar()
        self._desc_text: tk.Text | None = None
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
            text=(
                "Nouvel objet du catalogue"
                if self.action == "create"
                else "Mise à jour de l'objet"
            ),
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(anchor="w", pady=(0, 12))

        item = self.target_item
        self._nom_var.set(str(item.get("nom") or ""))

        tk.Label(
            card,
            text="Nom",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        ttk.Entry(card, textvariable=self._nom_var, width=46).pack(
            fill="x", pady=(3, 10)
        )

        if self.action == "create":
            self._type_var.set(
                str(
                    item.get("id_type_objet")
                    or (self.type_choices[0] if self.type_choices else "")
                )
            )
            tk.Label(
                card,
                text="Type d'objet (référence)",
                bg=COLORS["surface"],
                fg=COLORS["muted"],
                font=("TkDefaultFont", 9, "bold"),
            ).pack(anchor="w")
            if self.type_choices:
                ttk.Combobox(
                    card,
                    textvariable=self._type_var,
                    values=self.type_choices,
                    width=43,
                ).pack(fill="x", pady=(3, 10))
            else:
                ttk.Entry(card, textvariable=self._type_var, width=46).pack(
                    fill="x", pady=(3, 10)
                )

            self._cat_var.set(
                str(
                    item.get("id_categorie_valeur")
                    or (self.categorie_choices[0] if self.categorie_choices else "")
                )
            )
            tk.Label(
                card,
                text="Catégorie de valeur (référence)",
                bg=COLORS["surface"],
                fg=COLORS["muted"],
                font=("TkDefaultFont", 9, "bold"),
            ).pack(anchor="w")
            if self.categorie_choices:
                ttk.Combobox(
                    card,
                    textvariable=self._cat_var,
                    values=self.categorie_choices,
                    width=43,
                ).pack(fill="x", pady=(3, 10))
            else:
                ttk.Entry(card, textvariable=self._cat_var, width=46).pack(
                    fill="x", pady=(3, 10)
                )
        else:
            etats = _enum_values(
                EtatObjet, ("Bon état", "Usure normale", "Défectueux", "Hors service")
            )
            statuts = _enum_values(
                StatutObjet,
                ("Disponible", "Indisponible", "Emprunté", "Réservé", "Retiré"),
            )
            self._etat_var.set(str(item.get("etat") or (etats[0] if etats else "")))
            self._statut_var.set(
                str(item.get("statut") or (statuts[0] if statuts else ""))
            )

            tk.Label(
                card,
                text="État",
                bg=COLORS["surface"],
                fg=COLORS["muted"],
                font=("TkDefaultFont", 9, "bold"),
            ).pack(anchor="w")
            ttk.Combobox(
                card,
                textvariable=self._etat_var,
                values=etats,
                state="readonly",
                width=43,
            ).pack(fill="x", pady=(3, 10))

            tk.Label(
                card,
                text="Statut",
                bg=COLORS["surface"],
                fg=COLORS["muted"],
                font=("TkDefaultFont", 9, "bold"),
            ).pack(anchor="w")
            ttk.Combobox(
                card,
                textvariable=self._statut_var,
                values=statuts,
                state="readonly",
                width=43,
            ).pack(fill="x", pady=(3, 10))

        tk.Label(
            card,
            text="Description",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        self._desc_text = tk.Text(
            card,
            width=46,
            height=4,
            bg=COLORS["surface"],
            fg=COLORS["text"],
            relief="solid",
            bd=1,
            highlightthickness=0,
            font=("TkDefaultFont", 10),
            padx=8,
            pady=6,
        )
        self._desc_text.pack(fill="x", pady=(3, 10))
        initial_desc = str(item.get("description") or "")
        if initial_desc:
            self._desc_text.insert("1.0", initial_desc)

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
        btns.pack(fill="x", pady=(8, 0))
        ttk.Button(btns, text="Annuler", command=self._cancel).pack(
            side="right", padx=(8, 0)
        )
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

    @staticmethod
    def _extract_ref_id(raw_choice: str) -> str:
        text = str(raw_choice or "").strip()
        if " - " in text:
            return text.split(" - ", 1)[0].strip()
        return text

    def _submit(self) -> None:
        if self.service is None:
            self._show_error("Service objets indisponible.")
            return

        nom = self._nom_var.get().strip()
        description = (
            self._desc_text.get("1.0", "end").strip()
            if self._desc_text is not None
            else ""
        )

        try:
            if self.action == "create":
                session_id = str(getattr(self.session, "id_session", "") or "").strip()
                type_id = self._extract_ref_id(self._type_var.get())
                cat_id = self._extract_ref_id(self._cat_var.get())
                created = self.service.create_objet(
                    nom=nom,
                    description=description,
                    id_type_objet=type_id,
                    id_categorie_valeur=cat_id,
                    session_id=session_id,
                )
                created_nom = created.get("nom") if isinstance(created, dict) else nom
                self.result_message = f"Objet '{created_nom}' créé."
            else:
                objet_id = _extract_objet_id(self.target_item)
                if not objet_id:
                    self._show_error("Identifiant de l'objet introuvable.")
                    return
                etat_member = _resolve_enum_member(EtatObjet, self._etat_var.get())
                statut_member = _resolve_enum_member(StatutObjet, self._statut_var.get())
                updated = self.service.update_objet(
                    id_objet=objet_id,
                    nom=nom,
                    description=description,
                    etat=etat_member,
                    statut=statut_member,
                )
                updated_nom = updated.get("nom") if isinstance(updated, dict) else nom
                self.result_message = f"Objet '{updated_nom}' mis à jour."

            self.grab_release()
            self.destroy()
        except ApplicationException as exc:
            self._show_error(str(exc))
        except Exception as exc:
            self._show_error(f"{type(exc).__name__}: {exc}")


class ObjetsScreen(ttk.Frame):
    """Écran Tkinter de gestion du catalogue d'objets (sans emoji ni icône)."""

    COLUMNS: tuple[tuple[str, str, int], ...] = (
        ("num", "N°", 46),
        ("id_objet", "Référence", 96),
        ("nom", "Nom", 155),
        ("description", "Description", 195),
        ("id_type_objet", "Type", 130),
        ("id_categorie_valeur", "Catégorie", 130),
        ("caution", "Caution", 95),
        ("etat", "État", 112),
        ("statut", "Statut", 104),
        ("mat_benevole", "Bénévole", 135),
        ("create_at", "Créé le", 98),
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

        self._visible_items: list[dict[str, Any]] = []
        self._selected_item: dict[str, Any] | None = None
        self._iid_to_index: dict[str, int] = {}
        self._detail_vars: dict[str, tk.StringVar] = {}

        self._type_names: dict[str, str] = {}
        self._categorie_names: dict[str, str] = {}
        self._categorie_cautions: dict[str, str] = {}
        self._benevole_names: dict[str, str] = {}

        self._configure_styles()
        self._build_ui()
        self._apply_filters_and_refresh()

    @property
    def _objet_service(self) -> Any:
        return getattr(self.services, "objet_service", None) or getattr(
            self.services, "objets_service", None
        )

    @property
    def _type_objet_service(self) -> Any:
        return getattr(self.services, "type_objet_service", None) or getattr(
            self.services, "types_objets_service", None
        )

    @property
    def _categorie_service(self) -> Any:
        return getattr(self.services, "categorie_valeur_service", None) or getattr(
            self.services, "categories_valeur_service", None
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
            padding=(2, 6),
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
            text="Objets",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 20, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_col,
            text="Catalogue, états physiques, cautions et archives",
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 10),
        ).pack(anchor="w", pady=(2, 0))

        right_col = tk.Frame(top, bg=COLORS["bg"])
        right_col.pack(side="right")

        self._count_canvas = tk.Canvas(
            right_col,
            width=128,
            height=32,
            bg=COLORS["bg"],
            highlightthickness=0,
            bd=0,
        )
        self._count_canvas.pack(side="left", padx=(0, 10))
        self._count_canvas.create_rectangle(
            1, 1, 127, 31, fill=COLORS["surface"], outline=COLORS["border"], width=1
        )
        self._count_text = self._count_canvas.create_text(
            64,
            16,
            text="0 objet",
            fill=COLORS["text"],
            font=("TkDefaultFont", 9, "bold"),
        )
        ttk.Button(
            right_col, text="Actualiser", command=self._apply_filters_and_refresh
        ).pack(side="left")

        # Barre recherche + filtres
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
        search_entry = ttk.Entry(toolbar, textvariable=self.search_var, width=28)
        search_entry.pack(side="left", padx=(0, 10))
        search_entry.bind("<Return>", lambda _e: self._apply_filters_and_refresh())

        self.scope_var = tk.StringVar(value="Catalogue actif")
        scope_cb = ttk.Combobox(
            toolbar,
            textvariable=self.scope_var,
            values=("Catalogue actif", "Objets retirés"),
            state="readonly",
            width=18,
        )
        scope_cb.pack(side="left", padx=(0, 10))
        scope_cb.bind("<<ComboboxSelected>>", lambda _e: self._apply_filters_and_refresh())

        etats = ["Tous les états"] + _enum_values(
            EtatObjet, ("Bon état", "Usure normale", "Défectueux", "Hors service")
        )
        self.filter_etat_var = tk.StringVar(value="Tous les états")
        etat_cb = ttk.Combobox(
            toolbar,
            textvariable=self.filter_etat_var,
            values=etats,
            state="readonly",
            width=18,
        )
        etat_cb.pack(side="left", padx=(0, 10))
        etat_cb.bind("<<ComboboxSelected>>", lambda _e: self._apply_filters_and_refresh())

        statuts = ["Tous les statuts"] + _enum_values(
            StatutObjet, ("Disponible", "Indisponible", "Emprunté", "Réservé", "Retiré")
        )
        self.filter_statut_var = tk.StringVar(value="Tous les statuts")
        statut_cb = ttk.Combobox(
            toolbar,
            textvariable=self.filter_statut_var,
            values=statuts,
            state="readonly",
            width=18,
        )
        statut_cb.pack(side="left", padx=(0, 10))
        statut_cb.bind(
            "<<ComboboxSelected>>", lambda _e: self._apply_filters_and_refresh()
        )

        ttk.Button(
            toolbar,
            text="Filtrer",
            style="Accent.TButton",
            command=self._apply_filters_and_refresh,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(toolbar, text="Réinitialiser", command=self._reset_filters).pack(
            side="left"
        )

        # Tableau principal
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

        # Fiche détaillée soignée de l'objet sélectionné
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

        self._detail_title_var = tk.StringVar(value="Aucun objet sélectionné")
        tk.Label(
            title_info,
            textvariable=self._detail_title_var,
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(anchor="w")

        self._detail_sub_var = tk.StringVar(
            value="Sélectionnez une ligne dans le tableau pour consulter sa fiche."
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
            ("id_objet", "Référence"),
            ("etat", "État"),
            ("id_type_objet", "Type"),
            ("id_categorie_valeur", "Catégorie"),
            ("caution", "Caution"),
            ("mat_benevole", "Bénévole"),
            ("create_at", "Créé le"),
            ("update_at", "Mis à jour le"),
            ("description", "Description"),
        )
        for idx, (key, label) in enumerate(fields):
            row = idx // 4
            col = idx % 4
            span = 4 if key == "description" else 1
            detail_grid.columnconfigure(col, weight=1)
            cell = tk.Frame(detail_grid, bg=COLORS["surface"])
            cell.grid(
                row=row,
                column=col,
                columnspan=span,
                sticky="w",
                padx=(0, 20 if col < 3 and span == 1 else 0),
                pady=(0, 8 if row < 2 else 0),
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
                wraplength=920 if key == "description" else 220,
                justify="left",
            ).pack(anchor="w", pady=(1, 0))

        # Barre d'actions
        bottom_bar = tk.Frame(panel, bg=COLORS["bg"])
        bottom_bar.pack(fill="x", pady=(0, 10))

        actions_left = tk.Frame(bottom_bar, bg=COLORS["bg"])
        actions_left.pack(side="left")

        ttk.Button(
            actions_left,
            text="Créer un objet",
            style="Accent.TButton",
            command=lambda: self._open_modal("create"),
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            actions_left,
            text="Modifier l'objet",
            command=self._on_edit,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            actions_left,
            text="Exporter PDF",
            command=self._on_export_pdf,
        ).pack(side="left")

        etat_right = tk.Frame(bottom_bar, bg=COLORS["bg"])
        etat_right.pack(side="right")

        etats_quick = _enum_values(
            EtatObjet, ("Bon état", "Usure normale", "Défectueux", "Hors service")
        )
        self.quick_etat_var = tk.StringVar(value=etats_quick[0] if etats_quick else "")
        ttk.Combobox(
            etat_right,
            textvariable=self.quick_etat_var,
            values=etats_quick,
            state="readonly",
            width=18,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            etat_right,
            text="Changer l'état",
            command=self._on_change_etat,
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

    def _set_count(self, total: int) -> None:
        label = f"{total} objet{'s' if total > 1 else ''}"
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
        self.scope_var.set("Catalogue actif")
        self.filter_etat_var.set("Tous les états")
        self.filter_statut_var.set("Tous les statuts")
        self._apply_filters_and_refresh()

    def _build_lookup_maps(
        self,
    ) -> tuple[dict[str, str], dict[str, str], dict[str, str], dict[str, str]]:
        type_names: dict[str, str] = {}
        categorie_names: dict[str, str] = {}
        categorie_cautions: dict[str, str] = {}
        benevole_names: dict[str, str] = {}

        type_svc = self._type_objet_service
        if type_svc is not None and callable(
            getattr(type_svc, "list_types_objets", None)
        ):
            try:
                for row in type_svc.list_types_objets() or []:
                    if not isinstance(row, dict):
                        continue
                    ref = str(row.get("id_type_objet") or "").strip()
                    titre = str(row.get("titre") or "").strip()
                    if ref and titre:
                        type_names[ref.upper()] = titre
            except Exception:
                pass

        cat_svc = self._categorie_service
        if cat_svc is not None and callable(getattr(cat_svc, "list_categories", None)):
            try:
                for row in cat_svc.list_categories() or []:
                    if not isinstance(row, dict):
                        continue
                    ref = str(row.get("id_categorie") or "").strip()
                    titre = str(row.get("titre") or "").strip()
                    if ref:
                        key = ref.upper()
                        if titre:
                            categorie_names[key] = titre
                        if "montant_caution" in row:
                            categorie_cautions[key] = _format_caution(
                                row.get("montant_caution")
                            )
            except Exception:
                pass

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
            for row in raw_users:
                if not isinstance(row, dict):
                    continue
                matricule = str(row.get("matricule") or "").strip().upper()
                if not matricule:
                    continue
                prenom = str(row.get("prenom") or "").strip()
                nom = str(row.get("nom") or "").strip()
                full_name = f"{prenom} {nom}".strip()
                if full_name:
                    benevole_names[matricule] = full_name

        return type_names, categorie_names, categorie_cautions, benevole_names

    def _resolve_display_labels(
        self, item: dict[str, Any]
    ) -> tuple[str, str, str, str]:
        type_ref = str(item.get("id_type_objet") or "").strip()
        cat_ref = str(item.get("id_categorie_valeur") or "").strip()
        mat_ref = str(item.get("mat_benevole") or "").strip()

        type_key = type_ref.upper()
        cat_key = cat_ref.upper()
        mat_key = mat_ref.upper()

        type_label = self._type_names.get(type_key) or (type_ref or "—")
        cat_label = self._categorie_names.get(cat_key) or (cat_ref or "—")
        if item.get("montant_caution") is not None:
            caution_label = _format_caution(item.get("montant_caution"))
        else:
            caution_label = self._categorie_cautions.get(cat_key, "—")
        benevole_label = self._benevole_names.get(mat_key) or (mat_ref or "—")
        return type_label, cat_label, caution_label, benevole_label

    def _load_reference_choices(self) -> tuple[list[str], list[str]]:
        type_choices: list[str] = []
        cat_choices: list[str] = []

        type_svc = self._type_objet_service
        if type_svc is not None and callable(
            getattr(type_svc, "list_types_objets", None)
        ):
            try:
                for row in type_svc.list_types_objets() or []:
                    if isinstance(row, dict):
                        ref = str(row.get("id_type_objet") or "").strip()
                        titre = str(row.get("titre") or "").strip()
                        if ref:
                            type_choices.append(f"{ref} - {titre}" if titre else ref)
            except Exception:
                pass

        cat_svc = self._categorie_service
        if cat_svc is not None and callable(getattr(cat_svc, "list_categories", None)):
            try:
                for row in cat_svc.list_categories() or []:
                    if isinstance(row, dict):
                        ref = str(row.get("id_categorie") or "").strip()
                        titre = str(row.get("titre") or "").strip()
                        if ref:
                            cat_choices.append(f"{ref} - {titre}" if titre else ref)
            except Exception:
                pass

        return type_choices, cat_choices

    def _apply_filters_and_refresh(self) -> None:
        query = self.search_var.get().strip().lower()
        scope = self.scope_var.get()
        etat_filter = self.filter_etat_var.get()
        statut_filter = self.filter_statut_var.get()

        self.tree.delete(*self.tree.get_children())
        self._iid_to_index.clear()
        self._visible_items = []
        self._selected_item = None

        svc = self._objet_service
        if svc is None:
            self._set_count(0)
            self._set_feedback("warn", "objet_service non configuré.")
            return

        try:
            (
                self._type_names,
                self._categorie_names,
                self._categorie_cautions,
                self._benevole_names,
            ) = self._build_lookup_maps()

            if scope == "Objets retirés" and callable(
                getattr(svc, "list_objets_retires", None)
            ):
                raw_items = list(svc.list_objets_retires() or [])
            elif callable(getattr(svc, "list_objets", None)):
                raw_items = list(svc.list_objets() or [])
            else:
                self._set_count(0)
                self._set_feedback("err", "list_objets indisponible.")
                return

            filtered: list[dict[str, Any]] = []
            for item in raw_items:
                if not isinstance(item, dict):
                    continue
                etat_val = str(item.get("etat") or "")
                statut_val = str(item.get("statut") or "")

                if (
                    etat_filter != "Tous les états"
                    and etat_val.lower() != etat_filter.lower()
                ):
                    continue
                if (
                    statut_filter != "Tous les statuts"
                    and statut_val.lower() != statut_filter.lower()
                ):
                    continue

                if query:
                    type_label, cat_label, caution_label, benevole_label = (
                        self._resolve_display_labels(item)
                    )
                    haystack = " ".join(
                        (
                            str(item.get("id_objet") or ""),
                            str(item.get("nom") or ""),
                            str(item.get("description") or ""),
                            str(item.get("id_type_objet") or ""),
                            str(item.get("id_categorie_valeur") or ""),
                            str(item.get("mat_benevole") or ""),
                            type_label,
                            cat_label,
                            caution_label,
                            benevole_label,
                            etat_val,
                            statut_val,
                        )
                    ).lower()
                    if query not in haystack:
                        continue

                filtered.append(item)

            self._visible_items = filtered
            self._set_count(len(filtered))

            for index, item in enumerate(filtered):
                iid = f"row_{index}"
                self._iid_to_index[iid] = index
                tag = "even" if index % 2 else "odd"
                type_label, cat_label, caution_label, benevole_label = (
                    self._resolve_display_labels(item)
                )
                self.tree.insert(
                    "",
                    "end",
                    iid=iid,
                    tags=(tag,),
                    values=(
                        str(index + 1),
                        str(item.get("id_objet") or "—"),
                        str(item.get("nom") or "—"),
                        str(item.get("description") or "—"),
                        type_label,
                        cat_label,
                        caution_label,
                        str(item.get("etat") or "—"),
                        str(item.get("statut") or "—"),
                        benevole_label,
                        _format_date_only(item.get("create_at")),
                    ),
                )

            if filtered:
                self.tree.selection_set("row_0")
                self._update_detail_box(filtered[0])
            else:
                self._clear_detail_box()

            self._set_feedback("info", f"{len(filtered)} objet(s) affiché(s).")
        except ApplicationException as exc:
            self._set_feedback("err", str(exc))
        except Exception as exc:
            self._set_feedback("err", f"{type(exc).__name__}: {exc}")

    def _clear_detail_box(self) -> None:
        self._detail_title_var.set("Aucun objet sélectionné")
        self._detail_sub_var.set(
            "Sélectionnez une ligne dans le tableau pour consulter sa fiche."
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

    def _update_detail_box(self, item: dict[str, Any]) -> None:
        self._selected_item = item
        objet_id = _extract_objet_id(item) or "—"
        nom = str(item.get("nom") or "—")
        etat = str(item.get("etat") or "—")
        statut = str(item.get("statut") or "—")
        desc = str(item.get("description") or "").strip() or "—"
        type_label, cat_label, caution_label, benevole_label = (
            self._resolve_display_labels(item)
        )

        self._detail_title_var.set(nom)
        self._detail_sub_var.set(f"{objet_id}  |  Bénévole : {benevole_label}")
        self._badge_canvas.itemconfigure(self._badge_text, text=_initials(nom))

        statut_upper = statut.upper()
        if "DISPON" in statut_upper:
            bg_pill, fg_pill = COLORS["ok_bg"], COLORS["ok_fg"]
        elif "INDISPON" in statut_upper or "RETIR" in statut_upper:
            bg_pill, fg_pill = COLORS["err_bg"], COLORS["err_fg"]
        else:
            bg_pill, fg_pill = COLORS["warn_bg"], COLORS["warn_fg"]

        self._statut_canvas.itemconfigure(
            self._statut_rect, fill=bg_pill, outline=fg_pill
        )
        self._statut_canvas.itemconfigure(self._statut_text, text=statut, fill=fg_pill)

        self._detail_vars["id_objet"].set(objet_id)
        self._detail_vars["etat"].set(etat)
        self._detail_vars["id_type_objet"].set(type_label)
        self._detail_vars["id_categorie_valeur"].set(cat_label)
        self._detail_vars["caution"].set(caution_label)
        self._detail_vars["mat_benevole"].set(benevole_label)
        self._detail_vars["create_at"].set(_format_date_only(item.get("create_at")))
        self._detail_vars["update_at"].set(_format_date_only(item.get("update_at")))
        self._detail_vars["description"].set(desc)

        if etat != "—":
            self.quick_etat_var.set(etat)

    def _on_tree_select(self, _event: tk.Event[tk.Misc]) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        idx = self._iid_to_index.get(sel[0])
        if idx is not None and 0 <= idx < len(self._visible_items):
            self._update_detail_box(self._visible_items[idx])

    def _open_modal(
        self, action: str, target_item: dict[str, Any] | None = None
    ) -> None:
        type_choices, cat_choices = self._load_reference_choices()
        dlg = _ObjetDialog(
            self,
            service=self._objet_service,
            session=self.session,
            action=action,
            target_item=target_item,
            type_choices=type_choices,
            categorie_choices=cat_choices,
        )
        self.wait_window(dlg)
        if dlg.result_message:
            self._apply_filters_and_refresh()
            self._set_feedback("ok", dlg.result_message)

    def _on_edit(self) -> None:
        if self._selected_item is None:
            self._set_feedback("err", "Sélectionnez d'abord un objet dans la liste.")
            return
        self._open_modal("edit", target_item=self._selected_item)

    def _on_inspect_selected(self) -> None:
        objet_id = _extract_objet_id(self._selected_item)
        if not objet_id:
            self._set_feedback("warn", "Sélectionnez d'abord un objet dans la liste.")
            return
        svc = self._objet_service
        if svc is None or not callable(getattr(svc, "get_objet", None)):
            self._set_feedback("err", "get_objet indisponible.")
            return
        try:
            fresh = svc.get_objet(objet_id)
            if isinstance(fresh, dict):
                self._update_detail_box(fresh)
                self._set_feedback("ok", f"Fiche {objet_id} rechargée.")
        except ApplicationException as exc:
            self._set_feedback("err", str(exc))
        except Exception as exc:
            self._set_feedback("err", f"{type(exc).__name__}: {exc}")

    def _on_change_etat(self) -> None:
        objet_id = _extract_objet_id(self._selected_item)
        if not objet_id:
            self._set_feedback("warn", "Sélectionnez d'abord un objet dans la liste.")
            return
        svc = self._objet_service
        if svc is None or not callable(getattr(svc, "changer_etat_objet", None)):
            self._set_feedback("err", "changer_etat_objet indisponible.")
            return
        etat_member = _resolve_enum_member(EtatObjet, self.quick_etat_var.get())
        try:
            updated = svc.changer_etat_objet(id_objet=objet_id, etat=etat_member)
            new_statut = (
                updated.get("statut") if isinstance(updated, dict) else "mis à jour"
            )
            self._apply_filters_and_refresh()
            self._set_feedback(
                "ok",
                f"État de {objet_id} mis à jour (statut : {new_statut}).",
            )
        except ApplicationException as exc:
            self._set_feedback("err", str(exc))
        except Exception as exc:
            self._set_feedback("err", f"{type(exc).__name__}: {exc}")

    def _active_filter_summary(self) -> str:
        parts: list[str] = [self.scope_var.get().strip()]
        query = self.search_var.get().strip()
        if query:
            parts.append(f"Recherche : {query}")
        etat = self.filter_etat_var.get().strip()
        if etat and etat != "Tous les états":
            parts.append(f"État : {etat}")
        statut = self.filter_statut_var.get().strip()
        if statut and statut != "Tous les statuts":
            parts.append(f"Statut : {statut}")
        return " | ".join(p for p in parts if p) or "Aucun filtre actif"

    def _benevole_display(self, mat_benevole: str) -> str:
        clean_mat = mat_benevole.strip().upper()
        return self._benevole_labels.get(clean_mat, clean_mat) if clean_mat else "—"

    def _collect_displayed_rows(self) -> tuple[list[str], list[list[str]]]:
        headers = [title for _key, title, _width in self.COLUMNS]
        rows: list[list[str]] = []
        for index, item in enumerate(self._visible_items):
            type_label, cat_label, caution_label, benevole_label = (
                self._resolve_display_labels(item)
            )
            rows.append(
                [
                    str(index + 1),
                    str(item.get("id_objet") or "—"),
                    str(item.get("nom") or "—"),
                    str(item.get("description") or "—"),
                    type_label,
                    cat_label,
                    caution_label,
                    str(item.get("etat") or "—"),
                    str(item.get("statut") or "—"),
                    benevole_label,
                    _format_date_only(item.get("create_at")),
                ]
            )
        return headers, rows

    def _on_export_pdf(self) -> None:
        if not self._visible_items:
            self._set_feedback("warn", "Aucun objet affiché à exporter en PDF.")
            return

        default_name = (
            f"objets_catalogue_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        )
        target_path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="Enregistrer le catalogue des objets en PDF",
            defaultextension=".pdf",
            initialfile=default_name,
            filetypes=[("Fichiers PDF", "*.pdf"), ("Tous les fichiers", "*.*")],
        )
        if not target_path:
            return

        headers, rows = self._collect_displayed_rows()
        ratios = (
            0.035,  # N°
            0.080,  # Référence
            0.125,  # Nom
            0.185,  # Description
            0.105,  # Type
            0.105,  # Catégorie
            0.075,  # Caution
            0.090,  # État
            0.085,  # Statut
            0.120,  # Bénévole
            0.085,  # Créé le
        )
        try:
            engine = export_table_pdf(
                target_path=target_path,
                title="Catalogue des objets",
                footer_label="Bibliothèque - Export objets",
                headers=headers,
                rows=rows,
                filter_summary=self._active_filter_summary(),
                generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
                colors_cfg=COLORS,
                ratios=ratios,
                status_column="Statut",
                landscape_mode=True,
            )
            self._set_feedback(
                "ok", f"PDF exporté ({engine}, {len(rows)} objet(s)) : {target_path}"
            )
        except Exception as exc:
            self._set_feedback(
                "err", f"Erreur export PDF : {type(exc).__name__}: {exc}"
            )