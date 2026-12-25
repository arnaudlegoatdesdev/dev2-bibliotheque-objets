from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from Enums.EtatObjet import EtatObjet
from Enums.StatutAbonnement import StatutAbonnement
from Enums.StatutObjet import StatutObjet
from Exceptions.application_exceptions import ValidationException
from Models.Emprunt import Emprunt
from Services.ObjetService import ObjetService
from Services.abonnement_service import AbonnementService
from Services.auth_service import AuthService
from Services.formule_abonnement_service import FormuleAbonnementService
from Repositories.emprunt_repository import EmpruntRepository
from Repositories.objetRepository import ObjetRepository
from Services.id_generator import next_prefixed_id
from Repositories.reservation_repository import ReservationRepository

ETATS_PRETABLES = (EtatObjet.BON_ETAT, EtatObjet.USURE_NORMALE)

class EmpruntService:
    """Service métier pour les emprunts."""

    def __init__(
        self,
        *,
        auth_service: AuthService | None = None,
        emprunt_repo: EmpruntRepository | None = None,
        abonnement_service: AbonnementService | None = None,
        formule_service: FormuleAbonnementService | None = None,
        objet_service: ObjetService | None = None,
        objet_repo: ObjetRepository | None = None,
        reservation_repo: ReservationRepository | None = None,

        duree_pret_jours: int = 7,
        duree_prolongation_jours: int = 7,
    ) -> None:

        if duree_pret_jours <= 0 or duree_prolongation_jours <= 0:
            raise ValidationException("Les durées doivent être supérieures à 0.")

        self._auth_service = auth_service
        self._emprunt_repo = emprunt_repo
        self._abonnement_service = abonnement_service
        self._formule_service = formule_service
        self._objet_service = objet_service
        self._objet_repo = objet_repo
        self._reservation_repo = reservation_repo
        self._duree_pret_jours = duree_pret_jours
        self._duree_prolongation_jours = duree_prolongation_jours

    def _a_reservation_bloquante(self, ids_objets: list[Any]) -> bool:
        if self._reservation_repo is None:
            return False

        reservations = (
            self._reservation_repo.lister()
            if hasattr(self._reservation_repo, "lister")
            else []
        )
        cibles = set(ids_objets)

        for resa in reservations:
            statut = getattr(resa, "statut", None) or getattr(resa, "status", None)
            statut_str = str(getattr(statut, "value", statut or "")).upper()
            if statut_str in {"ANNULEE", "ANNULÉE", "EXPIREE", "EXPIRÉE", "CLOTUREE", "TERMINEE"}:
                continue

            resa_objets = getattr(resa, "ids_objets", None)
            if resa_objets is not None and any(obj_id in cibles for obj_id in resa_objets):
                return True

            id_obj = getattr(resa, "id_objet", None)
            if id_obj in cibles:
                return True

        return False

    def liste_emprunts(self) -> list[Emprunt]:
        """Retourne la liste des emprunts stockés dans le dépôt JSON."""
        return self._emprunt_repo.lister()

    def verifier_membre(
        self,
        id_membre: Any,
        nombre_objets: int,
        date_debut: date | None = None,
    ) -> bool:
        """Vérifie l'abonnement unique du membre, l'absence de retard et la capacité de la formule."""
        if (
            not isinstance(nombre_objets, int)
            or isinstance(nombre_objets, bool)
            or nombre_objets <= 0
        ):
            raise ValidationException(
                "Le nombre d'objets à emprunter doit être supérieur à 0."
            )

        reference = date.today() if date_debut is None else date_debut
        cible_membre = str(id_membre).strip()

        abonnements = self._abonnement_service.list_abonnements()
        abo = next(
            (
                ab
                for ab in abonnements
                if str(getattr(ab, "id_membre", "")).strip() == cible_membre
            ),
            None,
        )
        if abo is None:
            raise ValidationException("Le membre n'a pas d'abonnement.")

        if abo.status_abonnement != StatutAbonnement.ACTIF:
            raise ValidationException("Le membre n'a pas d'abonnement actif.")

        date_debut_abo = (
            date.fromisoformat(abo.date_debut)
            if isinstance(abo.date_debut, str)
            else abo.date_debut
        )
        date_fin_abo = (
            date.fromisoformat(abo.date_fin)
            if isinstance(abo.date_fin, str)
            else abo.date_fin
        )
        if not (date_debut_abo <= reference <= date_fin_abo):
            raise ValidationException(
                "L'abonnement du membre n'est pas valide à cette date."
            )

        formule = self._formule_service.get_formule(abo.id_type_abonnement)

        emprunts_en_cours = [
            e
            for e in self.liste_emprunts()
            if str(e.id_membre).strip() == cible_membre and e.date_retour is None
        ]

        if any(e.est_en_retard(reference) for e in emprunts_en_cours):
            raise ValidationException("Le membre a un emprunt en retard.")

        objets_deja_empruntes = sum(len(e.ids_objets) for e in emprunts_en_cours)
        if objets_deja_empruntes + nombre_objets > formule.nbr_emprunts_possible:
            raise ValidationException(
                "La formule du membre ne permet pas d'emprunter autant d'objets."
            )

        return True

    def creer_emprunt(
        self,
        id_membre: Any,
        ids_objets: list[Any],
        id_session: str,
        date_debut: date | None = None,
    ) -> Emprunt:
        """Crée et enregistre un emprunt après vérification du membre et des objets."""
        if not isinstance(ids_objets, list) or not ids_objets:
            raise ValidationException(
                "Au moins un objet est requis pour créer un emprunt."
            )

        debut = date.today() if date_debut is None else date_debut

        self.verifier_membre(id_membre, len(ids_objets), debut)

        emprunts_existants = self.liste_emprunts()
        emprunts_actifs = [e for e in emprunts_existants if e.date_retour is None]

        objets = []
        for id_obj in ids_objets:
            if any(id_obj in e.ids_objets for e in emprunts_actifs):
                raise ValidationException(f"L'objet {id_obj} est déjà emprunté.")
            if self._objet_repo is not None:
                objet = self._objet_repo.get_by_id(id_obj)
                if objet.statut != StatutObjet.DISPONIBLE:
                    raise ValidationException(f"L'objet {id_obj} est indisponible.")
                if objet.etat not in ETATS_PRETABLES:
                    raise ValidationException(
                        f"L'objet {id_obj} n'est pas en état d'être prêté."
                    )
                objets.append(objet)

        benevole = self._auth_service.get_authenticated_user(id_session)
        matricule = getattr(benevole, "matricule", None) or getattr(
            benevole, "matricule_admin", None
        )
        if not isinstance(matricule, str) or not matricule.strip():
            raise ValidationException(
                "Le matricule de l'utilisateur connecté est introuvable."
            )

        existing_ids = [
            str(getattr(e, "id_emprunt", None) or getattr(e, "id", ""))
            for e in emprunts_existants
        ]
        nouvel_id = str(next_prefixed_id("EMP", existing_ids))

        emprunt = Emprunt(
            id_emprunt=nouvel_id,
            date_debut=debut,
            date_prevu_retour=debut + timedelta(days=self._duree_pret_jours),
            date_retour=None,
            id_benevole=matricule.strip().upper(),
            ids_objets=list(ids_objets),
            id_membre=id_membre,
        )

        for objet in objets:
            objet.statut = StatutObjet.EMPRUNTE
            if hasattr(objet, "update_at"):
                objet.update_at = datetime.now()
            self._objet_repo.update(objet)

        self._emprunt_repo.enregistrer(emprunt)
        return emprunt

    def enregistrer_retour(
        self,
        id_emprunt: Any,
        nouvel_etat: EtatObjet | str,
        date_du_retour: date | str | None = None,
        caution_restituee: bool | None = None,
    ) -> Emprunt:
        """Enregistre le retour d'un emprunt et met à jour l'état/statut des objets."""
        emprunt = self._emprunt_repo.get_by_id(id_emprunt)
        if emprunt is None:
            raise ValidationException("Emprunt introuvable.")

        if emprunt.date_retour is not None:
            raise ValidationException("Cet emprunt a déjà été rendu.")

        try:
            etat = EtatObjet(nouvel_etat)
        except ValueError as exc:
            raise ValidationException("État de retour invalide.") from exc

        if date_du_retour is None:
            retour = date.today()
        elif isinstance(date_du_retour, str):
            try:
                retour = date.fromisoformat(date_du_retour)
            except ValueError as exc:
                raise ValidationException("Date de retour invalide.") from exc
        else:
            retour = date_du_retour

        date_debut = (
            date.fromisoformat(emprunt.date_debut)
            if isinstance(emprunt.date_debut, str)
            else emprunt.date_debut
        )
        if retour < date_debut:
            raise ValidationException("La date de retour est antérieure au début du prêt.")

        ETATS_REMISE_DISPONIBLE = (
            EtatObjet.BON_ETAT,
            EtatObjet.USURE_NORMALE,
        )

        objets_mis_a_jour = []
        if self._objet_repo is not None:
            reservation_active = self._a_reservation_bloquante(emprunt.ids_objets)
            nouveau_statut = (
                StatutObjet.DISPONIBLE
                if etat in ETATS_REMISE_DISPONIBLE and not reservation_active
                else StatutObjet.INDISPONIBLE
            )
            now = datetime.now()
            for id_obj in emprunt.ids_objets:
                objet = self._objet_repo.get_by_id(id_obj)
                if objet is None:
                    raise ValidationException(f"Objet introuvable : {id_obj}.")
                objet.etat = etat
                objet.statut = nouveau_statut
                if hasattr(objet, "update_at"):
                    objet.update_at = now
                objets_mis_a_jour.append(objet)

        emprunt.enregistrer_retour(retour)
        emprunt.etat_retour = etat
        if caution_restituee is not None:
            emprunt.caution_restituer = caution_restituee
        emprunt.update_at = datetime.now()

        for objet in objets_mis_a_jour:
            self._objet_repo.update(objet)
        self._emprunt_repo.enregistrer(emprunt)
        return emprunt

    def prolonger_emprunt(
            self,
            id_emprunt: Any,
            jours: int | None = None,
    ) -> Emprunt:
        """Prolonge la date de retour prévue d'un emprunt actif."""
        emprunt = self._emprunt_repo.get_by_id(id_emprunt)

        if emprunt is None:
            raise ValidationException("Emprunt introuvable.")
        if emprunt.date_retour is not None:
            raise ValidationException("Cet emprunt a déjà été rendu.")
        if emprunt.a_ete_prolonge:
            raise ValidationException("Cet emprunt a déjà été prolongé.")
        if self._a_reservation_bloquante(emprunt.ids_objets):
            raise ValidationException("Une réservation empêche la prolongation.")

        ajout = self._duree_prolongation_jours if jours is None else jours
        if ajout <= 0:
            raise ValidationException("La durée de prolongation doit être supérieure à 0.")

        emprunt.date_prevu_retour += timedelta(days=ajout)
        emprunt.a_ete_prolonge = True
        emprunt.update_at = datetime.now()

        self._emprunt_repo.enregistrer(emprunt)
        return emprunt