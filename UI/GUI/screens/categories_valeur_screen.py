from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
import tkinter as tk
from tkinter import ttk
from typing import Any
from datetime import datetime
from decimal import Decimal, InvalidOperation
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


def _initials(titre: str) -> str:
    parts = [p.strip()[:1].upper() for p in str(titre or "").split() if p.strip()]
    return "".join(parts[:2]) or "CV"


def _extract_categorie_id(item: dict[str, Any] | None) -> str:
    if not isinstance(item, dict):
        return ""
    for key in ("id_categorie", "id", "categorie_id"):
        val = item.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    return ""


def _parse_caution_int(raw: Any) -> int:
    if isinstance(raw, bool) or raw is None:
        return 0
    if isinstance(raw, int):
        return raw
    if isinstance(raw, float):
        if raw.is_integer():
            return int(raw)
        raise ValueError("Le montant de caution doit être un entier.")
    text = str(raw).strip().replace(" ", "")
    if not text:
        raise ValueError("Le montant de caution est obligatoire.")
    return int(text)

def _read_cat_field(item: Any, *keys: str) -> str:
    target = item.get("_obj", item) if isinstance(item, dict) and "_obj" in item else item
    for key in keys:
        if isinstance(target, dict) and key in target and target[key] is not None:
            return str(target[key]).strip()
        if hasattr(target, key):
            val = getattr(target, key)
            if val is not None:
                return str(val).strip()
        return ""

def _format_montant_caution(value: Any) -> str:
    if value is None or value == "":
            return "—"
    if isinstance(value, (int, float, Decimal)):
        try:
            return f"{Decimal(str(value)):.2f} €"
        except InvalidOperation:
            return str(value)
    text = str(value).strip()
    if not text:
        return "—"
    normalized = text.replace("€", "").replace(",", ".").strip()
    try:
        return f"{Decimal(normalized):.2f} €"
    except InvalidOperation:
        return text

