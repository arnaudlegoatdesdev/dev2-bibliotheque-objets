from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
import tkinter as tk
from tkinter import ttk
from typing import Any
from datetime import datetime
from tkinter import filedialog
from UI.GUI.components.pdf_export import export_table_pdf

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
    return "".join(parts[:2]) or "FA"


def _extract_formule_id(item: dict[str, Any] | None) -> str:
    if not isinstance(item, dict):
        return ""
    for key in ("id_type_abonnement", "id", "formule_id"):
        val = item.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    return ""


def _parse_prix_float(raw: Any) -> float:
    if isinstance(raw, bool) or raw is None:
        raise ValueError("Le prix de l'abonnement doit être un nombre.")
    if isinstance(raw, (int, float)):
        val = float(raw)
    else:
        text = (
            str(raw)
            .strip()
            .replace("EUR", "")
            .replace("€", "")
            .replace(",", ".")
            .replace(" ", "")
        )
        if not text:
            raise ValueError("Le prix de l'abonnement est obligatoire.")
        val = float(text)
    if val < 0:
        raise ValueError("Le prix de l'abonnement ne peut pas être négatif.")
    return val


def _format_prix(raw: Any) -> str:
    try:
        val = _parse_prix_float(raw)
    except ValueError:
        text = str(raw or "").strip()
        return text if text else "—"
    if val.is_integer():
        return f"{int(val)} EUR"
    return f"{val:.2f} EUR"


def _parse_quota_int(raw: Any) -> int:
    if isinstance(raw, bool) or raw is None:
        raise ValueError("Le nombre d'emprunts possibles doit être un entier.")
    if isinstance(raw, int):
        val = raw
    else:
        text = str(raw).strip().replace(" ", "")
        if not text:
            raise ValueError("Le nombre d'emprunts possibles est obligatoire.")
        val = int(text)
    if val <= 0:
        raise ValueError("Le nombre d'emprunts possibles doit être supérieur à 0.")
    return val


