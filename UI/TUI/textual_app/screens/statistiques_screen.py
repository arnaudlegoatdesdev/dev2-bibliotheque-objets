from __future__ import annotations

from pathlib import Path

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, DataTable, Footer, Header, Label, Static

from Services.statistiques_service import StatistiquesService, StatistiquesSnapshot


class StatistiquesScreen(Screen[None]):
    """Écran de consultation et d'export des statistiques de l'application."""

    BINDINGS = [
        ("escape", "app.pop_screen", "Retour"),
        ("r", "refresh_stats", "Rafraîchir"),
    ]

    def __init__(self, service: StatistiquesService | None = None) -> None:
        super().__init__()
        self._service = service
        self._snapshot: StatistiquesSnapshot | None = None

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(classes="manage-panel"):
            yield Label("Statistiques de la bibliothèque", classes="title")
            yield Static(
                "Indicateurs consolidés : membres, abonnements, bénévoles, objets et emprunts.",
                classes="subtitle",
            )

            yield Static("Bénévole le plus actif : —", id="mvp-benevole", classes="highlight-box")

            with Horizontal(classes="kpi-row"):
                yield Static("Membres : —", id="kpi-membres", classes="kpi-card")
                yield Static("Abos actifs : —", id="kpi-abos", classes="kpi-card")
                yield Static("Membres en retard : —", id="kpi-membres-retard", classes="kpi-card")
                yield Static("Objets : —", id="kpi-objets", classes="kpi-card")
                yield Static("Emprunts : —", id="kpi-emprunts", classes="kpi-card")
                yield Static("Cautions : —", id="kpi-cautions", classes="kpi-card")

            with VerticalScroll(classes="stats-scroll"):
                yield Label("Classement bénévoles (volume de travail)", classes="section-title")
                yield DataTable(id="stats-benevoles-table", classes="manage-table", cursor_type="row")

                yield Label("Statistiques membres (abonnement, emprunts, réservations)", classes="section-title")
                yield DataTable(id="stats-membres-table", classes="manage-table", cursor_type="row")

                yield Label("Répartition par statut", classes="section-title")
                yield DataTable(id="stats-breakdown-table", classes="manage-table", cursor_type="row")

                yield Label("Top objets sollicités", classes="section-title")
                yield DataTable(id="stats-top-table", classes="manage-table", cursor_type="row")

            with Horizontal(classes="action-row"):
                yield Button("Rafraîchir", variant="primary", id="btn-refresh")
                yield Button("Exporter (.txt)", id="btn-export")
                yield Button("Fermer", id="btn-back")

            yield Static("", id="stats-feedback", classes="feedback")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#stats-benevoles-table", DataTable).add_columns(
            "Rang", "Bénévole", "Emprunts", "Réservations", "Total actions"
        )
        self.query_one("#stats-membres-table", DataTable).add_columns(
            "Membre", "Abonnement", "Formule", "Emprunts", "Retards", "Réservations"
        )
        self.query_one("#stats-breakdown-table", DataTable).add_columns(
            "Domaine", "Catégorie / Statut", "Volume"
        )
        self.query_one("#stats-top-table", DataTable).add_columns(
            "Rang", "Objet", "Emprunts", "Réservations", "Total"
        )
        self._refresh_stats()

    def on_screen_resume(self) -> None:
        self._refresh_stats()

    def action_refresh_stats(self) -> None:
        self._refresh_stats("Statistiques actualisées.")

    def _get_service(self) -> StatistiquesService:
        if self._service is not None:
            return self._service
        external = getattr(self.app, "statistiques_service", None)
        if isinstance(external, StatistiquesService):
            return external
        return StatistiquesService.from_app(self.app)

    def _refresh_stats(self, status_message: str | None = None) -> None:
        try:
            snap = self._get_service().calculer(top_limit=10)
            self._snapshot = snap
        except Exception as exc:
            self.query_one("#stats-feedback", Static).update(f"Erreur calcul statistiques : {exc}")
            return

        top_ben = snap.benevole_plus_actif
        mvp_text = (
            f"Bénévole le plus actif : {top_ben.label} — {top_ben.total_actions} action(s) "
            f"({top_ben.emprunts_geres} emprunts, {top_ben.reservations_gerees} réservations)"
            if top_ben
            else "Bénévole le plus actif : aucune donnée"
        )
        self.query_one("#mvp-benevole", Static).update(mvp_text)

        self.query_one("#kpi-membres", Static).update(f"Membres : {snap.total_membres}")
        self.query_one("#kpi-abos", Static).update(
            f"Abos actifs : {snap.membres_abonnement_actif} (expirés : {snap.membres_abonnement_expire})"
        )
        self.query_one("#kpi-membres-retard", Static).update(
            f"Membres en retard : {snap.membres_avec_retard}"
        )
        self.query_one("#kpi-objets", Static).update(f"Objets : {snap.total_objets}")
        self.query_one("#kpi-emprunts", Static).update(
            f"Emprunts : {snap.total_emprunts} (retard : {snap.taux_retard_pct}%)"
        )
        self.query_one("#kpi-cautions", Static).update(
            f"Cautions : {snap.caution_restituee_totale} €"
        )

        ben_table = self.query_one("#stats-benevoles-table", DataTable)
        ben_table.clear()
        for idx, b in enumerate(snap.top_benevoles, start=1):
            ben_table.add_row(
                str(idx), b.label, str(b.emprunts_geres), str(b.reservations_gerees), str(b.total_actions)
            )

        mem_table = self.query_one("#stats-membres-table", DataTable)
        mem_table.clear()
        for m in snap.top_membres:
            mem_table.add_row(
                m.label,
                m.statut_abonnement,
                m.formule,
                str(m.emprunts_total),
                str(m.emprunts_en_retard),
                str(m.reservations_total),
            )

        breakdown = self.query_one("#stats-breakdown-table", DataTable)
        breakdown.clear()
        breakdown.add_row("Abonnements", "Actifs", str(snap.membres_abonnement_actif))
        breakdown.add_row("Abonnements", "Expirés", str(snap.membres_abonnement_expire))
        breakdown.add_row("Abonnements", "Sans abonnement", str(snap.membres_sans_abonnement))
        for formule, count in sorted(snap.abonnements_par_formule.items()):
            breakdown.add_row("Formule", formule, str(count))
        for statut, count in sorted(snap.objets_par_statut.items()):
            breakdown.add_row("Objets", statut, str(count))
        for statut, count in sorted(snap.reservations_par_statut.items()):
            breakdown.add_row("Réservations", statut, str(count))
        breakdown.add_row("Emprunts", "En cours", str(snap.emprunts_en_cours))
        breakdown.add_row("Emprunts", "En retard", str(snap.emprunts_en_retard))
        breakdown.add_row("Emprunts", "Rendus", str(snap.emprunts_rendus))
        breakdown.add_row("Emprunts", "Prolongés", str(snap.emprunts_prolonges))

        top_table = self.query_one("#stats-top-table", DataTable)
        top_table.clear()
        for idx, row in enumerate(snap.top_objets, start=1):
            top_table.add_row(
                str(idx), row.label, str(row.emprunts), str(row.reservations), str(row.total)
            )

        self.query_one("#stats-feedback", Static).update(status_message or "Statistiques chargées.")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "btn-back":
            self.app.pop_screen()
        elif bid == "btn-refresh":
            self._refresh_stats("Statistiques actualisées.")
        elif bid == "btn-export":
            if self._snapshot is None:
                self.query_one("#stats-feedback", Static).update("Aucune statistique à exporter.")
                return
            out_path = Path("data/statistiques_rapport.txt")
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(self._snapshot.format_texte(), encoding="utf-8")
            self.query_one("#stats-feedback", Static).update(f"Rapport exporté vers {out_path}.")