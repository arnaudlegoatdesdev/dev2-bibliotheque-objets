from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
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


def _get_current_session_id(session: GuiSession | None) -> str:
    if session is None:
        return ""
    for attr in ("id_session", "session_id"):
        val = getattr(session, attr, None)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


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
        return val.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(val, date):
        return val.isoformat()
    if hasattr(val, "isoformat"):
        return str(val.isoformat())[:19].replace("T", " ")
    return str(val).strip()


def _resolve_sauvegarde_service(services: GuiServices) -> Any:
    for attr in ("sauvegarde_service", "sauvegardes_service", "backup_service"):
        svc = getattr(services, attr, None)
        if svc is not None:
            return svc
    return None


def _build_benevoles_cache(
    services: GuiServices, session: GuiSession | None
) -> dict[str, str]:
    """Construit un index {MATRICULE: 'Prénom Nom'} depuis la session et les services."""
    cache: dict[str, str] = {}

    for attr in ("user_service", "auth_service", "user_repo", "utilisateur_service"):
        source = getattr(services, attr, None)
        if source is None:
            continue
        for method_name in (
            "lister",
            "list_users",
            "list_users_detailed",
            "get_all",
            "lister_utilisateurs",
        ):
            fn = getattr(source, method_name, None)
            if not callable(fn):
                continue
            try:
                for u in fn() or []:
                    mat = (
                        _read_field(
                            u, "matricule", "matricule_admin", "id_benevole", "id"
                        )
                        .strip()
                        .upper()
                    )
                    if not mat:
                        continue
                    nom_complet = (
                        f"{_read_field(u, 'prenom')} {_read_field(u, 'nom')}".strip()
                    )
                    label = nom_complet or _read_field(u, "email")
                    if label and mat not in cache:
                        cache[mat] = label
            except Exception:
                continue

    if session is not None:
        user = getattr(session, "user", None)
        if isinstance(user, dict):
            mat = (
                str(user.get("matricule") or user.get("matricule_admin") or "")
                .strip()
                .upper()
            )
            nom_complet = f"{user.get('prenom', '')} {user.get('nom', '')}".strip()
            if mat and (nom_complet or user.get("email")):
                cache[mat] = nom_complet or str(user.get("email")).strip()
        elif user is not None:
            mat = _read_field(user, "matricule", "matricule_admin").upper()
            nom_complet = (
                f"{_read_field(user, 'prenom')} {_read_field(user, 'nom')}".strip()
            )
            label = nom_complet or _read_field(user, "email")
            if mat and label:
                cache[mat] = label

    return cache


def _resolve_benevole_name(
    services: GuiServices,
    session: GuiSession | None,
    matricule: str,
    cache: dict[str, str] | None = None,
) -> str:
    """Retourne le nom complet du bénévole pour un matricule donné, sinon le matricule."""
    cible = (matricule or "").strip().upper()
    if not cible:
        return "—"
    if cache and cible in cache:
        return cache[cible]
    fallback_cache = _build_benevoles_cache(services, session)
    return fallback_cache.get(cible, cible)


def _default_backup_url(services: GuiServices) -> str:
    service = _resolve_sauvegarde_service(services)
    dossier_data = getattr(service, "_dossier_data", None)
    if isinstance(dossier_data, Path):
        return str(dossier_data.parent / "Sauvegardes")
    return "Sauvegardes"


def _parse_local_path(url: str) -> Path | None:
    raw = (url or "").strip()
    if not raw or raw.startswith(("http://", "https://")):
        return None
    chemin = raw[7:] if raw.startswith("file://") else raw
    if len(chemin) >= 3 and chemin[0] == "/" and chemin[2] == ":":
        chemin = chemin[1:]
    return Path(chemin)