class _FormuleDialog(tk.Toplevel):
    """Fenêtre modale Tkinter (sans emoji ni icône) pour créer ou modifier une formule."""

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
            "Créer une formule d'abonnement"
            if action == "create"
            else "Modifier une formule d'abonnement"
        )
        self.configure(bg=COLORS["bg"])
        self.resizable(False, False)
        try:
            self.transient(toplevel)
        except tk.TclError:
            pass
        self.grab_set()

        self._titre_var = tk.StringVar()
        self._prix_var = tk.StringVar(value="0")
        self._quota_var = tk.StringVar(value="1")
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
                "Nouvelle formule d'abonnement"
                if self.action == "create"
                else "Mise à jour de la formule"
            ),
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(anchor="w", pady=(0, 12))

        item = self.target_item
        self._titre_var.set(str(item.get("titre") or ""))
        initial_prix = item.get("prix_abonnement", 0)
        self._prix_var.set("0" if initial_prix in (None, "") else str(initial_prix))
        initial_quota = item.get("nbr_emprunts_possible", 1)
        self._quota_var.set("1" if initial_quota in (None, "") else str(initial_quota))

        tk.Label(
            card,
            text="Titre",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        ttk.Entry(card, textvariable=self._titre_var, width=42).pack(
            fill="x", pady=(3, 10)
        )

        tk.Label(
            card,
            text="Prix de l'abonnement (EUR >= 0)",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        ttk.Entry(card, textvariable=self._prix_var, width=42).pack(
            fill="x", pady=(3, 10)
        )

        tk.Label(
            card,
            text="Nombre d'emprunts possibles (entier > 0)",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        ttk.Entry(card, textvariable=self._quota_var, width=42).pack(
            fill="x", pady=(3, 10)
        )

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
            self._show_error("Service formules d'abonnement indisponible.")
            return

        titre = self._titre_var.get().strip()
        try:
            prix = _parse_prix_float(self._prix_var.get())
            quota = _parse_quota_int(self._quota_var.get())
        except ValueError as exc:
            self._show_error(str(exc))
            return

        try:
            if self.action == "create":
                session_id = str(getattr(self.session, "id_session", "") or "").strip()
                created = self.service.create_formule(
                    session_id=session_id,
                    titre=titre,
                    prix_abonnement=prix,
                    nbr_emprunts_possible=quota,
                )
                created_titre = (
                    created.get("titre") if isinstance(created, dict) else titre
                )
                self.result_message = f"Formule '{created_titre}' créée."
            else:
                formule_id = _extract_formule_id(self.target_item)
                if not formule_id:
                    self._show_error("Identifiant de formule introuvable.")
                    return
                updated = self.service.update_formule(
                    id_type_abonnement=formule_id,
                    titre=titre,
                    prix_abonnement=prix,
                    nbr_emprunts_possible=quota,
                )
                updated_titre = (
                    updated.get("titre") if isinstance(updated, dict) else titre
                )
                self.result_message = f"Formule '{updated_titre}' mise à jour."

            self.grab_release()
            self.destroy()
        except ApplicationException as exc:
            self._show_error(str(exc))
        except Exception as exc:
            self._show_error(f"{type(exc).__name__}: {exc}")


class FormulesScreen(ttk.Frame):
    """Écran Tkinter de gestion des formules d'abonnement (sans emoji ni icône)."""

    COLUMNS: tuple[tuple[str, str, int], ...] = (
        ("num", "N°", 48),
        ("id_type_abonnement", "Référence", 112),
        ("titre", "Titre", 220),
        ("prix_abonnement", "Prix", 115),
        ("nbr_emprunts_possible", "Emprunts max", 130),
        ("matricule_admin", "Administrateur", 135),
        ("create_at", "Créé le", 105),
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

        self._configure_styles()
        self._build_ui()
        self._apply_filters_and_refresh()

    @property
    def _formule_service(self) -> Any:
        return (
            getattr(self.services, "formule_abonnement_service", None)
            or getattr(self.services, "formules_abonnement_service", None)
            or getattr(self.services, "formule_service", None)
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
            text="Formules d'abonnement",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 20, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_col,
            text="Offres, tarifs et quotas d'emprunts simultanés",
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
            text="0 formule",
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
        search_entry = ttk.Entry(toolbar, textvariable=self.search_var, width=36)
        search_entry.pack(side="left", padx=(0, 10))
        search_entry.bind("<Return>", lambda _e: self._apply_filters_and_refresh())

        self._tarif_labels = {
            "Toutes les formules": "ALL",
            "Gratuites (0 EUR)": "FREE",
            "Payantes (> 0 EUR)": "PAID",
        }
        self.filter_tarif_var = tk.StringVar(value="Toutes les formules")
        tarif_cb = ttk.Combobox(
            toolbar,
            textvariable=self.filter_tarif_var,
            values=tuple(self._tarif_labels.keys()),
            state="readonly",
            width=24,
        )
        tarif_cb.pack(side="left", padx=(0, 10))
        tarif_cb.bind(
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

        # Fiche détaillée soignée de la formule sélectionnée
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

        self._detail_title_var = tk.StringVar(value="Aucune formule sélectionnée")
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

        self._prix_canvas = tk.Canvas(
            detail_header,
            width=142,
            height=26,
            bg=COLORS["surface"],
            highlightthickness=0,
            bd=0,
        )
        self._prix_canvas.pack(side="right")
        self._prix_rect = self._prix_canvas.create_rectangle(
            1, 1, 141, 25, fill=COLORS["surface_alt"], outline=COLORS["border"], width=1
        )
        self._prix_text = self._prix_canvas.create_text(
            71,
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
            ("id_type_abonnement", "Référence"),
            ("nbr_emprunts_possible", "Emprunts max"),
            ("matricule_admin", "Administrateur"),
            ("create_at", "Créé le"),
            ("update_at", "Mis à jour le"),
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
                wraplength=220,
                justify="left",
            ).pack(anchor="w", pady=(1, 0))

        # Barre d'actions
        bottom_bar = tk.Frame(panel, bg=COLORS["bg"])
        bottom_bar.pack(fill="x", pady=(0, 10))

        ttk.Button(
            bottom_bar,
            text="Créer une formule",
            style="Accent.TButton",
            command=lambda: self._open_modal("create"),
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            bottom_bar,
            text="Modifier la formule",
            command=self._on_edit,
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

    def _set_count(self, total: int) -> None:
        label = f"{total} formule{'s' if total > 1 else ''}"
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
        self.filter_tarif_var.set("Toutes les formules")
        self._apply_filters_and_refresh()

    def _apply_filters_and_refresh(self) -> None:
        query = self.search_var.get().strip().lower()
        tarif_filter = self._tarif_labels.get(self.filter_tarif_var.get(), "ALL")

        self.tree.delete(*self.tree.get_children())
        self._iid_to_index.clear()
        self._visible_items = []
        self._selected_item = None

        svc = self._formule_service
        if svc is None or not callable(getattr(svc, "list_formules", None)):
            self._set_count(0)
            self._set_feedback("warn", "formule_abonnement_service non configuré.")
            return

        try:
            raw_items = list(svc.list_formules() or [])
            filtered: list[dict[str, Any]] = []

            for item in raw_items:
                if not isinstance(item, dict):
                    continue
                try:
                    prix_val = _parse_prix_float(item.get("prix_abonnement", 0))
                except ValueError:
                    prix_val = 0.0

                if tarif_filter == "FREE" and prix_val > 0:
                    continue
                if tarif_filter == "PAID" and prix_val <= 0:
                    continue

                if query:
                    haystack = " ".join(
                        (
                            str(item.get("id_type_abonnement") or ""),
                            str(item.get("titre") or ""),
                            str(item.get("matricule_admin") or ""),
                            str(item.get("prix_abonnement") or ""),
                            str(item.get("nbr_emprunts_possible") or ""),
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
                quota_raw = item.get("nbr_emprunts_possible", "—")
                quota_label = (
                    f"{quota_raw} emprunt{'s' if str(quota_raw) != '1' else ''}"
                    if str(quota_raw).isdigit()
                    else str(quota_raw or "—")
                )
                self.tree.insert(
                    "",
                    "end",
                    iid=iid,
                    tags=(tag,),
                    values=(
                        str(index + 1),
                        str(item.get("id_type_abonnement") or "—"),
                        str(item.get("titre") or "—"),
                        _format_prix(item.get("prix_abonnement")),
                        quota_label,
                        str(item.get("matricule_admin") or "—"),
                        _format_date_only(item.get("create_at")),
                    ),
                )

            if filtered:
                self.tree.selection_set("row_0")
                self._update_detail_box(filtered[0])
            else:
                self._clear_detail_box()

            self._set_feedback("info", f"{len(filtered)} formule(s) affichée(s).")
        except ApplicationException as exc:
            self._set_feedback("err", str(exc))
        except Exception as exc:
            self._set_feedback("err", f"{type(exc).__name__}: {exc}")

    def _clear_detail_box(self) -> None:
        self._detail_title_var.set("Aucune formule sélectionnée")
        self._detail_sub_var.set(
            "Sélectionnez une ligne dans le tableau pour consulter sa fiche."
        )
        self._badge_canvas.itemconfigure(self._badge_text, text="—")
        self._prix_canvas.itemconfigure(
            self._prix_rect, fill=COLORS["surface_alt"], outline=COLORS["border"]
        )
        self._prix_canvas.itemconfigure(self._prix_text, text="—", fill=COLORS["muted"])
        for var in self._detail_vars.values():
            var.set("—")

    def _update_detail_box(self, item: dict[str, Any]) -> None:
        self._selected_item = item
        formule_id = _extract_formule_id(item) or "—"
        titre = str(item.get("titre") or "—")
        admin = str(item.get("matricule_admin") or "—")
        prix_label = _format_prix(item.get("prix_abonnement"))
        quota = item.get("nbr_emprunts_possible", "—")

        try:
            is_free = _parse_prix_float(item.get("prix_abonnement", 0)) == 0.0
        except ValueError:
            is_free = False

        self._detail_title_var.set(titre)
        self._detail_sub_var.set(f"{formule_id}  |  Créé par {admin}")
        self._badge_canvas.itemconfigure(self._badge_text, text=_initials(titre))

        if is_free:
            bg_pill, fg_pill = COLORS["ok_bg"], COLORS["ok_fg"]
        else:
            bg_pill, fg_pill = COLORS["surface_alt"], COLORS["accent"]

        self._prix_canvas.itemconfigure(self._prix_rect, fill=bg_pill, outline=fg_pill)
        self._prix_canvas.itemconfigure(self._prix_text, text=prix_label, fill=fg_pill)

        self._detail_vars["id_type_abonnement"].set(formule_id)
        self._detail_vars["nbr_emprunts_possible"].set(str(quota))
        self._detail_vars["matricule_admin"].set(admin)
        self._detail_vars["create_at"].set(_format_date_only(item.get("create_at")))
        self._detail_vars["update_at"].set(_format_date_only(item.get("update_at")))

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
        dlg = _FormuleDialog(
            self,
            service=self._formule_service,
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
            self._set_feedback("err", "Sélectionnez d'abord une formule dans la liste.")
            return
        self._open_modal("edit", target_item=self._selected_item)

    def _on_inspect_selected(self) -> None:
        formule_id = _extract_formule_id(self._selected_item)
        if not formule_id:
            self._set_feedback("warn", "Sélectionnez d'abord une formule dans la liste.")
            return
        svc = self._formule_service
        if svc is None or not callable(getattr(svc, "get_formule", None)):
            self._set_feedback("err", "get_formule indisponible.")
            return
        try:
            fresh = svc.get_formule(formule_id)
            if isinstance(fresh, dict):
                self._update_detail_box(fresh)
                self._set_feedback("ok", f"Fiche {formule_id} rechargée.")
        except ApplicationException as exc:
            self._set_feedback("err", str(exc))
        except Exception as exc:
            self._set_feedback("err", f"{type(exc).__name__}: {exc}")

    def _active_filter_summary(self) -> str:
        parts: list[str] = []
        query = self.search_var.get().strip()
        if query:
            parts.append(f"Recherche : {query}")
        tarif = self.filter_tarif_var.get().strip()
        if tarif and tarif != "Toutes les formules":
            parts.append(f"Tarif : {tarif}")
        return " | ".join(parts) if parts else "Aucun filtre actif"

    def _collect_displayed_rows(self) -> tuple[list[str], list[list[str]]]:
        headers = [title for _key, title, _width in self.COLUMNS]
        rows: list[list[str]] = []

        for index, item in enumerate(self._visible_items):
            quota_raw = item.get("nbr_emprunts_possible", "—")
            quota_label = (
                f"{quota_raw} emprunt{'s' if str(quota_raw) != '1' else ''}"
                if str(quota_raw).isdigit()
                else str(quota_raw or "—")
            )
            rows.append(
                [
                    str(index + 1),
                    _extract_formule_id(item) or "—",
                    str(item.get("titre") or "—"),
                    _format_prix(item.get("prix_abonnement")),
                    quota_label,
                    str(item.get("matricule_admin") or "—"),
                    _format_date_only(item.get("create_at")),
                ]
            )
        return headers, rows

    def _on_export_pdf(self) -> None:
        if not self._visible_items:
            self._set_feedback("warn", "Aucune formule affichée à exporter en PDF.")
            return

        default_name = (
            f"formules_abonnement_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        )
        target_path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="Enregistrer les formules d'abonnement en PDF",
            defaultextension=".pdf",
            initialfile=default_name,
            filetypes=[("Fichiers PDF", "*.pdf"), ("Tous les fichiers", "*.*")],
        )
        if not target_path:
            return

        headers, rows = self._collect_displayed_rows()
        ratios = (
            0.055,  # N°
            0.130,  # Référence
            0.285,  # Titre
            0.125,  # Prix
            0.155,  # Emprunts max
            0.165,  # Administrateur
            0.140,  # Créé le
        )
        try:
            engine = export_table_pdf(
                target_path=target_path,
                title="Formules d'abonnement",
                footer_label="Bibliothèque - Export formules d'abonnement",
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
                "ok", f"PDF exporté ({engine}, {len(rows)} formule(s)) : {target_path}"
            )
        except Exception as exc:
            self._set_feedback(
                "err", f"Erreur export PDF : {type(exc).__name__}: {exc}"
            )