from __future__ import annotations

from typing import Any

import flet as ft

from UI.GUI.screens.dashboard_view import DashboardView
from UI.GUI.screens.login_view import LoginView


class LibraryDesktopApp:
    """Application bureau Flet 1.1.4 — Login, Tableau de bord et gestion de session."""

    PRIMARY_BLUE = "#1D4ED8"
    DEEP_BLUE = "#1E40AF"
    BG_WORKSPACE = "#F1F5F9"
    SURFACE_WHITE = "#FFFFFF"
    BORDER_SLATE = "#CBD5E1"
    TEXT_SLATE_DARK = "#0F172A"
    TEXT_SLATE_MUTED = "#475569"

    def __init__(
        self,
        page: ft.Page,
        auth_service: Any = None,
        services: Any = None,
    ) -> None:
        self.page: ft.Page = page
        self.services: Any = services
        self.auth_service: Any = (
            auth_service
            or getattr(services, "auth_service", None)
            or self._resolve_default_auth_service()
        )
        self.session: dict[str, Any] = {}

        self._configure_page()
        self._mount_login(clear_existing_session=True)

    def _resolve_default_auth_service(self) -> Any:
        try:
            from Services.auth_service import AuthService  # type: ignore

            return AuthService()
        except Exception:
            return None

    def _configure_page(self) -> None:
        self.page.title = "Bibliothèque d'objets — Connexion"
        self.page.theme_mode = ft.ThemeMode.LIGHT
        self.page.bgcolor = self.BG_WORKSPACE
        self.page.padding = 0
        self.page.theme = ft.Theme(
            color_scheme_seed=self.PRIMARY_BLUE,
            use_material3=True,
        )

    def set_session(self, session_data: dict[str, Any]) -> None:
        self.session = dict(session_data) if isinstance(session_data, dict) else {}

    def clear_session(self) -> None:
        self.session = {}
        page_session = getattr(self.page, "session", None)
        if page_session is not None and callable(getattr(page_session, "clear", None)):
            try:
                page_session.clear()
            except Exception:
                pass

    def _show_snackbar(self, message: str, icon: Any = ft.Icons.CHECK_CIRCLE_OUTLINE) -> None:
        snack = ft.SnackBar(
            bgcolor=self.SURFACE_WHITE,
            content=ft.Row(
                spacing=10,
                controls=[
                    ft.Icon(
                        icon,
                        color=self.PRIMARY_BLUE,
                        size=18,
                    ),
                    ft.Text(
                        message,
                        size=13,
                        color=self.TEXT_SLATE_DARK,
                    ),
                ],
            ),
        )
        self.page.overlay.append(snack)
        snack.open = True

    def _handle_navigate(self, target_key: str) -> None:
        """Point d'entrée unique pour ouvrir un module (F-01 à F-14) depuis le Dashboard."""
        if not target_key or target_key == "dashboard":
            self._mount_dashboard()
            return

        self._show_snackbar(
            f"Module « {target_key} » sélectionné — prêt à être branché.",
            icon=ft.Icons.INFO_OUTLINE,
        )
        self.page.update()

    def _call_service_logout(self) -> None:
        service = self.auth_service or getattr(self.services, "auth_service", None)
        if service is None:
            return

        for method_name in ("logout", "sign_out", "close_session"):
            method = getattr(service, method_name, None)
            if not callable(method):
                continue
            try:
                session_id = self.session.get("session_id")
                if session_id:
                    method(session_id)
                else:
                    method()
                return
            except TypeError:
                try:
                    method()
                    return
                except Exception:
                    pass
            except Exception:
                pass

    def logout(self) -> None:
        """Ferme la session active et revient à l'écran de connexion."""
        self._call_service_logout()
        self._mount_login(clear_existing_session=True)
        self._show_snackbar(
            "Session fermée. Vous êtes déconnecté.",
            icon=ft.Icons.LOGOUT,
        )
        self.page.update()

    def quit_application(self) -> None:
        """Ferme proprement la fenêtre ou quitte l'application."""
        self._call_service_logout()
        self.clear_session()
        window = getattr(self.page, "window", None)
        if window is not None and callable(getattr(window, "close", None)):
            try:
                window.close()
                return
            except Exception:
                pass
        try:
            self.page.window.destroy()  # type: ignore[attr-defined]
        except Exception:
            pass

    def _mount_dashboard(self) -> None:
        self.page.title = "Bibliothèque d'objets Tableau de bord"
        dashboard = DashboardView(
            app=self,
            page=self.page,
            session=self.session,
            on_navigate=self._handle_navigate,
            on_logout=self.logout,
        )
        self.page.controls.clear()
        self.page.add(dashboard.build())
        self.page.update()

    def _on_login_success(self, session_data: dict[str, Any]) -> None:
        self.set_session(session_data)
        self._mount_dashboard()

        user = self.session.get("user")
        label = ""
        if isinstance(user, dict):
            prenom = str(user.get("prenom") or "").strip()
            nom = str(user.get("nom") or "").strip()
            label = f"{prenom} {nom}".strip() or str(user.get("email") or "").strip()

        message = (
            f"Bienvenue, {label}."
            if label
            else "Session ouverte avec succès."
        )
        self._show_snackbar(message, icon=ft.Icons.CHECK_CIRCLE_OUTLINE)
        self.page.update()

    def _mount_login(self, clear_existing_session: bool = True) -> None:
        if clear_existing_session:
            self.clear_session()
        self.page.title = "Bibliothèque d'objets — Connexion"
        login_screen = LoginView(
            app=self,
            page=self.page,
            on_login_success=self._on_login_success,
        )
        self.page.controls.clear()
        self.page.add(login_screen.build())
        self.page.update()


def main(page: ft.Page) -> None:
    LibraryDesktopApp(page=page)


if __name__ == "__main__":
    ft.run(main)