class _CategorieValeurDialog(tk.Toplevel):
    """Fenêtre modale Tkinter (sans emoji ni icône) pour créer ou modifier une catégorie de valeur."""

    def __init__(
        self,
        parent: tk.Misc,
        service: Any,
        session: GuiSession,
        action: str,
        target_item: dict[str, Any] | None = None,
    ) -> None:
        toplevel = parent.winfo_toplevel()
        super().__init__(toplevel)
        self.service = service
        self.session = session
        self.action = action
        self.target_item = target_item or {}
        self.result_message: str | None = None

        self.title(
            "Créer une catégorie de valeur"
            if action == "create"
            else "Modifier une catégorie de valeur"
        )
        self.configure(bg=COLORS["bg"])
        self.resizable(False, False)
        try:
            self.transient(toplevel)
        except tk.TclError:
            pass
        self.grab_set()

        self._titre_var = tk.StringVar()
        self._caution_var = tk.StringVar(value="0")
        self._desc_text: tk.Text | None = None
        self._build_form()
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self._admin_labels: dict[str, str] = {}

    def _load_admin_labels(self) -> dict[str, str]:
        labels: dict[str, str] = {}
        user_svc = (
                getattr(self.services, "user_service", None)
                or getattr(self.services, "utilisateur_service", None)
        )
        if user_svc is None:
            return labels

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
            prenom = str(row.get("prenom") or row.get("first_name") or "").strip()
            nom = str(row.get("nom") or row.get("last_name") or "").strip()
            full_name = f"{prenom} {nom}".strip()
            if not full_name:
                continue
            for key in ("matricule", "mat_benevole", "id_utilisateur", "id_user", "id"):
                val = str(row.get(key) or "").strip()
                if val:
                    labels[val.upper()] = full_name
                    labels[val.lower()] = full_name
        return labels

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
                "Nouvelle catégorie de valeur"
                if self.action == "create"
                else "Mise à jour de la catégorie"
            ),
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(anchor="w", pady=(0, 12))

        item = self.target_item
        self._titre_var.set(str(item.get("titre") or ""))
        initial_caution = item.get("montant_caution", 0)
        self._caution_var.set(
            "0" if initial_caution in (None, "") else str(initial_caution)
        )

        tk.Label(
            card,
            text="Titre",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        ttk.Entry(card, textvariable=self._titre_var, width=44).pack(
            fill="x", pady=(3, 10)
        )

        tk.Label(
            card,
            text="Montant de caution (entier >= 0)",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        ttk.Entry(card, textvariable=self._caution_var, width=44).pack(
            fill="x", pady=(3, 10)
        )

        tk.Label(
            card,
            text="Description",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        self._desc_text = tk.Text(
            card,
            width=44,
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
            wraplength=360,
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

    def _submit(self) -> None:
        if self.service is None:
            self._show_error("Service catégories de valeur indisponible.")
            return

        titre = self._titre_var.get().strip()
        description = (
            self._desc_text.get("1.0", "end").strip()
            if self._desc_text is not None
            else ""
        )

        try:
            montant_caution = _parse_caution_int(self._caution_var.get())
            if montant_caution < 0:
                self._show_error("Le montant de caution ne peut pas être négatif.")
                return
        except ValueError as exc:
            self._show_error(str(exc))
            return

        try:
            if self.action == "create":
                session_id = str(getattr(self.session, "id_session", "") or "").strip()
                created = self.service.create_categorie(
                    session_id=session_id,
                    titre=titre,
                    description=description,
                    montant_caution=montant_caution,
                )
                created_titre = (
                    created.get("titre") if isinstance(created, dict) else titre
                )
                self.result_message = f"Catégorie '{created_titre}' créée."
            else:
                cat_id = _extract_categorie_id(self.target_item)
                if not cat_id:
                    self._show_error("Identifiant de catégorie introuvable.")
                    return
                updated = self.service.update_categorie(
                    id_categorie=cat_id,
                    titre=titre,
                    description=description,
                    montant_caution=montant_caution,
                )
                updated_titre = (
                    updated.get("titre") if isinstance(updated, dict) else titre
                )
                self.result_message = f"Catégorie '{updated_titre}' mise à jour."

            self.grab_release()
            self.destroy()
        except ApplicationException as exc:
            self._show_error(str(exc))
        except Exception as exc:
            self._show_error(f"{type(exc).__name__}: {exc}")



class CategoriesValeurScreen(ttk.Frame):
    """Écran Tkinter de gestion des catégories de valeur (sans emoji ni icône)."""

    COLUMNS: tuple[tuple[str, str, int], ...] = (
        ("num", "N°", 56),
        ("id_categorie", "Référence", 130),
        ("titre", "Titre", 210),
        ("description", "Description", 300),
        ("montant_caution", "Caution", 120),
        ("administrateur", "Administrateur", 185),
        ("create_at", "Créé le", 115),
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
        self._admin_labels: dict[str, str] = {}

        self._configure_styles()
        self._build_ui()
        self._apply_filters_and_refresh()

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
            rowheight=30,
            borderwidth=0,
            font=("TkDefaultFont", 10),
        )
        style.configure(
            "Modern.Treeview.Heading",
            background=COLORS["surface_alt"],
            foreground=COLORS["muted"],
            relief="flat",
            padding=(4, 8),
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
            text="Catégories de valeur",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 20, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_col,
            text="Niveaux de valorisation, montants de caution et traçabilité",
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
            text="0 catégorie",
            fill=COLORS["text"],
            font=("TkDefaultFont", 9, "bold"),
        )
        ttk.Button(
            right_col, text="Actualiser", command=self._apply_filters_and_refresh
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
        search_entry = ttk.Entry(toolbar, textvariable=self.search_var, width=38)
        search_entry.pack(side="left", padx=(0, 10))
        search_entry.bind("<Return>", lambda _e: self._apply_filters_and_refresh())

        self._caution_labels = {
            "Toutes les cautions": "ALL",
            "Sans caution (0 EUR)": "ZERO",
            "Avec caution (> 0 EUR)": "POSITIVE",
        }
        self.filter_caution_var = tk.StringVar(value="Toutes les cautions")
        caution_cb = ttk.Combobox(
            toolbar,
            textvariable=self.filter_caution_var,
            values=tuple(self._caution_labels.keys()),
            state="readonly",
            width=24,
        )
        caution_cb.pack(side="left", padx=(0, 10))
        caution_cb.bind(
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
                minwidth=max(width, 54),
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

        # Fiche détaillée soignée de la catégorie sélectionnée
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

        self._detail_title_var = tk.StringVar(value="Aucune catégorie sélectionnée")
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

        self._caution_canvas = tk.Canvas(
            detail_header,
            width=148,
            height=26,
            bg=COLORS["surface"],
            highlightthickness=0,
            bd=0,
        )
        self._caution_canvas.pack(side="right")
        self._caution_rect = self._caution_canvas.create_rectangle(
            1, 1, 147, 25, fill=COLORS["surface_alt"], outline=COLORS["border"], width=1
        )
        self._caution_text = self._caution_canvas.create_text(
            74,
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
            ("id_categorie", "Référence"),
            ("administrateur", "Administrateur"),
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
                wraplength=920 if key == "description" else 220,
                justify="left",
            ).pack(anchor="w", pady=(1, 0))

        # Barre d'actions
        bottom_bar = tk.Frame(panel, bg=COLORS["bg"])
        bottom_bar.pack(fill="x", pady=(0, 10))

        ttk.Button(
            bottom_bar,
            text="Créer une catégorie",
            style="Accent.TButton",
            command=lambda: self._open_modal("create"),
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            bottom_bar,
            text="Modifier la catégorie",
            command=self._on_edit,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            bottom_bar,
            text="Inspecter la sélection",
            command=self._on_inspect_selected,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            bottom_bar,
            text="Exporter PDF",
            command=self._on_export_pdf,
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

    def _load_admin_labels(self) -> dict[str, str]:
        labels: dict[str, str] = {}
        user_svc = self._user_service
        if user_svc is None:
            return labels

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
            prenom = str(row.get("prenom") or row.get("first_name") or "").strip()
            nom = str(row.get("nom") or row.get("last_name") or "").strip()
            full_name = f"{prenom} {nom}".strip()
            if not full_name:
                continue
            for key in (
                "matricule",
                "mat_benevole",
                "id_utilisateur",
                "id_user",
                "id_administrateur",
                "id",
            ):
                val = str(row.get(key) or "").strip()
                if val:
                    labels[val.upper()] = full_name
                    labels[val.lower()] = full_name
        return labels

    def _admin_label(self, item: dict[str, Any]) -> str:
        for direct_key in (
            "administrateur_nom",
            "admin_nom",
            "nom_administrateur",
            "benevole_nom",
        ):
            val = str(item.get(direct_key) or "").strip()
            if val:
                return val

        for key in (
            "id_administrateur",
            "matricule_admin",
            "mat_admin",
            "mat_benevole",
            "administrateur",
        ):
            raw = str(item.get(key) or "").strip()
            if not raw:
                continue
            resolved = self._admin_labels.get(raw.upper()) or self._admin_labels.get(
                raw.lower()
            )
            if resolved:
                return resolved
            return raw
        return "—"

    def _set_count(self, total: int) -> None:
        label = f"{total} catégorie{'s' if total > 1 else ''}"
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
        self.filter_caution_var.set("Toutes les cautions")
        self._apply_filters_and_refresh()

    def _apply_filters_and_refresh(self) -> None:
        query = self.search_var.get().strip().lower()
        caution_filter = self._caution_labels.get(self.filter_caution_var.get(), "ALL")

        self.tree.delete(*self.tree.get_children())
        self._iid_to_index.clear()
        self._visible_items = []
        self._selected_item = None

        svc = self._categorie_service
        if svc is None or not hasattr(svc, "list_categories"):
            self._set_count(0)
            self._set_feedback("warn", "categorie_valeur_service non configuré.")
            return

        self._admin_labels = self._load_admin_labels()

        try:
            raw_items = list(svc.list_categories() or [])
            filtered: list[dict[str, Any]] = []

            for item in raw_items:
                if not isinstance(item, dict):
                    continue
                try:
                    caution = _parse_caution_int(item.get("montant_caution", 0))
                except ValueError:
                    caution = 0

                if caution_filter == "ZERO" and caution != 0:
                    continue
                if caution_filter == "POSITIVE" and caution <= 0:
                    continue

                admin_display = self._admin_label(item)
                if query:
                    haystack = " ".join(
                        (
                            str(item.get("id_categorie") or ""),
                            str(item.get("titre") or ""),
                            str(item.get("description") or ""),
                            str(item.get("id_administrateur") or ""),
                            admin_display,
                            str(caution),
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
                try:
                    caution = _parse_caution_int(item.get("montant_caution", 0))
                except ValueError:
                    caution = 0
                self.tree.insert(
                    "",
                    "end",
                    iid=iid,
                    tags=(tag,),
                    values=(
                        str(index + 1),
                        str(item.get("id_categorie") or "—"),
                        str(item.get("titre") or "—"),
                        str(item.get("description") or "—"),
                        f"{caution} EUR",
                        self._admin_label(item),
                        _format_date_only(item.get("create_at")),
                    ),
                )

            if filtered:
                self.tree.selection_set("row_0")
                self._update_detail_box(filtered[0])
            else:
                self._clear_detail_box()

            self._set_feedback("info", f"{len(filtered)} catégorie(s) affichée(s).")
        except ApplicationException as exc:
            self._set_feedback("err", str(exc))
        except Exception as exc:
            self._set_feedback("err", f"{type(exc).__name__}: {exc}")

    def _clear_detail_box(self) -> None:
        self._detail_title_var.set("Aucune catégorie sélectionnée")
        self._detail_sub_var.set(
            "Sélectionnez une ligne dans le tableau pour consulter sa fiche."
        )
        self._badge_canvas.itemconfigure(self._badge_text, text="—")
        self._caution_canvas.itemconfigure(
            self._caution_rect, fill=COLORS["surface_alt"], outline=COLORS["border"]
        )
        self._caution_canvas.itemconfigure(
            self._caution_text, text="—", fill=COLORS["muted"]
        )
        for var in self._detail_vars.values():
            var.set("—")

    def _update_detail_box(self, item: dict[str, Any]) -> None:
        self._selected_item = item
        cat_id = _extract_categorie_id(item) or "—"
        titre = str(item.get("titre") or "—")
        admin = self._admin_label(item)
        desc = str(item.get("description") or "").strip() or "—"
        try:
            caution = _parse_caution_int(item.get("montant_caution", 0))
        except ValueError:
            caution = 0

        self._detail_title_var.set(titre)
        self._detail_sub_var.set(f"{cat_id}  |  Créé par {admin}")
        self._badge_canvas.itemconfigure(self._badge_text, text=_initials(titre))

        if caution > 0:
            bg_pill, fg_pill, txt_pill = (
                COLORS["warn_bg"],
                COLORS["warn_fg"],
                f"Caution : {caution} EUR",
            )
        else:
            bg_pill, fg_pill, txt_pill = (
                COLORS["ok_bg"],
                COLORS["ok_fg"],
                "Sans caution",
            )
        self._caution_canvas.itemconfigure(
            self._caution_rect, fill=bg_pill, outline=fg_pill
        )
        self._caution_canvas.itemconfigure(
            self._caution_text, text=txt_pill, fill=fg_pill
        )

        self._detail_vars["id_categorie"].set(cat_id)
        self._detail_vars["administrateur"].set(admin)
        self._detail_vars["create_at"].set(_format_date_only(item.get("create_at")))
        self._detail_vars["update_at"].set(_format_date_only(item.get("update_at")))
        self._detail_vars["description"].set(desc)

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
        dlg = _CategorieValeurDialog(
            self,
            service=self._categorie_service,
            session=self.session,
            action=action,
            target_item=target_item,
        )
        self.wait_window(dlg)
        if dlg.result_message:
            self._apply_filters_and_refresh()
            self._set_feedback("ok", dlg.result_message)

    def _on_edit(self) -> None:
        if self._selected_item is None:
            self._set_feedback(
                "err", "Sélectionnez d'abord une catégorie dans la liste."
            )
            return
        self._open_modal("edit", target_item=self._selected_item)

    def _on_inspect_selected(self) -> None:
        cat_id = _extract_categorie_id(self._selected_item)
        if not cat_id:
            self._set_feedback(
                "warn", "Sélectionnez d'abord une catégorie dans la liste."
            )
            return
        svc = self._categorie_service
        if svc is None or not hasattr(svc, "get_categorie"):
            self._set_feedback("err", "get_categorie indisponible.")
            return
        try:
            fresh = svc.get_categorie(cat_id)
            if isinstance(fresh, dict):
                self._update_detail_box(fresh)
                self._set_feedback("ok", f"Fiche {cat_id} rechargée.")
        except ApplicationException as exc:
            self._set_feedback("err", str(exc))
        except Exception as exc:
            self._set_feedback("err", f"{type(exc).__name__}: {exc}")

    def _active_filter_summary(self) -> str:
        parts: list[str] = []
        query = self.search_var.get().strip()
        if query:
            parts.append(f"Recherche : {query}")
        caution_lbl = self.filter_caution_var.get().strip()
        if caution_lbl and caution_lbl != "Toutes les cautions":
            parts.append(f"Caution : {caution_lbl}")
        return " | ".join(parts) if parts else "Aucun filtre actif"

    def _collect_displayed_rows(self) -> tuple[list[str], list[list[str]]]:
        headers = [title for _key, title, _width in self.COLUMNS]
        rows: list[list[str]] = []

        for index, item in enumerate(self._visible_items):
            try:
                caution = _parse_caution_int(item.get("montant_caution", 0))
            except ValueError:
                caution = 0
            rows.append(
                [
                    str(index + 1),
                    _extract_categorie_id(item) or str(item.get("id_categorie") or "—"),
                    str(item.get("titre") or "—"),
                    str(item.get("description") or "—"),
                    f"{caution} EUR",
                    self._admin_label(item),
                    _format_date_only(item.get("create_at")),
                ]
            )
        return headers, rows

    def _on_export_pdf(self) -> None:
        if not self._visible_items:
            self._set_feedback("warn", "Aucune catégorie affichée à exporter en PDF.")
            return

        default_name = (
            f"categories_valeur_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        )
        target_path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="Enregistrer les catégories de valeur en PDF",
            defaultextension=".pdf",
            initialfile=default_name,
            filetypes=[("Fichiers PDF", "*.pdf"), ("Tous les fichiers", "*.*")],
        )
        if not target_path:
            return

        headers, rows = self._collect_displayed_rows()
        ratios = (
            0.050,  # N°
            0.125,  # Référence
            0.185,  # Titre
            0.255,  # Description
            0.105,  # Caution
            0.165,  # Administrateur
            0.115,  # Créé le
        )
        try:
            engine = export_table_pdf(
                target_path=target_path,
                title="Catégories de valeur",
                footer_label="Bibliothèque - Export catégories de valeur",
                headers=headers,
                rows=rows,
                filter_summary=self._active_filter_summary(),
                generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
                colors_cfg=COLORS,
                ratios=ratios,
                status_column=None,
                landscape_mode=True,
            )
            self._set_feedback(
                "ok", f"PDF exporté ({engine}, {len(rows)} catégorie(s)) : {target_path}"
            )
        except Exception as exc:
            self._set_feedback(
                "err", f"Erreur export PDF : {type(exc).__name__}: {exc}"
            )