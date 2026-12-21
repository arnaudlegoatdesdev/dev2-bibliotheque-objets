from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

import flet as ft


@dataclass(frozen=True)
class DashboardModuleItem:
    key: str
    title: str
    description: str
    domain: str
    actors: str
    icon: Any
    admin_only: bool = False


class DashboardView:
    """Tableau de bord bureau Flet 1.1.4 — Modules F-01 à F-09 (Bleu Cobalt & Ardoise froide)."""

    PRIMARY_BLUE = "#1D4ED8"
    DEEP_BLUE = "#1E40AF"
    SOFT_BLUE_BG = "#EFF6FF"
    SOFT_BLUE_BORDER = "#BFDBFE"

    BG_WORKSPACE = "#F1F5F9"
    SURFACE_WHITE = "#FFFFFF"
    BORDER_SLATE = "#CBD5E1"
    TEXT_SLATE_DARK = "#0F172A"
    TEXT_SLATE_BODY = "#1E293B"
    TEXT_SLATE_MUTED = "#475569"

    def __init__(
        self,
        app: Any = None,
        on_navigate: Callable[[str], None] | None = None,
        on_logout: Callable[[], None] | None = None,
        session: dict[str, Any] | None = None,
        page: ft.Page | None = None,
        **kwargs: Any,
    ) -> None:
        if app is None and page is not None:
            app = page
        if isinstance(app, ft.Page) and page is None:
            page = app

        self.app: Any = app
        self.page: ft.Page | None = page or getattr(app, "page", None)

        resolved_nav = (
            on_navigate
            or kwargs.get("on_select_module")
            or getattr(app, "navigate", None)
        )
        self.on_navigate: Callable[[str], None] = (
            resolved_nav if callable(resolved_nav) else (lambda _: None)
        )

        resolved_logout = on_logout or getattr(app, "logout", None)
        self.on_logout: Callable[[], None] = (
            resolved_logout if callable(resolved_logout) else (lambda: None)
        )

        if isinstance(session, dict):
            self.session: dict[str, Any] = session
        elif isinstance(getattr(app, "session", None), dict):
            self.session = app.session
        else:
            self.session = {}

        self._selected_nav_key = "dashboard"
        self._items = self._build_catalog()
        self._build_controls()

    @staticmethod
    def _resolve_icon(*candidates: str) -> Any:
        for name in candidates:
            if hasattr(ft.Icons, name):
                return getattr(ft.Icons, name)
        return ft.Icons.EXTENSION_OUTLINED

    def _build_catalog(self) -> list[DashboardModuleItem]:
        """Modules F-01 à F-09 uniquement."""
        return [
            DashboardModuleItem(
                key="membres",
                title="Gérer les membres",
                description="Créer, consulter et mettre à jour les membres.",
                domain="Membres & Abonnements",
                actors="Bénévole",
                icon=self._resolve_icon("PEOPLE_ALT_OUTLINED", "GROUP_OUTLINED"),
            ),
            DashboardModuleItem(
                key="utilisateurs",
                title="Gérer les comptes utilisateurs",
                description="Administrer les comptes, rôles et accès.",
                domain="Administration",
                actors="Administrateur",
                icon=self._resolve_icon("ADMIN_PANEL_SETTINGS_OUTLINED", "MANAGE_ACCOUNTS_OUTLINED"),
                admin_only=True,
            ),
            DashboardModuleItem(
                key="catalogue_objets",
                title="Gérer le catalogue des objets",
                description="Référencer et suivre l'inventaire des objets.",
                domain="Catalogue, Réservations & Emprunts",
                actors="Bénévole, Système",
                icon=self._resolve_icon("INVENTORY_2_OUTLINED", "INVENTORY_2"),
            ),
            DashboardModuleItem(
                key="types_objets",
                title="Gérer les types d'objets",
                description="Organiser les catégories et types d'objets.",
                domain="Catalogue, Réservations & Emprunts",
                actors="Bénévole",
                icon=self._resolve_icon("CATEGORY_OUTLINED", "CATEGORY"),
            ),
            DashboardModuleItem(
                key="formules",
                title="Gérer les formules d'abonnement",
                description="Définir les formules, tarifs et durées.",
                domain="Membres & Abonnements",
                actors="Bénévole",
                icon=self._resolve_icon("SELL_OUTLINED", "PRICE_CHANGE_OUTLINED"),
            ),
            DashboardModuleItem(
                key="abonnements",
                title="Gérer les abonnements des membres",
                description="Souscrire, renouveler ou résilier un abonnement.",
                domain="Membres & Abonnements",
                actors="Bénévole",
                icon=self._resolve_icon("CARD_MEMBERSHIP", "BADGE_OUTLINED"),
            ),
            DashboardModuleItem(
                key="reservations",
                title="Gérer les réservations d'objets",
                description="Enregistrer et suivre les réservations.",
                domain="Catalogue, Réservations & Emprunts",
                actors="Bénévole",
                icon=self._resolve_icon("BOOKMARK_OUTLINED", "EVENT_AVAILABLE_OUTLINED"),
            ),
            DashboardModuleItem(
                key="emprunts_retours",
                title="Gérer les emprunts et les retours",
                description="Gérer la sortie et le retour des objets.",
                domain="Catalogue, Réservations & Emprunts",
                actors="Bénévole",
                icon=self._resolve_icon("SWAP_HORIZ", "SYNC_ALT"),
            ),
            DashboardModuleItem(
                key="sauvegarde_restauration",
                title="Sauvegardes et restauration des données",
                description="Sauvegarder et restaurer les données système.",
                domain="Administration",
                actors="Administrateur, Système",
                icon=self._resolve_icon("BACKUP_OUTLINED", "RESTORE_OUTLINED"),
                admin_only=True,
            ),
        ]

    def _extract_user_summary(self) -> tuple[str, str, bool]:
        raw_user = self.session.get("user")
        prenom = ""
        nom = ""
        role = ""
        email = ""

        if isinstance(raw_user, dict):
            prenom = str(raw_user.get("prenom") or "").strip()
            nom = str(raw_user.get("nom") or "").strip()
            r_val = raw_user.get("role")
            role = str(r_val.value if hasattr(r_val, "value") else (r_val or "")).strip()
            email = str(raw_user.get("email") or "").strip()
        elif raw_user is not None:
            prenom = str(getattr(raw_user, "prenom", "") or "").strip()
            nom = str(getattr(raw_user, "nom", "") or "").strip()
            r_val = getattr(raw_user, "role", None)
            role = str(r_val.value if hasattr(r_val, "value") else (r_val or "")).strip()
            email = str(getattr(raw_user, "email", "") or "").strip()

        if not role:
            s_role = self.session.get("role")
            role = str(s_role.value if hasattr(s_role, "value") else (s_role or "")).strip()

        display_name = f"{prenom} {nom}".strip() or email or "Session active"
        display_role = role or "Bénévole"
        is_admin = display_role.casefold() in {"administrateur", "admin"}
        return display_name, display_role, is_admin

    def _visible_items(self) -> list[DashboardModuleItem]:
        _, _, is_admin = self._extract_user_summary()
        return [item for item in self._items if not item.admin_only or is_admin]

    def _open_module(self, module_key: str) -> None:
        self._selected_nav_key = module_key
        if hasattr(self, "drawer_container"):
            self.drawer_container.content = self._build_drawer_content()
            if self.page is not None:
                self.page.update()
        self.on_navigate(module_key)

    def _build_controls(self) -> None:
        self.cards_column = ft.Column(spacing=14)
        self._refresh_grid()

    def _module_card(self, item: DashboardModuleItem) -> ft.Container:
        """Carte compacte sans code F-xx ni badge de priorité."""
        return ft.Container(
            expand=True,
            padding=13,
            border_radius=8,
            bgcolor=self.SURFACE_WHITE,
            border=ft.Border.all(1, self.BORDER_SLATE),
            on_click=lambda _, k=item.key: self._open_module(k),
            content=ft.Column(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                spacing=8,
                controls=[
                    ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Container(
                                width=30,
                                height=30,
                                border_radius=6,
                                bgcolor=self.SOFT_BLUE_BG,
                                border=ft.Border.all(1, self.SOFT_BLUE_BORDER),
                                alignment=ft.Alignment.CENTER,
                                content=ft.Icon(
                                    item.icon,
                                    color=self.PRIMARY_BLUE,
                                    size=17,
                                ),
                            ),
                            ft.Text(
                                item.title,
                                size=13,
                                weight=ft.FontWeight.BOLD,
                                color=self.TEXT_SLATE_DARK,
                                expand=True,
                            ),
                        ],
                    ),
                    ft.Text(
                        item.description,
                        size=11,
                        color=self.TEXT_SLATE_MUTED,
                    ),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Text(
                                item.actors,
                                size=10,
                                weight=ft.FontWeight.W_500,
                                color=self.TEXT_SLATE_BODY,
                            ),
                            ft.Button(
                                content="Ouvrir",
                                icon=ft.Icons.ARROW_FORWARD,
                                height=28,
                                bgcolor=self.PRIMARY_BLUE,
                                color=self.SURFACE_WHITE,
                                on_click=lambda _, k=item.key: self._open_module(k),
                            ),
                        ],
                    ),
                ],
            ),
        )

    def _refresh_grid(self) -> None:
        """Grille compacte à 3 colonnes par ligne."""
        visible = self._visible_items()
        grouped: dict[str, list[DashboardModuleItem]] = {}
        for item in visible:
            grouped.setdefault(item.domain, []).append(item)

        sections: list[ft.Control] = []
        cols_per_row = 3

        for domain_name, domain_items in grouped.items():
            rows: list[ft.Control] = []
            for idx in range(0, len(domain_items), cols_per_row):
                pair = domain_items[idx : idx + cols_per_row]
                row_controls: list[ft.Control] = [
                    self._module_card(mod) for mod in pair
                ]
                while len(row_controls) < cols_per_row:
                    row_controls.append(ft.Container(expand=True))
                rows.append(
                    ft.Row(
                        spacing=10,
                        controls=row_controls,
                    )
                )

            sections.append(
                ft.Column(
                    spacing=8,
                    controls=[
                        ft.Text(
                            domain_name,
                            size=14,
                            weight=ft.FontWeight.BOLD,
                            color=self.TEXT_SLATE_DARK,
                        ),
                        *rows,
                    ],
                )
            )

        self.cards_column.controls = sections

    def _drawer_button(
        self,
        key: str,
        label: str,
        icon: Any,
        on_click: Callable[[Any], None],
    ) -> ft.Container:
        """Bouton de drawer sans bordure ni flèche, avec couleur active à la sélection."""
        is_selected = self._selected_nav_key == key
        return ft.Container(
            padding=ft.Padding.symmetric(horizontal=12, vertical=9),
            border_radius=6,
            bgcolor=self.SOFT_BLUE_BG if is_selected else self.SURFACE_WHITE,
            on_click=on_click,
            content=ft.Row(
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(
                        icon,
                        color=self.PRIMARY_BLUE if is_selected else self.TEXT_SLATE_MUTED,
                        size=18,
                    ),
                    ft.Text(
                        label,
                        size=12,
                        weight=ft.FontWeight.BOLD if is_selected else ft.FontWeight.W_500,
                        color=self.PRIMARY_BLUE if is_selected else self.TEXT_SLATE_DARK,
                        expand=True,
                    ),
                ],
            ),
        )

    def _build_drawer_content(self) -> ft.Column:
        visible = self._visible_items()

        home_btn = self._drawer_button(
            key="dashboard",
            label="Menu principal",
            icon=self._resolve_icon("DASHBOARD_OUTLINED", "SPACE_DASHBOARD_OUTLINED"),
            on_click=lambda _: self._open_module("dashboard"),
        )

        module_buttons: list[ft.Control] = [
            self._drawer_button(
                key=item.key,
                label=item.title,
                icon=item.icon,
                on_click=lambda _, k=item.key: self._open_module(k),
            )
            for item in visible
        ]

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=6,
            controls=[
                ft.Row(
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Container(
                            width=32,
                            height=32,
                            border_radius=6,
                            bgcolor=self.PRIMARY_BLUE,
                            alignment=ft.Alignment.CENTER,
                            content=ft.Icon(
                                self._resolve_icon("INVENTORY_2_OUTLINED", "INVENTORY_2"),
                                color=self.SURFACE_WHITE,
                                size=18,
                            ),
                        ),
                        ft.Text(
                            "Navigation",
                            size=15,
                            weight=ft.FontWeight.BOLD,
                            color=self.TEXT_SLATE_DARK,
                        ),
                    ],
                ),
                ft.Divider(height=8, color=self.BORDER_SLATE),
                home_btn,
                ft.Divider(height=6, color=self.BORDER_SLATE),
                *module_buttons,
            ],
        )

    def _build_drawer(self) -> ft.Container:
        """Drawer latéral où chaque bouton ouvre directement un module ou le menu principal."""
        self.drawer_container = ft.Container(
            width=255,
            bgcolor=self.SURFACE_WHITE,
            padding=ft.Padding.symmetric(horizontal=12, vertical=14),
            content=self._build_drawer_content(),
        )
        return self.drawer_container

    def build(self) -> ft.Control:
        user_name, user_role, _ = self._extract_user_summary()

        header = ft.Container(
            padding=ft.Padding.symmetric(horizontal=18, vertical=14),
            border_radius=8,
            bgcolor=self.SURFACE_WHITE,
            border=ft.Border.all(1, self.BORDER_SLATE),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Column(
                        spacing=2,
                        controls=[
                            ft.Text(
                                "Bibliothèque d'objets Tableau de bord",
                                size=19,
                                weight=ft.FontWeight.BOLD,
                                color=self.TEXT_SLATE_DARK,
                            ),
                            ft.Text(
                                f"Utilisateur : {user_name}  •  Rôle : {user_role}",
                                size=12,
                                color=self.TEXT_SLATE_MUTED,
                            ),
                        ],
                    ),
                    ft.OutlinedButton(
                        content="Déconnexion",
                        icon=ft.Icons.LOGOUT,
                        style=ft.ButtonStyle(
                            color=self.DEEP_BLUE,
                            side=ft.BorderSide(1, self.SOFT_BLUE_BORDER),
                        ),
                        on_click=lambda _: self.on_logout(),
                    ),
                ],
            ),
        )

        workspace = ft.Container(
            expand=True,
            bgcolor=self.BG_WORKSPACE,
            padding=ft.Padding.symmetric(horizontal=20, vertical=16),
            content=ft.Column(
                expand=True,
                scroll=ft.ScrollMode.AUTO,
                spacing=14,
                controls=[
                    header,
                    self.cards_column,
                ],
            ),
        )

        return ft.Row(
            expand=True,
            spacing=0,
            controls=[
                self._build_drawer(),
                ft.VerticalDivider(width=1, color=self.BORDER_SLATE),
                workspace,
            ],
        )