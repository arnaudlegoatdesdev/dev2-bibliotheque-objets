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
    from Enums.RoleUser import RoleUser  # type: ignore[import-not-found]
except Exception:  # pragma: no cover
    RoleUser = None  # type: ignore[assignment]

try:
    from Enums.StatutUser import StatutUser  # type: ignore[import-not-found]
except Exception:  # pragma: no cover
    StatutUser = None  # type: ignore[assignment]

try:
    from Exceptions.application_exceptions import ApplicationException  # type: ignore[import-not-found]
except Exception:  # pragma: no cover
    ApplicationException = Exception  # type: ignore[assignment]


def _role_member(name: str) -> Any:
    if RoleUser is not None and hasattr(RoleUser, name):
        return getattr(RoleUser, name)
    return name


def _role_name(enum_member: Any, fallback: str) -> str:
    if enum_member is not None and hasattr(enum_member, "name"):
        return str(enum_member.name)
    return fallback


def _status_member(target: str) -> Any:
    cleaned = str(target or "").strip()
    upper = cleaned.upper()
    if StatutUser is not None:
        if upper in ("ACTIF", "ACT", "ACTIVE") or cleaned == "Actif":
            return getattr(StatutUser, "ACTIF", "Actif")
        if (
            upper in ("INACTIF", "INACT", "DESACTIVE", "DÉSACTIVÉ", "DESACTIV", "DÉSACTIV")
            or cleaned in ("Désactivé", "Desactive")
        ):
            return getattr(StatutUser, "INACTIF", "Désactivé")
        if hasattr(StatutUser, upper):
            return getattr(StatutUser, upper)
        try:
            return StatutUser(cleaned)
        except Exception:
            pass
    return cleaned


def _status_value(target: str, fallback: str) -> str:
    member = _status_member(target)
    if hasattr(member, "value"):
        return str(member.value)
    return fallback


def _extract_user_id(user: dict[str, Any] | None) -> str:
    if not isinstance(user, dict):
        return ""
    for key in ("id_user", "id", "user_id", "uuid"):
        val = user.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    return ""


def _extract_admin_id(session: GuiSession) -> str | None:
    for attr in ("id_user", "user_id"):
        val = getattr(session, attr, None)
        if val is not None and str(val).strip():
            return str(val).strip()
    user_obj = getattr(session, "user", None)
    if isinstance(user_obj, dict):
        extracted = _extract_user_id(user_obj)
        if extracted:
            return extracted
    elif user_obj is not None:
        for attr in ("id_user", "id"):
            val = getattr(user_obj, attr, None)
            if val is not None and str(val).strip():
                return str(val).strip()
    return None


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


def _initials(nom: str, prenom: str) -> str:
    parts = [p.strip()[:1].upper() for p in (prenom, nom) if p and p.strip()]
    return "".join(parts) or "—"


def _call_first(
    source: Any, methods: tuple[str, ...], *args: Any, **kwargs: Any
) -> tuple[bool, Any]:
    if source is None:
        return False, None
    for name in methods:
        fn = getattr(source, name, None)
        if not callable(fn):
            continue
        try:
            return True, fn(*args, **kwargs)
        except TypeError:
            try:
                return True, fn(*args)
            except Exception:
                raise
    return False, None


