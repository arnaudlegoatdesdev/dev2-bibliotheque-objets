from __future__ import annotations

from collections.abc import Callable
import tkinter as tk
from tkinter import ttk
from typing import Any

from UI.GUI.state import GuiServices, GuiSession
from UI.GUI.theme import COLORS

OnNavigate = Callable[[str], None]
OnLogout = Callable[[], None]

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


def _get_snapshot(services: GuiServices) -> Any:
    """Recupere un StatistiquesSnapshot via StatistiquesService.calculer()."""
    stats_service = getattr(services, "statistiques_service", None)
    if stats_service is None:
        return None

    calculer = getattr(stats_service, "calculer", None)
    if callable(calculer):
        try:
            return calculer()
        except TypeError:
            try:
                return calculer(top_limit=5)
            except Exception:
                return None
        except Exception:
            return None
    return None


def _count_disponibles(objets_par_statut: dict[str, int]) -> int:
    total = 0
    for statut, count in objets_par_statut.items():
        normalized = statut.strip().lower()
        if "dispon" in normalized or normalized in {"libre", "ok", "actif"}:
            total += int(count)
    return total


class MainMenuScreen(ttk.Frame):
    """Menu principal Tkinter (ttk) aere sur une seule page sans defilement."""

    MODULES: tuple[tuple[str, str], ...] = (
        ("Membres", "membres"),
        ("Objets", "objets"),
        ("Types d'objets", "types_objet"),
        ("Categories de valeurs", "categories_valeur"),
        ("Reservations", "reservations"),
        ("Emprunts", "emprunts"),
        ("Formules", "formules"),
        ("Utilisateurs", "utilisateurs"),
        ("Sauvegardes", "sauvegardes"),
    )

    def __init__(
        self,
        parent: tk.Misc,
        services: GuiServices,
        session: GuiSession | None = None,
        on_navigate: OnNavigate | None = None,
        on_logout: OnLogout | None = None,
    ) -> None:
        super().__init__(parent, style="App.TFrame")
        self.services = services
        self.session = session if session is not None else GuiSession()
        self.on_navigate = on_navigate
        self.on_logout = on_logout

        self._kpi_value_labels: dict[str, tk.Label] = {}
        self._kpi_sub_labels: dict[str, tk.Label] = {}
        self._ratio_bars: dict[str, tuple[tk.Frame, tk.Frame, tk.Label]] = {}
        self._detail_labels: dict[str, tk.Label] = {}
        self._access_notice_var = tk.StringVar(value="")

        self._build_ui()
        self.refresh()

    def _visible_modules(self) -> tuple[tuple[str, str], ...]:
        if _is_admin_session(self.session):
            return self.MODULES
        return tuple(
            (label, route)
            for label, route in self.MODULES
            if route not in ADMIN_ONLY_ROUTES
        )

    def _build_ui(self) -> None:
        content = tk.Frame(self, bg=COLORS["bg"], padx=24, pady=20)
        content.pack(fill="both", expand=True)

        # En-tete
        header = tk.Frame(content, bg=COLORS["bg"])
        header.pack(fill="x", pady=(0, 16))

        left = tk.Frame(header, bg=COLORS["bg"])
        left.pack(side="left")

        tk.Label(
            left,
            text="Menu principal",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 20, "bold"),
        ).pack(anchor="w")

        role_txt = f" ({self.session.role})" if self.session.role else ""
        op_txt = f"Operateur : {self.session.matricule or 'non authentifie'}{role_txt}"
        tk.Label(
            left,
            text=op_txt,
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 10),
        ).pack(anchor="w", pady=(2, 0))

        right = tk.Frame(header, bg=COLORS["bg"])
        right.pack(side="right")

        ttk.Button(right, text="Actualiser", command=self.refresh).pack(
            side="left", padx=(0, 8), ipady=3
        )
        ttk.Button(
            right,
            text="Deconnexion",
            command=lambda: self.on_logout() if callable(self.on_logout) else None,
        ).pack(side="left", ipady=3)

        # Grille KPI (2 lignes x 3 colonnes)
        kpi_grid = tk.Frame(content, bg=COLORS["bg"])
        kpi_grid.pack(fill="x", pady=(0, 16))

        kpi_defs = (
            ("membres", "MEMBRES", "Abonnements actifs : 0", COLORS["border"]),
            ("objets", "OBJETS", "Disponibles : 0", COLORS["border"]),
            ("reservations", "RESERVATIONS", "Total enregistre", COLORS["border"]),
            ("emprunts", "EMPRUNTS ACTIFS", "Total : 0", COLORS["border"]),
            ("retards", "EN RETARD", "Taux : 0.0%", COLORS["border"]),
            ("cautions", "CAUTIONS RESTITUEES", "0 EUR", COLORS["border"]),
        )
        for idx, (key, title, subtitle, border_col) in enumerate(kpi_defs):
            row, col = divmod(idx, 3)
            card = tk.Frame(
                kpi_grid,
                bg=COLORS["surface"],
                highlightbackground=border_col,
                highlightthickness=1,
                padx=18,
                pady=14,
            )
            card.grid(
                row=row,
                column=col,
                sticky="nsew",
                padx=(0, 12 if col < 2 else 0),
                pady=(0, 12 if row == 0 else 0),
            )
            kpi_grid.columnconfigure(col, weight=1)

            tk.Label(
                card,
                text=title,
                bg=COLORS["surface"],
                fg=COLORS["muted"],
                font=("TkDefaultFont", 9, "bold"),
            ).pack(anchor="w")

            val_lbl = tk.Label(
                card,
                text="0",
                bg=COLORS["surface"],
                fg=COLORS["text"],
                font=("TkDefaultFont", 24, "bold"),
            )
            val_lbl.pack(anchor="w", pady=(3, 2))
            self._kpi_value_labels[key] = val_lbl

            sub_lbl = tk.Label(
                card,
                text=subtitle,
                bg=COLORS["surface"],
                fg=COLORS["muted"],
                font=("TkDefaultFont", 9),
            )
            sub_lbl.pack(anchor="w")
            self._kpi_sub_labels[key] = sub_lbl

        # Repartition operationnelle
        dist_card = tk.Frame(
            content,
            bg=COLORS["surface"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=20,
            pady=16,
        )
        dist_card.pack(fill="x", pady=(0, 16))

        tk.Label(
            dist_card,
            text="REPARTITION OPERATIONNELLE",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w", pady=(0, 10))

        ratio_defs = (
            ("disponibilite", "Disponibilite des objets", COLORS["ok_fg"]),
            ("emprunts_actifs", "Emprunts en cours / total emprunts", COLORS["accent"]),
            ("prolongations", "Emprunts prolonges / total emprunts", COLORS["warn_fg"]),
        )
        for idx, (key, label, color) in enumerate(ratio_defs):
            row_frame = tk.Frame(dist_card, bg=COLORS["surface"])
            row_frame.pack(fill="x", pady=(0, 9 if idx < len(ratio_defs) - 1 else 0))

            top_row = tk.Frame(row_frame, bg=COLORS["surface"])
            top_row.pack(fill="x")
            tk.Label(
                top_row,
                text=label,
                bg=COLORS["surface"],
                fg=COLORS["text"],
                font=("TkDefaultFont", 10),
            ).pack(side="left")

            ratio_lbl = tk.Label(
                top_row,
                text="0 / 0",
                bg=COLORS["surface"],
                fg=COLORS["muted"],
                font=("TkDefaultFont", 9),
            )
            ratio_lbl.pack(side="right")

            track = tk.Frame(row_frame, bg=COLORS["surface_alt"], height=11)
            track.pack(fill="x", pady=(4, 0))
            track.pack_propagate(False)

            fill = tk.Frame(track, bg=color, height=11)
            fill.place(x=0, y=0, relheight=1.0, relwidth=0.0)
            self._ratio_bars[key] = (track, fill, ratio_lbl)

        # Synthese detaillee
        details_grid = tk.Frame(content, bg=COLORS["bg"])
        details_grid.pack(fill="x", pady=(0, 16))

        detail_defs = (
            ("abonnements", "ABONNEMENTS & RETARDS", "Aucune donnee"),
            ("benevole", "BENEVOLE LE PLUS ACTIF", "Aucune donnee"),
            ("tops", "TOP MEMBRES & OBJETS", "Aucune donnee"),
        )
        for col, (key, title, initial_text) in enumerate(detail_defs):
            card = tk.Frame(
                details_grid,
                bg=COLORS["surface"],
                highlightbackground=COLORS["border"],
                highlightthickness=1,
                padx=18,
                pady=14,
            )
            card.grid(
                row=0,
                column=col,
                sticky="nsew",
                padx=(0, 12 if col < 2 else 0),
            )
            details_grid.columnconfigure(col, weight=1)

            tk.Label(
                card,
                text=title,
                bg=COLORS["surface"],
                fg=COLORS["muted"],
                font=("TkDefaultFont", 9, "bold"),
            ).pack(anchor="w", pady=(0, 6))

            lbl = tk.Label(
                card,
                text=initial_text,
                bg=COLORS["surface"],
                fg=COLORS["text"],
                font=("TkDefaultFont", 9),
                justify="left",
                anchor="nw",
                wraplength=310,
            )
            lbl.pack(fill="both", expand=True, anchor="nw")
            self._detail_labels[key] = lbl

        # Acces modules en bas
        nav_card = tk.Frame(
            content,
            bg=COLORS["surface"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=20,
            pady=16,
        )
        nav_card.pack(fill="x")

        tk.Label(
            nav_card,
            text="MODULES",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w", pady=(0, 10))

        btns_grid = tk.Frame(nav_card, bg=COLORS["surface"])
        btns_grid.pack(fill="x")

        visible_modules = self._visible_modules()
        for idx, (label, route) in enumerate(visible_modules):
            row, col = divmod(idx, 5)
            btns_grid.columnconfigure(col, weight=1)
            ttk.Button(
                btns_grid,
                text=label,
                command=lambda r=route: self._go(r),
            ).grid(
                row=row,
                column=col,
                sticky="ew",
                ipady=4,
                padx=(0, 8 if col < 4 else 0),
                pady=(0, 8 if row == 0 else 0),
            )

        notice_lbl = tk.Label(
            nav_card,
            textvariable=self._access_notice_var,
            bg=COLORS["surface"],
            fg=COLORS["err_fg"],
            font=("TkDefaultFont", 9),
            anchor="w",
        )
        notice_lbl.pack(anchor="w", pady=(6, 0))

    def _go(self, route: str) -> None:
        if route in ADMIN_ONLY_ROUTES and not _is_admin_session(self.session):
            self._access_notice_var.set(
                "Acces reserve aux administrateurs (Utilisateurs / Sauvegardes)."
            )
            return
        self._access_notice_var.set("")
        if callable(self.on_navigate):
            self.on_navigate(route)

    def refresh(self) -> None:
        snap = _get_snapshot(self.services)

        total_membres = int(getattr(snap, "total_membres", 0) or 0)
        abo_actifs = int(getattr(snap, "membres_abonnement_actif", 0) or 0)
        abo_expires = int(getattr(snap, "membres_abonnement_expire", 0) or 0)
        sans_abo = int(getattr(snap, "membres_sans_abonnement", 0) or 0)
        membres_retard = int(getattr(snap, "membres_avec_retard", 0) or 0)
        formules_map: dict[str, int] = dict(
            getattr(snap, "abonnements_par_formule", None) or {}
        )

        total_objets = int(getattr(snap, "total_objets", 0) or 0)
        objets_statuts: dict[str, int] = dict(
            getattr(snap, "objets_par_statut", None) or {}
        )
        disponibles = _count_disponibles(objets_statuts)

        total_reservations = int(getattr(snap, "total_reservations", 0) or 0)
        total_emprunts = int(getattr(snap, "total_emprunts", 0) or 0)
        emprunts_en_cours = int(getattr(snap, "emprunts_en_cours", 0) or 0)
        emprunts_en_retard = int(getattr(snap, "emprunts_en_retard", 0) or 0)
        emprunts_prolonges = int(getattr(snap, "emprunts_prolonges", 0) or 0)
        cautions = int(getattr(snap, "caution_restituee_totale", 0) or 0)

        taux_retard = float(getattr(snap, "taux_retard_pct", 0.0) or 0.0)
        taux_prolong = float(getattr(snap, "taux_prolongation_pct", 0.0) or 0.0)

        self._kpi_value_labels["membres"].configure(text=str(total_membres))
        self._kpi_sub_labels["membres"].configure(
            text=f"Abonnements actifs : {abo_actifs}"
        )

        self._kpi_value_labels["objets"].configure(text=str(total_objets))
        self._kpi_sub_labels["objets"].configure(text=f"Disponibles : {disponibles}")

        self._kpi_value_labels["reservations"].configure(text=str(total_reservations))
        self._kpi_value_labels["emprunts"].configure(text=str(emprunts_en_cours))
        self._kpi_sub_labels["emprunts"].configure(
            text=f"Total : {total_emprunts} | Prolonges : {emprunts_prolonges}"
        )

        retard_color = COLORS["err_fg"] if emprunts_en_retard > 0 else COLORS["ok_fg"]
        self._kpi_value_labels["retards"].configure(
            text=str(emprunts_en_retard), fg=retard_color
        )
        self._kpi_sub_labels["retards"].configure(
            text=f"Taux : {taux_retard:.1f}%", fg=retard_color
        )

        self._kpi_value_labels["cautions"].configure(text=f"{cautions} EUR")
        self._kpi_sub_labels["cautions"].configure(
            text=f"Prolongation : {taux_prolong:.1f}%"
        )

        ratios = {
            "disponibilite": (disponibles, total_objets),
            "emprunts_actifs": (emprunts_en_cours, total_emprunts),
            "prolongations": (emprunts_prolonges, total_emprunts),
        }
        for key, (count, total) in ratios.items():
            _track, fill, lbl = self._ratio_bars[key]
            ratio = max(0.0, min(1.0, (count / total) if total > 0 else 0.0))
            fill.place(x=0, y=0, relheight=1.0, relwidth=ratio)
            lbl.configure(text=f"{count} / {total}")

        formules_txt = (
            ", ".join(f"{k}: {v}" for k, v in formules_map.items())
            if formules_map
            else "aucune"
        )
        self._detail_labels["abonnements"].configure(
            text=(
                f"Actifs : {abo_actifs} | Expires : {abo_expires}\n"
                f"Sans abonnement : {sans_abo} | Retards : {membres_retard}\n"
                f"Formules : {formules_txt}"
            )
        )

        top_ben = getattr(snap, "benevole_plus_actif", None)
        benevoles_actifs = int(getattr(snap, "benevoles_actifs", 0) or 0)
        if top_ben is not None:
            ben_txt = (
                f"{top_ben.label}\n"
                f"Actions : {top_ben.total_actions} "
                f"({top_ben.emprunts_geres} emp., {top_ben.reservations_gerees} res.)\n"
                f"Benevoles actifs : {benevoles_actifs}"
            )
        else:
            ben_txt = f"Aucun benevole enregistre\nBenevoles actifs : {benevoles_actifs}"
        self._detail_labels["benevole"].configure(text=ben_txt)

        top_membres = list(getattr(snap, "top_membres", None) or [])[:2]
        top_objets = list(getattr(snap, "top_objets", None) or [])[:2]
        lines: list[str] = []
        if top_membres:
            lines.append("Membres : " + ", ".join(m.label for m in top_membres))
        if top_objets:
            lines.append("Objets : " + ", ".join(o.label for o in top_objets))
        self._detail_labels["tops"].configure(
            text="\n".join(lines) if lines else "Aucune donnee"
        )