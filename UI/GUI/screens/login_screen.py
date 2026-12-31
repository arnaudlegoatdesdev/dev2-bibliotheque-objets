from __future__ import annotations

from collections.abc import Callable
import tkinter as tk
from tkinter import ttk
from typing import Any

from UI.GUI.state import GuiServices, GuiSession
from UI.GUI.theme import APP_TITLE, COLORS

OnLoginSuccess = Callable[[GuiSession], None]


def _extract_session(result: Any, fallback_matricule: str) -> tuple[str, str, str]:
    """Extrait (id_session, matricule, role) depuis une reponse d'AuthService."""
    if isinstance(result, dict):
        session_id = str(
            result.get("id_session")
            or result.get("session_id")
            or result.get("token")
            or ""
        ).strip()
        matricule = str(
            result.get("matricule") or result.get("username") or fallback_matricule
        ).strip()
        role = str(result.get("role") or result.get("profil") or "").strip()
        return session_id, matricule, role

    if isinstance(result, (tuple, list)) and result:
        session_id = str(result[0] or "").strip()
        matricule = str(
            result[1] if len(result) > 1 and result[1] else fallback_matricule
        ).strip()
        role = str(result[2] if len(result) > 2 and result[2] else "").strip()
        return session_id, matricule, role

    session_id = str(
        getattr(result, "id_session", None)
        or getattr(result, "session_id", None)
        or getattr(result, "token", None)
        or ""
    ).strip()
    matricule = str(
        getattr(result, "matricule", None)
        or getattr(result, "username", None)
        or fallback_matricule
    ).strip()
    role_raw = getattr(result, "role", None) or getattr(result, "profil", None) or ""
    role = str(getattr(role_raw, "value", role_raw)).strip()
    return session_id, matricule, role


def _invoke_auth(auth_service: Any, matricule: str, password: str) -> Any:
    """Appelle la methode d'authentification disponible sur auth_service."""
    if auth_service is None:
        raise RuntimeError("Service d'authentification indisponible.")

    for method_name in ("authentifier", "connexion", "login", "authenticate"):
        fn = getattr(auth_service, method_name, None)
        if not callable(fn):
            continue
        try:
            return fn(matricule, password)
        except TypeError:
            return fn(matricule=matricule, password=password)

    raise AttributeError("Aucune methode de connexion trouvee sur auth_service.")


class LoginScreen(ttk.Frame):
    """Ecran de connexion Tkinter (sans emoji ni icone)."""

    def __init__(
        self,
        parent: tk.Misc,
        services: GuiServices,
        session: GuiSession | None = None,
        on_success: OnLoginSuccess | None = None,
    ) -> None:
        super().__init__(parent)
        self.services = services
        self.session = session if session is not None else GuiSession()
        self.on_success = on_success
        self._destroyed = False

        self.bind("<Destroy>", self._on_destroy, add="+")
        self.configure(style="App.TFrame")
        self._build_ui()

    def _on_destroy(self, event: tk.Event[tk.Misc]) -> None:
        if event.widget is self:
            self._destroyed = True

    def _widget_alive(self, widget: tk.Misc | None) -> bool:
        if self._destroyed or widget is None:
            return False
        try:
            return bool(self.winfo_exists() and widget.winfo_exists())
        except tk.TclError:
            return False

    def _build_ui(self) -> None:
        container = ttk.Frame(self, style="App.TFrame")
        container.place(relx=0.5, rely=0.5, anchor="center")

        card = tk.Frame(
            container,
            bg=COLORS["surface"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=28,
            pady=28,
        )
        card.pack()

        tk.Label(
            card,
            text=APP_TITLE,
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 16, "bold"),
        ).pack(anchor="w")

        tk.Label(
            card,
            text="Connexion operateur",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 10),
        ).pack(anchor="w", pady=(2, 18))

        tk.Label(
            card,
            text="Matricule ou identifiant",
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 10),
        ).pack(anchor="w")

        self.matricule_var = tk.StringVar(value=self.session.matricule)
        matricule_entry = ttk.Entry(card, textvariable=self.matricule_var, width=38)
        matricule_entry.pack(fill="x", pady=(4, 14), ipady=4)
        matricule_entry.focus_set()

        tk.Label(
            card,
            text="Mot de passe",
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 10),
        ).pack(anchor="w")

        self.password_var = tk.StringVar(value="")
        password_entry = ttk.Entry(
            card, textvariable=self.password_var, show="*", width=38
        )
        password_entry.pack(fill="x", pady=(4, 14), ipady=4)

        self.feedback_label = tk.Label(
            card,
            text="",
            bg=COLORS["surface_alt"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 10),
            justify="left",
            wraplength=320,
            padx=10,
            pady=8,
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )

        self.submit_btn = ttk.Button(
            card,
            text="Se connecter",
            style="Accent.TButton",
            command=self._handle_submit,
        )
        self.submit_btn.pack(fill="x", pady=(4, 0), ipady=4)

        matricule_entry.bind("<Return>", lambda _e: self._handle_submit())
        password_entry.bind("<Return>", lambda _e: self._handle_submit())

    def _set_feedback(self, level: str, message: str) -> None:
        if not self._widget_alive(self.feedback_label):
            return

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
        if not self.feedback_label.winfo_manager() and self._widget_alive(self.submit_btn):
            self.feedback_label.pack(
                fill="x", pady=(0, 12), before=self.submit_btn
            )

    def _handle_submit(self) -> None:
        matricule = self.matricule_var.get().strip()
        password = self.password_var.get()

        if not matricule or not password:
            self._set_feedback("warn", "Veuillez saisir le matricule et le mot de passe.")
            return

        if self._widget_alive(self.submit_btn):
            self.submit_btn.configure(state="disabled")
        self.update_idletasks()

        logged_in = False
        try:
            raw_result = _invoke_auth(self.services.auth_service, matricule, password)
            session_id, resolved_matricule, role = _extract_session(
                raw_result,
                fallback_matricule=matricule,
            )
            if not session_id:
                self._set_feedback(
                    "err", "Authentification refusee : identifiant de session absent."
                )
                return

            self.session.id_session = session_id
            self.session.matricule = resolved_matricule or matricule
            self.session.role = role
            self.password_var.set("")
            self._set_feedback("ok", f"Session ouverte pour {self.session.matricule}.")
            logged_in = True

            if callable(self.on_success):
                self.on_success(self.session)
        except Exception as exc:
            msg = getattr(exc, "message", None) or str(exc) or "Echec de connexion."
            self._set_feedback("err", msg)
        finally:
            if not logged_in and self._widget_alive(self.submit_btn):
                self.submit_btn.configure(state="normal")