def _count_json_files(url: str, id_sauvegarde: str = "") -> str:
    dossier = _parse_local_path(url)
    if dossier is None or not dossier.exists() or not dossier.is_dir():
        return "—"
    if dossier.name.startswith("sauvegarde_"):
        return str(len(list(dossier.glob("*.json"))))

    subdirs = [
        p for p in dossier.iterdir() if p.is_dir() and p.name.startswith("sauvegarde_")
    ]
    if id_sauvegarde:
        matched = [p for p in subdirs if f"_{id_sauvegarde}_" in p.name]
        if matched:
            latest = max(matched, key=lambda p: (p.name, p.stat().st_mtime))
            return str(len(list(latest.glob("*.json"))))
    if subdirs:
        latest = max(subdirs, key=lambda p: (p.name, p.stat().st_mtime))
        return str(len(list(latest.glob("*.json"))))
    return str(len(list(dossier.glob("*.json"))))


def _initials(label: str) -> str:
    parts = [p.strip()[:1].upper() for p in str(label or "").split() if p.strip()]
    return "".join(parts[:2]) or "SV"


class _CreerSauvegardeDialog(tk.Toplevel):
    """Modale (sans emoji ni icône) de création et d'exécution d'une sauvegarde."""

    def __init__(
        self,
        parent: tk.Misc,
        services: GuiServices,
        session: GuiSession,
    ) -> None:
        toplevel = parent.winfo_toplevel()
        super().__init__(toplevel)
        self.services = services
        self.session = session
        self.result_message: str | None = None

        self.title("Nouvelle sauvegarde")
        self.configure(bg=COLORS["bg"])
        self.resizable(False, False)
        try:
            self.transient(toplevel)
        except tk.TclError:
            pass
        self.grab_set()

        default_url = _default_backup_url(services)
        self._titre_var = tk.StringVar()
        self._desc_var = tk.StringVar()
        self._url_var = tk.StringVar(value=default_url)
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
            text="Nouvelle sauvegarde",
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(anchor="w")
        tk.Label(
            card,
            text="Copie les fichiers JSON vers un dossier local ou une URL file://.",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9),
        ).pack(anchor="w", pady=(2, 12))

        tk.Label(
            card,
            text="Titre",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        ttk.Entry(card, textvariable=self._titre_var, width=54).pack(
            fill="x", pady=(3, 10)
        )

        tk.Label(
            card,
            text="Description",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        ttk.Entry(card, textvariable=self._desc_var, width=54).pack(
            fill="x", pady=(3, 10)
        )

        tk.Label(
            card,
            text="Destination (dossier local ou file://)",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        row_url = tk.Frame(card, bg=COLORS["surface"])
        row_url.pack(fill="x", pady=(3, 10))
        ttk.Entry(row_url, textvariable=self._url_var, width=42).pack(
            side="left", fill="x", expand=True, padx=(0, 6)
        )
        ttk.Button(row_url, text="Parcourir", command=self._browse_dir).pack(
            side="left"
        )

        initial_err = (
            "Avertissement : service de sauvegarde non initialisé."
            if _resolve_sauvegarde_service(self.services) is None
            else ""
        )
        self.err_lbl = tk.Label(
            card,
            text=initial_err,
            bg=COLORS["err_bg"],
            fg=COLORS["err_fg"],
            font=("TkDefaultFont", 9),
            anchor="w",
            padx=10,
            pady=6,
            wraplength=440,
        )
        if initial_err:
            self.err_lbl.pack(fill="x", pady=(0, 8))

        btns = tk.Frame(card, bg=COLORS["surface"])
        btns.pack(fill="x", pady=(8, 0))
        ttk.Button(btns, text="Annuler", command=self._cancel).pack(
            side="right", padx=(8, 0)
        )
        ttk.Button(
            btns, text="Exécuter", style="Accent.TButton", command=self._submit
        ).pack(side="right")

    def _browse_dir(self) -> None:
        current = self._url_var.get().strip()
        initial = current if Path(current).exists() else str(Path.home())
        chosen = filedialog.askdirectory(
            parent=self,
            title="Choisir le dossier de destination",
            initialdir=initial,
        )
        if chosen:
            self._url_var.set(chosen)

    def _show_error(self, msg: str) -> None:
        self.err_lbl.configure(text=msg)
        if not self.err_lbl.winfo_manager():
            self.err_lbl.pack(fill="x", pady=(0, 8))

    def _cancel(self) -> None:
        self.result_message = None
        self.grab_release()
        self.destroy()

    def _submit(self) -> None:
        titre = self._titre_var.get().strip()
        description = self._desc_var.get().strip()
        url = self._url_var.get().strip()
        session_id = _get_current_session_id(self.session)

        if not titre:
            self._show_error("Erreur : le titre est obligatoire.")
            return
        if not url:
            self._show_error("Erreur : la destination est obligatoire.")
            return
        if not session_id:
            self._show_error("Erreur : session utilisateur introuvable.")
            return

        service = _resolve_sauvegarde_service(self.services)
        if service is None:
            self._show_error("Erreur : service de sauvegarde indisponible.")
            return

        try:
            sauvegarde = service.creer_et_executer_sauvegarde(
                titre=titre,
                description=description,
                url=url,
                id_session=session_id,
            )
            sid = _read_field(sauvegarde, "id_sauvegarde", "id")
            self.result_message = f"Succès : sauvegarde {sid} exécutée."
            self.grab_release()
            self.destroy()
        except ApplicationException as exc:
            self._show_error(f"Erreur : {exc}")
        except Exception as exc:
            self._show_error(f"Erreur : {exc}")


class _ConfirmerReexecutionDialog(tk.Toplevel):
    """Modale de confirmation avant réexécution d'une sauvegarde."""

    def __init__(
        self, parent: tk.Misc, id_sauvegarde: str, titre: str, url: str
    ) -> None:
        toplevel = parent.winfo_toplevel()
        super().__init__(toplevel)
        self.confirmed = False

        self.title("Confirmer la réexécution")
        self.configure(bg=COLORS["bg"])
        self.resizable(False, False)
        try:
            self.transient(toplevel)
        except tk.TclError:
            pass
        self.grab_set()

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
            text="Confirmer la réexécution",
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(anchor="w")
        tk.Label(
            card,
            text=(
                "Une nouvelle copie des fichiers JSON sera générée vers la "
                "destination enregistrée."
            ),
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9),
            wraplength=420,
            justify="left",
        ).pack(anchor="w", pady=(2, 12))

        tk.Label(
            card,
            text=f"ID : {id_sauvegarde} — {titre}",
            bg=COLORS["surface_alt"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 9, "bold"),
            anchor="w",
            padx=10,
            pady=6,
            wraplength=420,
        ).pack(fill="x", pady=(0, 6))
        tk.Label(
            card,
            text=f"Destination : {url}",
            bg=COLORS["surface_alt"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 9),
            anchor="w",
            padx=10,
            pady=6,
            wraplength=420,
        ).pack(fill="x", pady=(0, 12))

        btns = tk.Frame(card, bg=COLORS["surface"])
        btns.pack(fill="x")
        ttk.Button(btns, text="Annuler", command=self._cancel).pack(
            side="right", padx=(8, 0)
        )
        ttk.Button(
            btns, text="Réexécuter", style="Accent.TButton", command=self._confirm
        ).pack(side="right")

        self.protocol("WM_DELETE_WINDOW", self._cancel)

    def _confirm(self) -> None:
        self.confirmed = True
        self.grab_release()
        self.destroy()

    def _cancel(self) -> None:
        self.confirmed = False
        self.grab_release()
        self.destroy()


class _ConfirmerRestaurationDialog(tk.Toplevel):
    """Modale de confirmation avant restauration des fichiers JSON."""

    def __init__(
        self, parent: tk.Misc, id_sauvegarde: str, titre: str, url: str
    ) -> None:
        toplevel = parent.winfo_toplevel()
        super().__init__(toplevel)
        self.archive_dir: str | None = None
        self._url = url

        self.title("Confirmer la restauration")
        self.configure(bg=COLORS["bg"])
        self.resizable(False, False)
        try:
            self.transient(toplevel)
        except tk.TclError:
            pass
        self.grab_set()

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
            text="Confirmer la restauration",
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(anchor="w")
        tk.Label(
            card,
            text=(
                "Cette action remplacera les fichiers JSON actuels par ceux de "
                "la sauvegarde."
            ),
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9),
            wraplength=430,
            justify="left",
        ).pack(anchor="w", pady=(2, 12))

        tk.Label(
            card,
            text=f"ID : {id_sauvegarde} — {titre}",
            bg=COLORS["surface_alt"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 9, "bold"),
            anchor="w",
            padx=10,
            pady=6,
            wraplength=430,
        ).pack(fill="x", pady=(0, 6))
        tk.Label(
            card,
            text=f"Source par défaut : {url}",
            bg=COLORS["surface_alt"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 9),
            anchor="w",
            padx=10,
            pady=6,
            wraplength=430,
        ).pack(fill="x", pady=(0, 10))

        tk.Label(
            card,
            text="Dossier d'archive précis (optionnel)",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")

        self._archive_var = tk.StringVar()
        row = tk.Frame(card, bg=COLORS["surface"])
        row.pack(fill="x", pady=(3, 12))
        ttk.Entry(row, textvariable=self._archive_var, width=42).pack(
            side="left", fill="x", expand=True, padx=(0, 6)
        )
        ttk.Button(row, text="Parcourir", command=self._browse_dir).pack(side="left")

        btns = tk.Frame(card, bg=COLORS["surface"])
        btns.pack(fill="x")
        ttk.Button(btns, text="Annuler", command=self._cancel).pack(
            side="right", padx=(8, 0)
        )
        ttk.Button(
            btns, text="Restaurer", style="Accent.TButton", command=self._confirm
        ).pack(side="right")

        self.protocol("WM_DELETE_WINDOW", self._cancel)

    def _browse_dir(self) -> None:
        current = self._archive_var.get().strip() or self._url
        parsed = _parse_local_path(current)
        initial = (
            str(parsed)
            if parsed is not None and parsed.exists()
            else str(Path.home())
        )
        chosen = filedialog.askdirectory(
            parent=self,
            title="Choisir le dossier d'archive",
            initialdir=initial,
        )
        if chosen:
            self._archive_var.set(chosen)

    def _confirm(self) -> None:
        self.archive_dir = self._archive_var.get().strip()
        self.grab_release()
        self.destroy()

    def _cancel(self) -> None:
        self.archive_dir = None
        self.grab_release()
        self.destroy()


class SauvegardesScreen(ttk.Frame):
    """Écran Tkinter de gestion, réexécution et restauration des sauvegardes JSON."""

    COLUMNS: tuple[tuple[str, str, int], ...] = (
        ("num", "N°", 50),
        ("id_sauvegarde", "ID", 104),
        ("titre", "Titre", 200),
        ("date", "Date", 155),
        ("json_count", "JSON", 72),
        ("benevole", "Bénévole", 165),
        ("url", "Destination", 260),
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

        self._items: list[dict[str, Any]] = []
        self._filtered: list[dict[str, Any]] = []
        self._selected: dict[str, Any] | None = None
        self._iid_to_index: dict[str, int] = {}
        self._detail_vars: dict[str, tk.StringVar] = {}
        self._benevoles_cache: dict[str, str] = {}
        self._last_tree_width: int = 0

        self._configure_styles()
        self._build_ui()
        self._refresh_data()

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
            text="Gestion des sauvegardes",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 20, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_col,
            text="Création, consultation, réexécution et restauration des sauvegardes JSON.",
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
            text="0 sauvegarde",
            fill=COLORS["text"],
            font=("TkDefaultFont", 9, "bold"),
        )
        ttk.Button(
            right_col,
            text="Rafraîchir",
            command=lambda: self._refresh_data("Liste actualisée."),
        ).pack(side="left")

        # Barre de recherche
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
        search_entry = ttk.Entry(toolbar, textvariable=self.search_var, width=48)
        search_entry.pack(side="left", padx=(0, 10))
        search_entry.bind("<Return>", lambda _e: self._apply_filters())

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

        self._detail_title_var = tk.StringVar(value="Aucune sauvegarde sélectionnée")
        tk.Label(
            title_info,
            textvariable=self._detail_title_var,
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(anchor="w")

        self._detail_sub_var = tk.StringVar(
            value="Sélectionnez une sauvegarde pour afficher ses détails."
        )
        tk.Label(
            title_info,
            textvariable=self._detail_sub_var,
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9),
        ).pack(anchor="w", pady=(1, 0))

        tk.Frame(detail_card, bg=COLORS["border"], height=1).pack(fill="x", pady=(12, 12))

        detail_grid = tk.Frame(detail_card, bg=COLORS["surface"])
        detail_grid.pack(fill="x")

        fields = (
            ("date", "Date"),
            ("benevole", "Bénévole"),
            ("json_count", "Fichiers JSON"),
            ("url", "Destination"),
            ("description", "Description"),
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
                wraplength=260,
                justify="left",
            ).pack(anchor="w", pady=(1, 0))

        # Barre d'actions (alignée sur le TUI)
        bottom_bar = tk.Frame(panel, bg=COLORS["bg"])
        bottom_bar.pack(fill="x", pady=(0, 10))

        ttk.Button(
            bottom_bar,
            text="Nouvelle sauvegarde",
            style="Accent.TButton",
            command=self._on_create,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(bottom_bar, text="Réexécuter", command=self._on_rerun).pack(
            side="left", padx=(0, 6)
        )
        ttk.Button(bottom_bar, text="Restaurer", command=self._on_restore).pack(
            side="left"
        )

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
                "url": 0.40,
                "titre": 0.26,
                "benevole": 0.20,
                "date": 0.14,
            }
            for key, _title, base_w in self.COLUMNS:
                add = int(extra * weights.get(key, 0.0))
                self.tree.column(key, width=base_w + add)
        else:
            for key, _title, base_w in self.COLUMNS:
                self.tree.column(key, width=base_w)

    def _set_count(self, total: int) -> None:
        label = f"{total} sauvegarde{'s' if total > 1 else ''}"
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
        self._apply_filters("Filtres réinitialisés.")

    def _refresh_data(self, status_message: str | None = None) -> None:
        self._benevoles_cache = _build_benevoles_cache(self.services, self.session)
        service = _resolve_sauvegarde_service(self.services)
        try:
            if service is None:
                raw: list[Any] = []
                if not status_message:
                    status_message = (
                        "Avertissement : service de sauvegarde non initialisé."
                    )
            elif hasattr(service, "lister"):
                raw = list(service.lister() or [])
            else:
                raw = []
            self._items = [x if isinstance(x, dict) else {"_obj": x} for x in raw]
        except Exception as exc:
            self._items = []
            status_message = f"Erreur chargement sauvegardes : {exc}"
        self._apply_filters(status_message)

    def _apply_filters(self, status_message: str | None = None) -> None:
        query = self.search_var.get().strip().lower()
        result = list(self._items)
        if query:
            result = [
                x
                for x in result
                if query in _read_field(x, "id_sauvegarde", "id").lower()
                or query in _read_field(x, "titre").lower()
                or query in _read_field(x, "description").lower()
                or query in _read_field(x, "id_benevole").lower()
                or query
                in _resolve_benevole_name(
                    self.services,
                    self.session,
                    _read_field(x, "id_benevole"),
                    self._benevoles_cache,
                ).lower()
                or query in _read_field(x, "url").lower()
            ]

        self._filtered = result
        self._set_count(len(self._filtered))

        self.tree.delete(*self.tree.get_children())
        self._iid_to_index.clear()

        for index, item in enumerate(self._filtered):
            iid = f"row_{index}"
            self._iid_to_index[iid] = index
            tag = "even" if index % 2 else "odd"
            sid = _read_field(item, "id_sauvegarde", "id")
            url = _read_field(item, "url")
            benevole_nom = _resolve_benevole_name(
                self.services,
                self.session,
                _read_field(item, "id_benevole"),
                self._benevoles_cache,
            )
            self.tree.insert(
                "",
                "end",
                iid=iid,
                tags=(tag,),
                values=(
                    str(index + 1),
                    sid or "—",
                    _read_field(item, "titre") or "—",
                    _read_field(item, "date", "update_at") or "—",
                    _count_json_files(url, sid),
                    benevole_nom,
                    url or "—",
                ),
            )

        if self._filtered:
            self.tree.selection_set("row_0")
            self._set_selected(self._filtered[0])
        else:
            self._set_selected(None)

        summary = f"{len(self._filtered)} sauvegarde(s)."
        msg = f"{status_message} — {summary}" if status_message else summary
        self._set_feedback("info", msg)

    def _set_selected(self, item: dict[str, Any] | None) -> None:
        self._selected = item
        if not item:
            self._detail_title_var.set("Aucune sauvegarde sélectionnée")
            self._detail_sub_var.set(
                "Sélectionnez une sauvegarde pour afficher ses détails."
            )
            self._badge_canvas.itemconfigure(self._badge_text, text="—")
            for var in self._detail_vars.values():
                var.set("—")
            return

        sid = _read_field(item, "id_sauvegarde", "id") or "—"
        titre = _read_field(item, "titre") or "—"
        description = _read_field(item, "description") or "—"
        date_txt = _read_field(item, "date") or "—"
        matricule = _read_field(item, "id_benevole")
        benevole = _resolve_benevole_name(
            self.services, self.session, matricule, self._benevoles_cache
        )
        url = _read_field(item, "url") or "—"

        self._detail_title_var.set(f"{sid} — {titre}")
        self._detail_sub_var.set(f"Bénévole : {benevole}")
        self._badge_canvas.itemconfigure(self._badge_text, text=_initials(titre))

        self._detail_vars["date"].set(date_txt)
        self._detail_vars["benevole"].set(benevole)
        self._detail_vars["json_count"].set(_count_json_files(url, sid))
        self._detail_vars["url"].set(url)
        self._detail_vars["description"].set(description)

    def _on_tree_select(self, _event: tk.Event[tk.Misc]) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        idx = self._iid_to_index.get(sel[0])
        if idx is not None and 0 <= idx < len(self._filtered):
            self._set_selected(self._filtered[idx])

    def _on_create(self) -> None:
        dlg = _CreerSauvegardeDialog(self, self.services, self.session)
        self.wait_window(dlg)
        if dlg.result_message:
            self._refresh_data(dlg.result_message)

    def _on_rerun(self) -> None:
        if not self._selected:
            self._set_feedback("warn", "Sélectionnez une sauvegarde.")
            return
        sid = _read_field(self._selected, "id_sauvegarde", "id")
        titre = _read_field(self._selected, "titre") or sid
        url = _read_field(self._selected, "url")
        dlg = _ConfirmerReexecutionDialog(self, sid, titre, url)
        self.wait_window(dlg)
        if dlg.confirmed:
            self._exec_rerun(sid)

    def _on_restore(self) -> None:
        if not self._selected:
            self._set_feedback("warn", "Sélectionnez une sauvegarde.")
            return
        sid = _read_field(self._selected, "id_sauvegarde", "id")
        titre = _read_field(self._selected, "titre") or sid
        url = _read_field(self._selected, "url")
        dlg = _ConfirmerRestaurationDialog(self, sid, titre, url)
        self.wait_window(dlg)
        if dlg.archive_dir is not None:
            self._exec_restore(sid, dlg.archive_dir)

    def _exec_rerun(self, id_sauvegarde: str) -> None:
        service = _resolve_sauvegarde_service(self.services)
        if service is None:
            self._set_feedback("err", "Service de sauvegarde indisponible.")
            return
        try:
            service.reexecuter_sauvegarde(id_sauvegarde)
            self._refresh_data(f"Sauvegarde {id_sauvegarde} réexécutée.")
        except Exception as exc:
            self._set_feedback("err", f"Erreur réexécution : {exc}")

    def _exec_restore(self, id_sauvegarde: str, archive_dir: str) -> None:
        service = _resolve_sauvegarde_service(self.services)
        if service is None:
            self._set_feedback("err", "Service de sauvegarde indisponible.")
            return
        try:
            restaures = service.restaurer_sauvegarde(
                id_sauvegarde,
                dossier_archive=archive_dir or None,
            )
            nb = len(restaures) if isinstance(restaures, (list, tuple, set)) else 0
            self._refresh_data(
                f"Restauration effectuée depuis {id_sauvegarde} ({nb} fichier(s) JSON)."
            )
        except Exception as exc:
            self._set_feedback("err", f"Erreur restauration : {exc}")