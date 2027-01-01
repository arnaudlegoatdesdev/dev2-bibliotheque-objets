from __future__ import annotations

from collections.abc import Callable
import importlib
import tkinter as tk
from tkinter import ttk

from UI.GUI.screens.login_screen import LoginScreen
from UI.GUI.screens.main_menu_screen import MainMenuScreen
from UI.GUI.state import GuiServices, GuiSession
from UI.GUI.theme import APP_TITLE, COLORS, apply_theme

ScreenFactory = Callable[
    [tk.Misc, GuiServices, GuiSession, Callable[[str], None]],
    tk.Misc,
]

ADMIN_ONLY_ROUTES: frozenset[str] = frozenset({"utilisateurs", "sauvegardes"})
ADMIN_ROLES: frozenset[str] = frozenset(
    {"admin", "administrateur", "administrator", "superadmin", "super_admin"}
)


def _is_admin_session(session: GuiSession | None) -> bool:
    if session is None:
        return False
    role = str(getattr(session, "role", "") or "").strip().lower()
    normalized = role.replace("-", "_").replace(" ", "_")
    return normalized in ADMIN_ROLES or "admin" in normalized


class BibliothequeTkApp:
    """Application Tkinter sobre (sans emoji ni icone) branchee sur GuiServices."""

    ROUTES: tuple[tuple[str, str], ...] = (
        ("menu", "Menu principal"),
        ("membres", "Membres"),
        ("objets", "Objets"),
        ("types_objet", "Types d'objets"),
        ("categories_valeur", "Categories de valeurs"),
        ("reservations", "Reservations"),
        ("emprunts", "Emprunts"),
        ("formules", "Formules"),
        ("utilisateurs", "Utilisateurs"),
        ("sauvegardes", "Sauvegardes"),
    )

    def __init__(
        self,
        root: tk.Tk,
        services: GuiServices,
        session: GuiSession | None = None,
    ) -> None:
        self.root = root
        self.services = services
        self.session = session if session is not None else GuiSession()

        self._factories: dict[str, ScreenFactory] = {}
        self._current_route: str = "login"
        self._nav_buttons: dict[str, tk.Button] = {}

        self._shell_frame: ttk.Frame | None = None
        self._content_host: ttk.Frame | None = None
        self._current_view: tk.Misc | None = None
        self._session_label: tk.Label | None = None
        self._feedback_label: tk.Label | None = None

        self._configure_root_and_styles()
        self._register_default_screens()

        if self.session.id_session:
            self._mount_authenticated_shell("menu")
        else:
            self._mount_login_view()

    def _is_admin(self) -> bool:
        return _is_admin_session(self.session)

    def _visible_routes(self) -> tuple[tuple[str, str], ...]:
        if self._is_admin():
            return self.ROUTES
        return tuple(
            (route, label)
            for route, label in self.ROUTES
            if route not in ADMIN_ONLY_ROUTES
        )

    def _configure_root_and_styles(self) -> None:
        self.root.title(APP_TITLE)
        self.root.geometry("1180x760")
        self.root.minsize(920, 600)
        apply_theme(self.root)

    def register_screen(self, route: str, factory: ScreenFactory) -> None:
        self._factories[route] = factory

    def _register_default_screens(self) -> None:
        self._factories["menu"] = lambda parent, svc, sess, nav: MainMenuScreen(
            parent,
            services=svc,
            session=sess,
            on_navigate=nav,
            on_logout=self.logout,
        )

        optional_screens: dict[str, tuple[str, str]] = {
            "membres": ("UI.GUI.screens.membres_screen", "MembresScreen"),
            "objets": ("UI.GUI.screens.objets_screen", "ObjetsScreen"),
            "types_objet": (
                "UI.GUI.screens.types_objets_screen",
                "TypesObjetsScreen",
            ),
            "categories_valeur": (
                "UI.GUI.screens.categories_valeur_screen",
                "CategoriesValeurScreen",
            ),
            "reservations": ("UI.GUI.screens.reservations_screen", "ReservationsScreen"),
            "emprunts": ("UI.GUI.screens.emprunts_screen", "EmpruntsScreen"),
            "formules": ("UI.GUI.screens.formules_screen", "FormulesScreen"),
            "utilisateurs": (
                "UI.GUI.screens.utilisateurs_screen",
                "UtilisateursScreen",
            ),
            "sauvegardes": ("UI.GUI.screens.sauvegardes_screen", "SauvegardesScreen"),
        }
        for route, (module_name, class_name) in optional_screens.items():
            try:
                module = importlib.import_module(module_name)
                cls = getattr(module, class_name, None) or getattr(
                    module, "Screen", None
                )
                if callable(cls):
                    self._factories[route] = (
                        lambda parent, svc, sess, nav, c=cls: self._call_factory(
                            c, parent, svc, sess, nav
                        )
                    )
            except Exception:
                continue

    @staticmethod
    def _call_factory(
        cls: Callable[..., tk.Misc],
        parent: tk.Misc,
        services: GuiServices,
        session: GuiSession,
        navigate: Callable[[str], None],
    ) -> tk.Misc:
        try:
            return cls(
                parent,
                services=services,
                session=session,
                on_navigate=navigate,
            )
        except TypeError:
            return cls(parent, services=services, session=session)

    def _clear_root(self) -> None:
        for child in self.root.winfo_children():
            child.destroy()
        self._shell_frame = None
        self._content_host = None
        self._current_view = None
        self._session_label = None
        self._feedback_label = None
        self._nav_buttons.clear()

    def _mount_login_view(self) -> None:
        self._clear_root()
        self._current_route = "login"

        login_view = LoginScreen(
            self.root,
            services=self.services,
            session=self.session,
            on_success=self._on_login_success,
        )
        login_view.pack(fill="both", expand=True)
        self._current_view = login_view

    def _on_login_success(self, active_session: GuiSession) -> None:
        self.session = active_session
        self._mount_authenticated_shell("menu")

    def _mount_authenticated_shell(self, initial_route: str) -> None:
        self._clear_root()

        shell = ttk.Frame(self.root, style="App.TFrame")
        shell.pack(fill="both", expand=True)
        self._shell_frame = shell

        self._build_top_bar(shell).pack(fill="x", side="top")

        body = ttk.Frame(shell, style="App.TFrame")
        body.pack(fill="both", expand=True)

        self._build_nav_rail(body).pack(fill="y", side="left")

        right_col = ttk.Frame(body, style="App.TFrame")
        right_col.pack(fill="both", expand=True, side="left")

        self._feedback_label = tk.Label(
            right_col,
            text="",
            bg=COLORS["surface_alt"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 10),
            anchor="w",
            padx=14,
            pady=8,
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )

        content_host = ttk.Frame(right_col, style="App.TFrame")
        content_host.pack(fill="both", expand=True)
        self._content_host = content_host

        self.navigate(initial_route)

    def _build_top_bar(self, parent: tk.Misc) -> tk.Frame:
        bar = tk.Frame(
            parent,
            bg=COLORS["surface"],
            height=54,
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=20,
        )
        bar.pack_propagate(False)

        tk.Label(
            bar,
            text=APP_TITLE,
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(side="left")

        right = tk.Frame(bar, bg=COLORS["surface"])
        right.pack(side="right")

        self._session_label = tk.Label(
            right,
            text="",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 10),
        )
        self._session_label.pack(side="left", padx=(0, 14))

        ttk.Button(right, text="Deconnexion", command=self.logout).pack(side="left")
        return bar

    def _build_nav_rail(self, parent: tk.Misc) -> tk.Frame:
        rail = tk.Frame(
            parent,
            bg=COLORS["surface"],
            width=220,
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=12,
            pady=14,
        )
        rail.pack_propagate(False)

        tk.Label(
            rail,
            text="NAVIGATION",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w", pady=(0, 10))

        self._nav_buttons.clear()
        for route, label in self._visible_routes():
            item = tk.Canvas(
                rail,
                height=36,
                bg=COLORS["surface"],
                highlightthickness=0,
                bd=0,
                cursor="arrow",
            )
            item.pack(fill="x", pady=(0, 6))

            rect_id = item.create_rectangle(
                0, 0, 196, 36,
                fill=COLORS["surface"],
                outline=COLORS["border"],
                width=1,
            )
            text_id = item.create_text(
                12, 18,
                text=label,
                anchor="w",
                fill=COLORS["text"],
                font=("TkDefaultFont", 10),
            )

            def _redraw(event: tk.Event[tk.Misc], c=item, r_id=rect_id, t_id=text_id) -> None:
                w = max(event.width, 20)
                h = max(event.height, 20)
                c.coords(r_id, 1, 1, w - 1, h - 1)
                c.coords(t_id, 12, h / 2)

            item.bind("<Configure>", _redraw)
            item.bind("<Button-1>", lambda _e, r=route: self.navigate(r))

            item._rect_id = rect_id  # type: ignore[attr-defined]
            item._text_id = text_id  # type: ignore[attr-defined]
            self._nav_buttons[route] = item  # type: ignore[assignment]

        return rail

    def _refresh_nav(self) -> None:
        for route, item in self._nav_buttons.items():
            if not item.winfo_exists():
                continue
            active = route == self._current_route
            fill = COLORS["accent"] if active else COLORS["surface"]
            outline = COLORS["accent"] if active else COLORS["border"]
            fg = "#FFFFFF" if active else COLORS["text"]

            item.configure(bg=COLORS["surface"])
            rect_id = getattr(item, "_rect_id", None)
            text_id = getattr(item, "_text_id", None)
            if rect_id is not None:
                item.itemconfigure(rect_id, fill=fill, outline=outline, width=1)
            if text_id is not None:
                item.itemconfigure(text_id, fill=fg)

        if self._session_label is not None and self._session_label.winfo_exists():
            role_txt = f" ({self.session.role})" if self.session.role else ""
            self._session_label.configure(
                text=f"Session : {self.session.matricule}{role_txt}"
            )

    def navigate(self, route: str) -> None:
        if not self.session.id_session:
            self._mount_login_view()
            return

        if route in ADMIN_ONLY_ROUTES and not self._is_admin():
            if self._current_view is None or self._current_route == route:
                self._current_route = "menu"
                self._mount_authenticated_shell("menu")
            else:
                self._refresh_nav()
            self.set_feedback(
                "err",
                "Acces reserve aux administrateurs (Utilisateurs / Sauvegardes).",
            )
            return

        if self._content_host is None or not self._content_host.winfo_exists():
            self._mount_authenticated_shell(route)
            return

        self.clear_feedback()
        self._current_route = route
        if self._current_view is not None:
            try:
                self._current_view.destroy()
            except tk.TclError:
                pass
            self._current_view = None

        factory = self._factories.get(route)
        if factory is not None:
            view = factory(
                self._content_host, self.services, self.session, self.navigate
            )
        else:
            view = self._build_fallback_view(self._content_host, route)

        view.pack(fill="both", expand=True)
        self._current_view = view
        self._refresh_nav()

    def _build_fallback_view(self, parent: tk.Misc, route: str) -> tk.Frame:
        frame = tk.Frame(parent, bg=COLORS["bg"], padx=24, pady=24)
        card = tk.Frame(
            frame,
            bg=COLORS["surface"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=24,
            pady=20,
        )
        card.pack(fill="x")

        tk.Label(
            card,
            text=f"Ecran : {route}",
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 14, "bold"),
        ).pack(anchor="w")

        tk.Label(
            card,
            text="Module non encore cree dans UI/GUI/screens/.",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 10),
        ).pack(anchor="w", pady=(6, 0))
        return frame

    def set_feedback(self, level: str, message: str) -> None:
        if self._feedback_label is None or not self._feedback_label.winfo_exists():
            return
        prefix, bg, fg = {
            "ok": ("[OK]", COLORS["ok_bg"], COLORS["ok_fg"]),
            "warn": ("[WARN]", COLORS["warn_bg"], COLORS["warn_fg"]),
            "err": ("[ERR]", COLORS["err_bg"], COLORS["err_fg"]),
        }.get(level.strip().lower(), ("[INFO]", COLORS["surface_alt"], COLORS["text"]))

        self._feedback_label.configure(
            text=f"{prefix} {message}",
            bg=bg,
            fg=fg,
            highlightbackground=fg,
        )
        if not self._feedback_label.winfo_manager() and self._content_host is not None:
            self._feedback_label.pack(
                fill="x",
                padx=24,
                pady=(14, 0),
                before=self._content_host,
            )

    def clear_feedback(self) -> None:
        if self._feedback_label is None or not self._feedback_label.winfo_exists():
            return
        self._feedback_label.configure(text="")
        if self._feedback_label.winfo_manager():
            self._feedback_label.pack_forget()

    def logout(self) -> None:
        auth = getattr(self.services, "auth_service", None)
        if auth is not None and self.session.id_session:
            for name in ("deconnecter", "logout", "fermer_session"):
                fn = getattr(auth, name, None)
                if callable(fn):
                    try:
                        fn(self.session.id_session)
                    except Exception:
                        pass
                    break

        self.session = GuiSession()
        self._mount_login_view()


def run_gui_app(
    services: GuiServices,
    session: GuiSession | None = None,
) -> None:
    root = tk.Tk()
    BibliothequeTkApp(root=root, services=services, session=session)
    root.mainloop()