class _UserActionDialog(tk.Toplevel):
    """Fenêtre modale Tkinter (sans emoji ni icône) branchée sur UserService & PasswordService."""

    def __init__(
        self,
        parent: tk.Misc,
        user_service: Any,
        password_service: Any,
        auth_service: Any,
        session: GuiSession,
        action: str,
        target_user: dict[str, Any] | None = None,
    ) -> None:
        toplevel = parent.winfo_toplevel()
        super().__init__(toplevel)
        self.user_service = user_service
        self.password_service = password_service
        self.auth_service = auth_service
        self.session = session
        self.action = action
        self.target_user = target_user or {}
        self.result_message: str | None = None

        titles = {
            "create": "Créer un utilisateur",
            "profile": "Modifier utilisateur",
            "password": "Changer mon mot de passe",
            "reset": "Réinitialiser mot de passe (Admin)",
        }
        self.title(titles.get(action, "Action utilisateur"))
        self.configure(bg=COLORS["bg"])
        self.resizable(False, False)
        try:
            self.transient(toplevel)
        except tk.TclError:
            pass
        self.grab_set()

        self._vars: dict[str, tk.StringVar] = {}
        self._build_form()
        self.protocol("WM_DELETE_WINDOW", self._cancel)

    def _add_entry(
        self,
        host: tk.Misc,
        key: str,
        label: str,
        initial: str = "",
        show: str = "",
        state: str = "normal",
    ) -> None:
        tk.Label(
            host,
            text=label,
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        var = tk.StringVar(value=initial)
        self._vars[key] = var
        entry = ttk.Entry(host, textvariable=var, show=show, width=42)
        if state != "normal":
            entry.configure(state=state)
        entry.pack(fill="x", pady=(3, 9))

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

        titles = {
            "create": "Nouveau compte opérateur",
            "profile": "Mise à jour téléphone / image",
            "password": "Sécurité du compte actif",
            "reset": "Réinitialisation administrative",
        }
        tk.Label(
            card,
            text=titles.get(self.action, "Action utilisateur"),
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(anchor="w", pady=(0, 12))

        u = self.target_user
        role_admin = _role_name(getattr(RoleUser, "ADMINISTRATEUR", None), "ADMINISTRATEUR")
        role_benev = _role_name(getattr(RoleUser, "BENEVOLE", None), "BENEVOLE")

        if self.action == "create":
            self._add_entry(card, "nom", "Nom", "")
            self._add_entry(card, "prenom", "Prénom", "")
            self._add_entry(card, "date_naissance", "Date naissance (AAAA-MM-JJ)", "")
            self._add_entry(card, "email", "E-mail", "")
            self._add_entry(card, "telephone", "Téléphone", "")
            self._add_entry(card, "image", "Image (optionnel)", "")
            tk.Label(
                card,
                text="Rôle",
                bg=COLORS["surface"],
                fg=COLORS["muted"],
                font=("TkDefaultFont", 9, "bold"),
            ).pack(anchor="w")
            role_var = tk.StringVar(value=role_benev)
            self._vars["role"] = role_var
            ttk.Combobox(
                card,
                textvariable=role_var,
                values=(role_benev, role_admin),
                state="readonly",
            ).pack(fill="x", pady=(3, 9))
            self._add_entry(card, "password", "Mot de passe", "", show="*")

        elif self.action == "profile":
            self._add_entry(
                card, "telephone", "Téléphone", str(u.get("telephone") or "")
            )
            self._add_entry(
                card,
                "image",
                "Image (vide pour effacer)",
                "" if u.get("image") in (None, "—") else str(u.get("image")),
            )

        elif self.action == "password":
            self._add_entry(card, "current_password", "Mot de passe actuel", "", show="*")
            self._add_entry(card, "new_password", "Nouveau mot de passe", "", show="*")
            self._add_entry(card, "confirm_password", "Confirmation", "", show="*")

        elif self.action == "reset":
            self._add_entry(card, "new_password", "Nouveau mot de passe", "", show="*")

        self.err_lbl = tk.Label(
            card,
            text="",
            bg=COLORS["err_bg"],
            fg=COLORS["err_fg"],
            font=("TkDefaultFont", 9),
            anchor="w",
            padx=10,
            pady=6,
            wraplength=340,
        )

        btns = tk.Frame(card, bg=COLORS["surface"])
        btns.pack(fill="x", pady=(10, 0))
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
        try:
            if self.action == "create":
                if self.user_service is None or not hasattr(self.user_service, "create_user"):
                    self._show_error("user_service.create_user indisponible.")
                    return

                nom = self._vars["nom"].get().strip()
                prenom = self._vars["prenom"].get().strip()
                dob = self._vars["date_naissance"].get().strip()
                email = self._vars["email"].get().strip()
                telephone = self._vars["telephone"].get().strip()
                image_raw = self._vars["image"].get().strip()
                image = image_raw if image_raw else None
                role_val = _role_member(self._vars["role"].get().strip())
                password = self._vars["password"].get()

                res = self.user_service.create_user(
                    nom=nom,
                    prenom=prenom,
                    date_naissance=dob,
                    email=email,
                    password=password,
                    telephone=telephone,
                    image=image,
                    role=role_val,
                )
                msg = (
                    res.get("message")
                    if isinstance(res, dict) and res.get("message")
                    else "Utilisateur créé avec succès."
                )
                self.result_message = str(msg)

            elif self.action == "profile":
                if self.user_service is None or not hasattr(
                    self.user_service, "update_user_profile"
                ):
                    self._show_error("user_service.update_user_profile indisponible.")
                    return

                id_user = _extract_user_id(self.target_user)
                if not id_user:
                    self._show_error("Utilisateur cible introuvable.")
                    return

                telephone = self._vars["telephone"].get().strip()
                image = self._vars["image"].get().strip()

                res = self.user_service.update_user_profile(
                    id_user=id_user,
                    telephone=telephone,
                    image=image,
                    session_id=self.session.id_session,
                    auth_service=self.auth_service,
                )
                msg = (
                    res.get("message")
                    if isinstance(res, dict) and res.get("message")
                    else "Téléphone et image mis à jour avec succès."
                )
                self.result_message = str(msg)

            elif self.action == "password":
                current_pwd = self._vars["current_password"].get()
                new_pwd = self._vars["new_password"].get()
                confirm_pwd = self._vars["confirm_password"].get()

                pwd_service = self.password_service
                if pwd_service is not None and hasattr(pwd_service, "change_password"):
                    res = pwd_service.change_password(
                        session_id=str(self.session.id_session or ""),
                        current_password=current_pwd,
                        new_password=new_pwd,
                        confirm_password=confirm_pwd,
                    )
                else:
                    ok, res = _call_first(
                        self.user_service,
                        ("change_password",),
                        session_id=self.session.id_session,
                        current_password=current_pwd,
                        new_password=new_pwd,
                        confirm_password=confirm_pwd,
                    )
                    if not ok:
                        self._show_error("Service de mot de passe indisponible.")
                        return

                msg = (
                    res.get("message")
                    if isinstance(res, dict) and res.get("message")
                    else "Mot de passe modifié avec succès."
                )
                self.result_message = str(msg)

            elif self.action == "reset":
                target_user_id = _extract_user_id(self.target_user)
                if not target_user_id:
                    self._show_error("Utilisateur cible introuvable.")
                    return
                new_pwd = self._vars["new_password"].get()

                pwd_service = self.password_service
                if pwd_service is not None and hasattr(
                    pwd_service, "admin_reset_password"
                ):
                    res = pwd_service.admin_reset_password(
                        session_id=str(self.session.id_session or ""),
                        target_user_id=target_user_id,
                        new_password=new_pwd,
                    )
                else:
                    ok, res = _call_first(
                        self.user_service,
                        ("admin_reset_password",),
                        session_id=self.session.id_session,
                        target_user_id=target_user_id,
                        new_password=new_pwd,
                    )
                    if not ok:
                        self._show_error(
                            "password_service.admin_reset_password indisponible."
                        )
                        return

                msg = (
                    res.get("message")
                    if isinstance(res, dict) and res.get("message")
                    else "Mot de passe réinitialisé avec succès."
                )
                self.result_message = str(msg)

            self.grab_release()
            self.destroy()
        except ApplicationException as exc:
            self._show_error(str(exc))
        except Exception as exc:
            self._show_error(str(exc))


class UtilisateursScreen(ttk.Frame):
    """Écran Tkinter moderne et sobre de gestion des utilisateurs (sans emoji ni icône)."""

    COLUMNS: tuple[tuple[str, str, int], ...] = (
        ("num", "N°", 56),
        ("matricule", "Matricule", 140),
        ("nom", "Nom", 125),
        ("prenom", "Prénom", 125),
        ("date_naissance", "Date naissance", 120),
        ("email", "E-mail", 190),
        ("telephone", "Téléphone", 120),
        ("image", "Image", 95),
        ("role", "Rôle", 130),
        ("statut", "Statut", 95),
        ("create_at", "Créé le", 112),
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

        self._visible_users: list[dict[str, Any]] = []
        self._selected_user: dict[str, Any] | None = None
        self._iid_to_index: dict[str, int] = {}
        self._detail_vars: dict[str, tk.StringVar] = {}

        self._configure_styles()
        self._build_ui()
        self._apply_filters_and_refresh()

    @property
    def _user_service(self) -> Any:
        return getattr(self.services, "user_service", None) or getattr(
            self.services, "utilisateur_service", None
        )

    @property
    def _password_service(self) -> Any:
        return getattr(self.services, "password_service", None)

    @property
    def _auth_service(self) -> Any:
        return getattr(self.services, "auth_service", None)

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

        top = tk.Frame(panel, bg=COLORS["bg"])
        top.pack(fill="x", pady=(0, 14))

        title_col = tk.Frame(top, bg=COLORS["bg"])
        title_col.pack(side="left")
        tk.Label(
            title_col,
            text="Utilisateurs",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 20, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_col,
            text="Comptes opérateurs, rôles, statuts et réinitialisations",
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
            text="0 compte",
            fill=COLORS["text"],
            font=("TkDefaultFont", 9, "bold"),
        )
        ttk.Button(
            right_col, text="Actualiser", command=self._apply_filters_and_refresh
        ).pack(side="left")

        role_admin = _role_name(getattr(RoleUser, "ADMINISTRATEUR", None), "ADMINISTRATEUR")
        role_benev = _role_name(getattr(RoleUser, "BENEVOLE", None), "BENEVOLE")
        stat_actif = _status_value("ACTIF", "Actif")
        stat_desactive = _status_value("INACTIF", "Désactivé")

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
        search_entry = ttk.Entry(toolbar, textvariable=self.search_var, width=34)
        search_entry.pack(side="left", padx=(0, 10))
        search_entry.bind("<Return>", lambda _e: self._apply_filters_and_refresh())

        self._role_labels = {
            "Tous les rôles": "ALL",
            "Administrateur": role_admin,
            "Bénévole": role_benev,
        }
        self.filter_role_var = tk.StringVar(value="Tous les rôles")
        role_cb = ttk.Combobox(
            toolbar,
            textvariable=self.filter_role_var,
            values=tuple(self._role_labels.keys()),
            state="readonly",
            width=18,
        )
        role_cb.pack(side="left", padx=(0, 10))
        role_cb.bind("<<ComboboxSelected>>", lambda _e: self._apply_filters_and_refresh())

        self._status_labels = {
            "Tous les statuts": "ALL",
            stat_actif: stat_actif,
            stat_desactive: stat_desactive,
        }
        self.filter_status_var = tk.StringVar(value="Tous les statuts")
        status_cb = ttk.Combobox(
            toolbar,
            textvariable=self.filter_status_var,
            values=tuple(self._status_labels.keys()),
            state="readonly",
            width=20,
        )
        status_cb.pack(side="left", padx=(0, 10))
        status_cb.bind("<<ComboboxSelected>>", lambda _e: self._apply_filters_and_refresh())

        ttk.Button(
            toolbar,
            text="Filtrer",
            style="Accent.TButton",
            command=self._apply_filters_and_refresh,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(toolbar, text="Réinitialiser", command=self._reset_filters).pack(
            side="left"
        )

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
                stretch=False,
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

        # Fiche détaillée soignée de l'utilisateur sélectionné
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

        self._avatar_canvas = tk.Canvas(
            detail_header,
            width=42,
            height=42,
            bg=COLORS["surface"],
            highlightthickness=0,
            bd=0,
        )
        self._avatar_canvas.pack(side="left", padx=(0, 12))
        self._avatar_canvas.create_oval(
            2, 2, 40, 40, fill=COLORS["surface_alt"], outline=COLORS["border"], width=1
        )
        self._avatar_text = self._avatar_canvas.create_text(
            21,
            21,
            text="—",
            fill=COLORS["accent"],
            font=("TkDefaultFont", 11, "bold"),
        )

        identity_col = tk.Frame(detail_header, bg=COLORS["surface"])
        identity_col.pack(side="left", fill="x", expand=True)

        self._detail_name_var = tk.StringVar(value="Aucun utilisateur sélectionné")
        tk.Label(
            identity_col,
            textvariable=self._detail_name_var,
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(anchor="w")

        self._detail_sub_var = tk.StringVar(
            value="Sélectionnez une ligne dans le tableau pour consulter sa fiche."
        )
        tk.Label(
            identity_col,
            textvariable=self._detail_sub_var,
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9),
        ).pack(anchor="w", pady=(1, 0))

        self._status_canvas = tk.Canvas(
            detail_header,
            width=102,
            height=26,
            bg=COLORS["surface"],
            highlightthickness=0,
            bd=0,
        )
        self._status_canvas.pack(side="right")
        self._status_rect = self._status_canvas.create_rectangle(
            1, 1, 101, 25, fill=COLORS["surface_alt"], outline=COLORS["border"], width=1
        )
        self._status_text = self._status_canvas.create_text(
            51,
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
            ("matricule", "Matricule"),
            ("naissance", "Naissance"),
            ("role", "Rôle"),
            ("cree_le", "Créé le"),
            ("email", "E-mail"),
            ("telephone", "Téléphone"),
            ("image", "Image"),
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
            ).pack(anchor="w", pady=(1, 0))

        bottom_bar = tk.Frame(panel, bg=COLORS["bg"])
        bottom_bar.pack(fill="x", pady=(0, 10))

        actions_left = tk.Frame(bottom_bar, bg=COLORS["bg"])
        actions_left.pack(side="left")

        ttk.Button(
            actions_left,
            text="Créer utilisateur",
            style="Accent.TButton",
            command=lambda: self._open_modal("create"),
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            actions_left,
            text="Modifier utilisateur",
            command=self._on_edit_profile,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            actions_left,
            text="Changer mon mot de passe",
            command=lambda: self._open_modal("password"),
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            actions_left,
            text="Reset mot de passe (Admin)",
            command=self._on_reset_password,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            actions_left,
            text="Exporter PDF",
            command=self._on_export_pdf,
        ).pack(side="left")

        status_right = tk.Frame(bottom_bar, bg=COLORS["bg"])
        status_right.pack(side="right")

        self.matricule_var = tk.StringVar()
        #ttk.Entry(status_right, textvariable=self.matricule_var, width=22).pack(
            #side="left", padx=(0, 6)
        #)
        ttk.Button(
            status_right,
            text="Activer",
            command=lambda: self._change_status("ACTIF"),
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            status_right,
            text="Désactiver",
            command=lambda: self._change_status("INACTIF"),
        ).pack(side="left")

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
        label = f"{total} compte{'s' if total > 1 else ''}"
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

    @staticmethod
    def _normalize_role_value(raw_role: Any) -> str:
        if RoleUser is not None and isinstance(raw_role, RoleUser):
            return str(raw_role.name)
        text = str(raw_role or "").strip().upper()
        if "ADMIN" in text:
            return _role_name(getattr(RoleUser, "ADMINISTRATEUR", None), "ADMINISTRATEUR")
        if "BENEV" in text or "BÉNÉV" in text:
            return _role_name(getattr(RoleUser, "BENEVOLE", None), "BENEVOLE")
        return text

    @staticmethod
    def _normalize_status_value(raw_status: Any) -> str:
        if StatutUser is not None and isinstance(raw_status, StatutUser):
            return str(raw_status.value)
        text = str(raw_status or "").strip()
        upper = text.upper()
        if (
            "INACT" in upper
            or "DESACTIV" in upper
            or "DÉSACTIV" in upper
        ):
            return _status_value("INACTIF", "Désactivé")
        if "ACT" in upper:
            return _status_value("ACTIF", "Actif")
        return text

    def _reset_filters(self) -> None:
        self.search_var.set("")
        self.filter_role_var.set("Tous les rôles")
        self.filter_status_var.set("Tous les statuts")
        self._apply_filters_and_refresh()

    def _apply_filters_and_refresh(self) -> None:
        search_text = self.search_var.get().strip()
        role_filter = self._role_labels.get(self.filter_role_var.get(), "ALL")
        status_filter = self._status_labels.get(self.filter_status_var.get(), "ALL")

        self.tree.delete(*self.tree.get_children())
        self._iid_to_index.clear()
        self._visible_users = []
        self._selected_user = None

        svc = self._user_service
        if svc is None:
            self._set_count(0)
            self._set_feedback("warn", "user_service non configuré.")
            return

        try:
            if search_text and callable(getattr(svc, "search_users", None)):
                users = list(svc.search_users(search_text) or [])
            else:
                ok, raw = _call_first(
                    svc, ("list_users_detailed", "list_users", "lister")
                )
                users = list(raw or []) if ok else []

            filtered: list[dict[str, Any]] = []
            for user in users:
                if not isinstance(user, dict):
                    continue
                if (
                    role_filter != "ALL"
                    and self._normalize_role_value(user.get("role")) != role_filter
                ):
                    continue
                if (
                    status_filter != "ALL"
                    and self._normalize_status_value(user.get("statut")) != status_filter
                ):
                    continue
                filtered.append(user)

            self._visible_users = filtered
            self._set_count(len(filtered))

            for index, user in enumerate(filtered):
                iid = f"row_{index}"
                self._iid_to_index[iid] = index
                tag = "even" if index % 2 else "odd"
                created_date = _format_date_only(
                    user.get("create_at") or user.get("created_at")
                )
                status_display = self._normalize_status_value(user.get("statut")) or "—"
                self.tree.insert(
                    "",
                    "end",
                    iid=iid,
                    tags=(tag,),
                    values=(
                        str(index + 1),
                        str(user.get("matricule") or "—"),
                        str(user.get("nom") or "—"),
                        str(user.get("prenom") or "—"),
                        _format_date_only(user.get("date_naissance")),
                        str(user.get("email") or "—"),
                        str(user.get("telephone") or "—"),
                        str(user.get("image") or "—"),
                        str(user.get("role") or "—"),
                        status_display,
                        created_date,
                    ),
                )

            if filtered:
                first_iid = "row_0"
                self.tree.selection_set(first_iid)
                self._update_detail_box(filtered[0])
            else:
                self._clear_detail_box()

            self._set_feedback(
                "info",
                f"{len(filtered)} utilisateur(s) affiché(s) "
                f"(recherche: '{search_text or 'aucune'}', rôle: {role_filter}, statut: {status_filter}).",
            )
        except ApplicationException as exc:
            self._set_feedback("err", str(exc))
        except Exception as exc:
            self._set_feedback("err", str(exc))

    def _clear_detail_box(self) -> None:
        self._detail_name_var.set("Aucun utilisateur sélectionné")
        self._detail_sub_var.set(
            "Sélectionnez une ligne dans le tableau pour consulter sa fiche."
        )
        self._avatar_canvas.itemconfigure(self._avatar_text, text="—")
        self._status_canvas.itemconfigure(
            self._status_rect, fill=COLORS["surface_alt"], outline=COLORS["border"]
        )
        self._status_canvas.itemconfigure(
            self._status_text, text="—", fill=COLORS["muted"]
        )
        for var in self._detail_vars.values():
            var.set("—")

    def _update_detail_box(self, user: dict[str, Any]) -> None:
        self._selected_user = user
        matricule = str(user.get("matricule") or "—")
        nom = str(user.get("nom") or "").strip()
        prenom = str(user.get("prenom") or "").strip()
        identite = f"{prenom} {nom}".strip() or "—"
        role_raw = str(user.get("role") or "—")
        status_norm = self._normalize_status_value(user.get("statut"))
        created_date = _format_date_only(user.get("created_at") or user.get("create_at"))
        image_val = str(user.get("image") or "").strip() or "—"

        actif_val = _status_value("ACTIF", "Actif")
        desactive_val = _status_value("INACTIF", "Désactivé")

        self._detail_name_var.set(identite)
        self._detail_sub_var.set(f"{matricule}  |  {role_raw}")
        self._avatar_canvas.itemconfigure(self._avatar_text, text=_initials(nom, prenom))

        if status_norm == actif_val:
            bg_pill, fg_pill, txt_pill = COLORS["ok_bg"], COLORS["ok_fg"], actif_val
        elif status_norm == desactive_val:
            bg_pill, fg_pill, txt_pill = COLORS["err_bg"], COLORS["err_fg"], desactive_val
        else:
            bg_pill, fg_pill, txt_pill = (
                COLORS["surface_alt"],
                COLORS["muted"],
                status_norm or "—",
            )
        self._status_canvas.itemconfigure(
            self._status_rect, fill=bg_pill, outline=fg_pill
        )
        self._status_canvas.itemconfigure(
            self._status_text, text=txt_pill, fill=fg_pill
        )

        self._detail_vars["matricule"].set(matricule)
        self._detail_vars["naissance"].set(_format_date_only(user.get("date_naissance")))
        self._detail_vars["role"].set(role_raw)
        self._detail_vars["cree_le"].set(created_date)
        self._detail_vars["email"].set(str(user.get("email") or "—"))
        self._detail_vars["telephone"].set(str(user.get("telephone") or "—"))
        self._detail_vars["image"].set(image_val)

        if matricule != "—":
            self.matricule_var.set(matricule)

    def _on_tree_select(self, _event: tk.Event[tk.Misc]) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        idx = self._iid_to_index.get(sel[0])
        if idx is not None and 0 <= idx < len(self._visible_users):
            self._update_detail_box(self._visible_users[idx])

    def _open_modal(
        self, action: str, target_user: dict[str, Any] | None = None
    ) -> None:
        dlg = _UserActionDialog(
            self,
            user_service=self._user_service,
            password_service=self._password_service,
            auth_service=self._auth_service,
            session=self.session,
            action=action,
            target_user=target_user,
        )
        self.wait_window(dlg)
        if dlg.result_message:
            self._apply_filters_and_refresh()
            self._set_feedback("ok", dlg.result_message)

    def _on_edit_profile(self) -> None:
        if self._selected_user is None:
            self._set_feedback("err", "Sélectionnez d'abord un utilisateur dans la liste.")
            return
        self._open_modal("profile", target_user=self._selected_user)

    def _on_reset_password(self) -> None:
        if self._selected_user is None:
            self._set_feedback("err", "Sélectionnez d'abord un utilisateur dans la liste.")
            return
        self._open_modal("reset", target_user=self._selected_user)

    def _resolve_target_user(self, matricule: str) -> dict[str, Any] | None:
        cleaned = matricule.strip()
        if cleaned:
            target = cleaned.lower()
            for user in self._visible_users:
                if (
                    str(user.get("matricule") or "").strip().lower() == target
                    or _extract_user_id(user).lower() == target
                ):
                    return user
            svc = self._user_service
            if svc is not None:
                ok, raw = _call_first(svc, ("list_users_detailed", "list_users"))
                if ok and raw:
                    for user in raw:
                        if isinstance(user, dict) and (
                            str(user.get("matricule") or "").strip().lower() == target
                            or _extract_user_id(user).lower() == target
                        ):
                            return user
            return None
        return self._selected_user

    def _change_status(self, target_status: str) -> None:
        matricule = self.matricule_var.get().strip()
        target_user = self._resolve_target_user(matricule)
        id_user = _extract_user_id(target_user)

        if not id_user and self._selected_user is not None and not matricule:
            id_user = _extract_user_id(self._selected_user)

        svc = self._user_service
        if svc is None:
            self._set_feedback("err", "user_service indisponible.")
            return

        if not id_user:
            self._set_feedback(
                "warn",
                "Sélectionnez un utilisateur ou saisissez un matricule valide.",
            )
            return

        status_val = _status_member(target_status)
        status_label = _status_value(target_status, target_status)
        admin_id = _extract_admin_id(self.session)
        session_id = getattr(self.session, "id_session", None)
        auth_svc = self._auth_service

        try:
            if hasattr(svc, "set_user_status"):
                first_error: Exception | None = None
                try:
                    res = svc.set_user_status(
                        id_user=id_user,
                        statut=status_val,
                        admin_id=admin_id,
                        session_id=session_id,
                        auth_service=auth_svc,
                    )
                except Exception as exc:
                    first_error = exc
                    if auth_svc is None:
                        raise
                    try:
                        res = svc.set_user_status(
                            id_user=id_user,
                            statut=status_val,
                            admin_id=None,
                            session_id=None,
                            auth_service=None,
                        )
                    except Exception:
                        raise first_error from exc
            elif hasattr(svc, "set_user_status_by_matricule") and matricule:
                res = svc.set_user_status_by_matricule(
                    matricule=matricule,
                    statut=status_val,
                    admin_id=admin_id,
                    session_id=session_id,
                    auth_service=auth_svc,
                )
            else:
                self._set_feedback("err", "Action de changement de statut indisponible.")
                return

            msg = (
                res.get("message")
                if isinstance(res, dict) and res.get("message")
                else f"Statut mis à jour : {status_label}."
            )
            self._set_feedback("ok", str(msg))
            self._apply_filters_and_refresh()
        except ApplicationException as exc:
            self._set_feedback("err", str(exc))
        except Exception as exc:
            self._set_feedback("err", f"{type(exc).__name__}: {exc}")

    def _active_filter_summary(self) -> str:
        parts: list[str] = []
        query = self.search_var.get().strip()
        if query:
            parts.append(f"Recherche : {query}")
        role = self.filter_role_var.get().strip()
        if role and role != "Tous les rôles":
            parts.append(f"Rôle : {role}")
        statut = self.filter_status_var.get().strip()
        if statut and statut != "Tous les statuts":
            parts.append(f"Statut : {statut}")
        return " | ".join(parts) if parts else "Aucun filtre actif"

    def _collect_displayed_rows(self) -> tuple[list[str], list[list[str]]]:
        headers = [title for _key, title, _width in self.COLUMNS]
        rows: list[list[str]] = []

        for index, user in enumerate(self._visible_users):
            created_date = _format_date_only(
                user.get("create_at") or user.get("created_at")
            )
            status_display = self._normalize_status_value(user.get("statut")) or "—"
            rows.append(
                [
                    str(index + 1),
                    str(user.get("matricule") or "—"),
                    str(user.get("nom") or "—"),
                    str(user.get("prenom") or "—"),
                    _format_date_only(user.get("date_naissance")),
                    str(user.get("email") or "—"),
                    str(user.get("telephone") or "—"),
                    str(user.get("image") or "—"),
                    str(user.get("role") or "—"),
                    status_display,
                    created_date,
                ]
            )
        return headers, rows

    def _on_export_pdf(self) -> None:
        if not self._visible_users:
            self._set_feedback("warn", "Aucun utilisateur affiché à exporter en PDF.")
            return

        default_name = (
            f"utilisateurs_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        )
        target_path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="Enregistrer les utilisateurs en PDF",
            defaultextension=".pdf",
            initialfile=default_name,
            filetypes=[("Fichiers PDF", "*.pdf"), ("Tous les fichiers", "*.*")],
        )
        if not target_path:
            return

        headers, rows = self._collect_displayed_rows()
        ratios = (
            0.040,  # N°
            0.095,  # Matricule
            0.090,  # Nom
            0.090,  # Prénom
            0.085,  # Date naissance
            0.165,  # E-mail
            0.095,  # Téléphone
            0.080,  # Image
            0.090,  # Rôle
            0.080,  # Statut
            0.090,  # Créé le
        )
        try:
            engine = export_table_pdf(
                target_path=target_path,
                title="Liste des utilisateurs",
                footer_label="Bibliothèque - Export utilisateurs",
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
                "ok", f"PDF exporté ({engine}, {len(rows)} utilisateur(s)) : {target_path}"
            )
        except Exception as exc:
            self._set_feedback(
                "err", f"Erreur export PDF : {type(exc).__name__}: {exc}"
            )