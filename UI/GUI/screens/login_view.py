from __future__ import annotations

from typing import Any, Callable

import flet as ft


def normalize_session(raw_session: Any) -> dict[str, Any]:
    """Convertit une session dict ou objet en structure uniforme."""
    if not raw_session:
        return {}
    if isinstance(raw_session, dict):
        session_id = raw_session.get("session_id") or raw_session.get("id") or ""
        user_raw = raw_session.get("user")
        if isinstance(user_raw, dict):
            user_dict = dict(user_raw)
        elif user_raw is not None:
            user_dict = {
                "matricule": getattr(user_raw, "matricule", ""),
                "nom": getattr(user_raw, "nom", ""),
                "prenom": getattr(user_raw, "prenom", ""),
                "email": getattr(user_raw, "email", ""),
                "role": getattr(user_raw, "role", ""),
                "statut": getattr(user_raw, "statut", ""),
            }
        else:
            user_dict = {}
        return {
            "session_id": str(session_id).strip(),
            "user": user_dict,
        }

    session_id = getattr(raw_session, "session_id", "") or getattr(raw_session, "id", "")
    user_raw = getattr(raw_session, "user", None)
    user_dict = (
        user_raw
        if isinstance(user_raw, dict)
        else {
            "matricule": getattr(user_raw, "matricule", ""),
            "nom": getattr(user_raw, "nom", ""),
            "prenom": getattr(user_raw, "prenom", ""),
            "email": getattr(user_raw, "email", ""),
            "role": getattr(user_raw, "role", ""),
            "statut": getattr(user_raw, "statut", ""),
        }
    )
    return {
        "session_id": str(session_id).strip(),
        "user": user_dict,
    }


class LoginView:
    """Écran de connexion bureau (Split-Screen pleine hauteur) — palette Bleu Cobalt & Ardoise."""

    def __init__(
        self,
        app: Any,
        on_login_success: Callable[[dict[str, Any]], None],
        page: ft.Page | None = None,
        **kwargs: Any,
    ) -> None:
        self.app = app
        self.page = page or getattr(app, "page", None)
        self.on_login_success = on_login_success

        self.email_field = ft.TextField(
            hint_text="Saisissez votre adresse e-mail ",
            autofocus=True,
            width=460,
            height=48,
            bgcolor="#FFFFFF",
            border_color="#CBD5E1",
            focused_border_color="#1D4ED8",
            border_radius=6,
            color="#0F172A",
            prefix_icon=ft.Icons.ALTERNATE_EMAIL,
        )
        self.password_field = ft.TextField(
            hint_text="Saisissez votre mot de passe",
            password=True,
            can_reveal_password=True,
            width=460,
            height=48,
            bgcolor="#FFFFFF",
            border_color="#CBD5E1",
            focused_border_color="#1D4ED8",
            border_radius=6,
            color="#0F172A",
            prefix_icon=ft.Icons.LOCK_OUTLINE,
        )
        self.error_banner = ft.Container(
            visible=False,
            width=460,
            padding=12,
            border_radius=6,
            bgcolor="#FEF2F2",
            border=ft.Border.all(1, "#FECACA"),
            content=ft.Row(
                spacing=10,
                controls=[
                    ft.Icon(ft.Icons.ERROR_OUTLINE, color="#B91C1C", size=18),
                    ft.Text(
                        "",
                        color="#B91C1C",
                        size=13,
                        expand=True,
                    ),
                ],
            ),
        )
        self.submit_btn = ft.Button(
            content="Ouvrir la session",
            icon=ft.Icons.LOGIN,
            width=240,
            height=46,
            bgcolor="#1D4ED8",
            color="#FFFFFF",
        )

    def _set_error(self, message: str) -> None:
        text_ctrl = self.error_banner.content.controls[1]  # type: ignore[union-attr]
        if message:
            text_ctrl.value = message
            self.error_banner.visible = True
        else:
            text_ctrl.value = ""
            self.error_banner.visible = False
        target_page = self.page or getattr(self.app, "page", None)
        if target_page is not None:
            target_page.update()

    def _handle_submit(self, _: Any = None) -> None:
        email = (self.email_field.value or "").strip()
        password = self.password_field.value or ""

        if not email or not password:
            self._set_error("Veuillez saisir votre adresse e-mail et votre mot de passe.")
            return

        auth_service = getattr(getattr(self.app, "services", None), "auth_service", None)
        if auth_service is None:
            auth_service = getattr(self.app, "auth_service", None)

        if auth_service is None or not callable(getattr(auth_service, "login", None)):
            self._set_error("Service d'authentification indisponible.")
            return

        try:
            raw_session = auth_service.login(email, password)
            session = normalize_session(raw_session)
            if not session.get("session_id") and not session.get("user"):
                self._set_error("Identifiants incorrects ou compte inactif.")
                return

            self.password_field.value = ""
            self._set_error("")
            self.on_login_success(session)
        except Exception as exc:
            import logging
            logging.getLogger(__name__).exception("Erreur lors de la connexion pour %s", email)
            detail = str(exc).strip()
            if detail == "DATABASE_OUTLINED" or "OUTLINED" in detail:
                self._set_error(
                    "Erreur d'accès aux données d'authentification. Vérifiez les logs applicatifs."
                )
            else:
                self._set_error(f"Authentification refusée : {detail or 'identifiants invalides.'}")

    def _build_left_panel(self) -> ft.Container:
        """Panneau latéral Bleu Cobalt & Océan avec couleurs pleines."""
        feature_items = [
            (ft.Icons.INVENTORY_2_OUTLINED, "Gestion des objets, suivi des emprunts et des retours"),
            (ft.Icons.PEOPLE_ALT_OUTLINED, "Gestion des membres et suivi des abonnements"),
            (ft.Icons.ADMIN_PANEL_SETTINGS_OUTLINED, "Contrôle des accès et sessions utilisateurs"),
        ]

        return ft.Container(
            expand=4,
            gradient=ft.LinearGradient(
                begin=ft.Alignment.TOP_LEFT,
                end=ft.Alignment.BOTTOM_RIGHT,
                colors=["#1E40AF", "#0369A1"],
            ),
            padding=ft.Padding.symmetric(horizontal=48, vertical=44),
            content=ft.Column(
                expand=True,
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Row(
                        spacing=12,
                        controls=[
                            ft.Container(
                                width=42,
                                height=42,
                                border_radius=8,
                                bgcolor="#2563EB",
                                border=ft.Border.all(1, "#60A5FA"),
                                alignment=ft.Alignment.CENTER,
                                content=ft.Icon(
                                    ft.Icons.INVENTORY_2_OUTLINED,
                                    color="#FFFFFF",
                                    size=24,
                                ),
                            ),
                            ft.Text(
                                "BIBLIOTHÈQUE D'OBJETS",
                                size=14,
                                weight=ft.FontWeight.W_700,
                                color="#E0F2FE",
                            ),
                        ],
                    ),
                    ft.Column(
                        spacing=20,
                        controls=[
                            ft.Text(
                                "Poste de Gestion\n& Administration",
                                size=34,
                                weight=ft.FontWeight.BOLD,
                                color="#FFFFFF",
                            ),
                            ft.Text(
                                "Environnement interne réservé aux bénévoles et administrateurs habilités.",
                                size=15,
                                color="#E2E8F0",
                            ),
                            ft.Divider(height=20, color="#38BDF8"),
                            ft.Column(
                                spacing=14,
                                controls=[
                                    ft.Row(
                                        spacing=12,
                                        controls=[
                                            ft.Icon(icon, color="#7DD3FC", size=20),
                                            ft.Text(label, color="#F8FAFC", size=14),
                                        ],
                                    )
                                    for icon, label in feature_items
                                ],
                            ),
                        ],
                    ),
                    ft.Container(
                        padding=14,
                        border_radius=8,
                        bgcolor="#1E3A8A",
                        border=ft.Border.all(1, "#38BDF8"),
                        content=ft.Row(
                            spacing=10,
                            controls=[
                                ft.Icon(ft.Icons.DESKTOP_MAC_OUTLINED, color="#7DD3FC", size=18),
                                ft.Text(
                                    "Mode poste fixe verrouillé  •  Base locale active",
                                    size=12,
                                    color="#F1F5F9",
                                ),
                            ],
                        ),
                    ),
                ],
            ),
        )

    def _build_right_panel(self) -> ft.Container:
        """Espace de connexion bureau gris-bleu froid (#F1F5F9)."""
        self.email_field.on_submit = self._handle_submit
        self.password_field.on_submit = self._handle_submit
        self.submit_btn.on_click = self._handle_submit

        top_bar = ft.Row(
            alignment=ft.MainAxisAlignment.END,
            controls=[
                ft.OutlinedButton(
                    content="Quitter le poste",
                    icon=ft.Icons.POWER_SETTINGS_NEW,
                    style=ft.ButtonStyle(
                        color="#1E40AF",
                        side=ft.BorderSide(1, "#93C5FD"),
                    ),
                    on_click=lambda _: self.app.quit_application(),
                ),
            ],
        )

        form_block = ft.Column(
            width=460,
            spacing=18,
            horizontal_alignment=ft.CrossAxisAlignment.START,
            controls=[
                ft.Text(
                    "Authentification",
                    size=28,
                    weight=ft.FontWeight.BOLD,
                    color="#0F172A",
                ),
                ft.Text(
                    "Connectez-vous avec votre compte professionnel pour accéder aux modules de gestion.",
                    size=14,
                    color="#475569",
                ),
                ft.Divider(height=12, color="#CBD5E1"),
                ft.Column(
                    spacing=6,
                    controls=[
                        ft.Text(
                            "Identifiant (adresse e-mail)",
                            size=13,
                            weight=ft.FontWeight.W_600,
                            color="#1E293B",
                        ),
                        self.email_field,
                    ],
                ),
                ft.Column(
                    spacing=6,
                    controls=[
                        ft.Text(
                            "Mot de passe",
                            size=13,
                            weight=ft.FontWeight.W_600,
                            color="#1E293B",
                        ),
                        self.password_field,
                    ],
                ),
                self.error_banner,
                ft.Row(
                    spacing=12,
                    controls=[
                        self.submit_btn,
                        ft.OutlinedButton(
                            content="Effacer",
                            height=46,
                            style=ft.ButtonStyle(
                                color="#334155",
                                side=ft.BorderSide(1, "#CBD5E1"),
                            ),
                            on_click=lambda _: self._clear_fields(),
                        ),
                    ],
                ),
            ],
        )

        footer = ft.Text(
            "Système de gestion interne • Accès journalisé",
            size=12,
            color="#64748B",
        )

        return ft.Container(
            expand=6,
            bgcolor="#F1F5F9",
            padding=ft.Padding.symmetric(horizontal=56, vertical=32),
            content=ft.Column(
                expand=True,
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                horizontal_alignment=ft.CrossAxisAlignment.START,
                controls=[
                    top_bar,
                    ft.Container(
                        alignment=ft.Alignment.CENTER_LEFT,
                        content=form_block,
                    ),
                    footer,
                ],
            ),
        )

    def _clear_fields(self) -> None:
        self.email_field.value = ""
        self.password_field.value = ""
        self._set_error("")

    def build(self) -> ft.Control:
        return ft.Row(
            expand=True,
            spacing=0,
            controls=[
                self._build_left_panel(),
                self._build_right_panel(),
            ],
        )