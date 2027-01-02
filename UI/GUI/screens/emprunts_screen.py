from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
import subprocess
import tkinter as tk
from tkinter import filedialog, ttk
from typing import Any

from UI.GUI.components.pdf_export import export_table_pdf
from UI.GUI.state import GuiServices, GuiSession
from UI.GUI.theme import COLORS

OnNavigate = Callable[[str], None]

try:
    from Enums.EtatObjet import EtatObjet  # type: ignore[import-not-found]
except Exception:  # pragma: no cover
    EtatObjet = None  # type: ignore[assignment]

try:
    from Exceptions.application_exceptions import ApplicationException  # type: ignore[import-not-found]
except Exception:  # pragma: no cover
    ApplicationException = Exception  # type: ignore[assignment]

try:
    from Services.facture_emprunt_service import FactureEmpruntService  # type: ignore[import-not-found]
except Exception:  # pragma: no cover
    FactureEmpruntService = None  # type: ignore[assignment]


def _read_attr(item: Any, *keys: str) -> Any:
    if item is None:
        return None
    target = item.get("_obj", item) if isinstance(item, dict) and "_obj" in item else item
    for key in keys:
        if isinstance(target, dict) and key in target:
            return target[key]
        if hasattr(target, key):
            return getattr(target, key)
    return None


def _read_field(item: Any, *keys: str) -> str:
    val = _read_attr(item, *keys)
    if val is None:
        return ""
    if hasattr(val, "value") and not isinstance(val, (str, bytes, dict, list)):
        val = val.value
    if isinstance(val, (datetime, date)):
        return val.isoformat()[:10]
    if hasattr(val, "isoformat"):
        return str(val.isoformat())[:10]
    return str(val).strip()


def _read_ids_objets(item: Any) -> list[str]:
    raw = _read_attr(item, "ids_objets")
    if isinstance(raw, (list, tuple, set)):
        return [str(x).strip() for x in raw if str(x).strip()]
    return []


def _read_bool(item: Any, *keys: str) -> bool:
    val = _read_attr(item, *keys)
    if isinstance(val, bool):
        return val
    if val is None:
        return False
    return str(val).strip().lower() in {"1", "true", "oui", "yes"}


def _format_caution_eur(montant: int | float | None) -> str:
    if montant is None:
        return "0 EUR"
    return f"{int(montant)} EUR"


def _format_caution_restituer(item: Any) -> str:
    val = _read_attr(item, "caution_restituer", "caution_restituee")
    if val is None or val == "":
        return "—"
    return f"{val} EUR"


def _parse_date_opt(raw: str) -> date | None:
    cleaned = str(raw or "").strip()
    if not cleaned:
        return None
    return date.fromisoformat(cleaned[:10])


def _extract_ref_id(raw_choice: str) -> str:
    text = str(raw_choice or "").strip()
    if " - " in text:
        return text.split(" - ", 1)[0].strip()
    return text


def _parse_ids_objets(raw: str) -> list[str]:
    parts = [p.strip() for p in str(raw or "").replace(";", ",").split(",")]
    return [p for p in parts if p]


def _resolve_enum_value(enum_cls: Any, raw: str, service_hint: Any = None) -> Any:
    cleaned = str(raw or "").strip()
    if not cleaned:
        return cleaned
    for cls in (enum_cls, getattr(service_hint, "EtatObjet", None)):
        if cls is None:
            continue
        try:
            for member in cls:
                val = str(getattr(member, "value", member.name))
                if (
                    member.name.lower() == cleaned.lower()
                    or val.lower() == cleaned.lower()
                    or member.name.replace("_", " ").lower()
                    == cleaned.replace("_", " ").lower()
                ):
                    return member
        except Exception:
            pass
    return cleaned


def _initials(label: str) -> str:
    parts = [p.strip()[:1].upper() for p in str(label or "").split() if p.strip()]
    return "".join(parts[:2]) or "EM"


class _CreerEmpruntDialog(tk.Toplevel):
    """Fenêtre modale (sans emoji ni icône) pour créer un emprunt."""

    def __init__(
        self,
        parent: tk.Misc,
        emprunt_service: Any,
        session: GuiSession,
        membre_choices: list[str],
        objet_choices: list[str],
    ) -> None:
        toplevel = parent.winfo_toplevel()
        super().__init__(toplevel)
        self.emprunt_service = emprunt_service
        self.session = session
        self.membre_choices = membre_choices
        self.objet_choices = objet_choices
        self.result_message: str | None = None

        self.title("Créer un emprunt")
        self.configure(bg=COLORS["bg"])
        self.resizable(False, False)
        try:
            self.transient(toplevel)
        except tk.TclError:
            pass
        self.grab_set()

        self._membre_var = tk.StringVar(
            value=membre_choices[0] if membre_choices else ""
        )
        self._objet_var = tk.StringVar(value=objet_choices[0] if objet_choices else "")
        self._ids_var = tk.StringVar()
        self._date_debut_var = tk.StringVar(value=date.today().isoformat())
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
            text="Nouvel emprunt",
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(anchor="w", pady=(0, 12))

        tk.Label(
            card,
            text="Membre",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        if self.membre_choices:
            ttk.Combobox(
                card,
                textvariable=self._membre_var,
                values=self.membre_choices,
                width=46,
            ).pack(fill="x", pady=(3, 10))
        else:
            ttk.Entry(card, textvariable=self._membre_var, width=49).pack(
                fill="x", pady=(3, 10)
            )

        if self.objet_choices:
            tk.Label(
                card,
                text="Ajouter un objet disponible",
                bg=COLORS["surface"],
                fg=COLORS["muted"],
                font=("TkDefaultFont", 9, "bold"),
            ).pack(anchor="w")
            row_obj = tk.Frame(card, bg=COLORS["surface"])
            row_obj.pack(fill="x", pady=(3, 10))
            ttk.Combobox(
                row_obj,
                textvariable=self._objet_var,
                values=self.objet_choices,
                width=36,
            ).pack(side="left", fill="x", expand=True, padx=(0, 6))
            ttk.Button(row_obj, text="Ajouter", command=self._add_objet).pack(
                side="left"
            )

        tk.Label(
            card,
            text="IDs des objets (séparés par virgule)",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        ttk.Entry(card, textvariable=self._ids_var, width=49).pack(
            fill="x", pady=(3, 10)
        )

        tk.Label(
            card,
            text="Date de début (AAAA-MM-JJ)",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        ttk.Entry(card, textvariable=self._date_debut_var, width=49).pack(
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
            wraplength=400,
        )

        btns = tk.Frame(card, bg=COLORS["surface"])
        btns.pack(fill="x", pady=(8, 0))
        ttk.Button(btns, text="Annuler", command=self._cancel).pack(
            side="right", padx=(8, 0)
        )
        ttk.Button(
            btns, text="Valider", style="Accent.TButton", command=self._submit
        ).pack(side="right")

    def _add_objet(self) -> None:
        obj_id = _extract_ref_id(self._objet_var.get())
        if not obj_id:
            return
        current = _parse_ids_objets(self._ids_var.get())
        if obj_id not in current:
            current.append(obj_id)
            self._ids_var.set(", ".join(current))

    def _show_error(self, msg: str) -> None:
        self.err_lbl.configure(text=msg)
        if not self.err_lbl.winfo_manager():
            self.err_lbl.pack(fill="x", pady=(0, 8))

    def _cancel(self) -> None:
        self.result_message = None
        self.grab_release()
        self.destroy()

    def _submit(self) -> None:
        if self.emprunt_service is None:
            self._show_error("Service emprunts indisponible.")
            return

        id_membre = _extract_ref_id(self._membre_var.get())
        ids_objets = _parse_ids_objets(self._ids_var.get())
        if not ids_objets and self._objet_var.get().strip():
            fallback_id = _extract_ref_id(self._objet_var.get())
            if fallback_id:
                ids_objets = [fallback_id]

        try:
            date_debut = _parse_date_opt(self._date_debut_var.get())
        except ValueError:
            self._show_error("Date de début invalide (format AAAA-MM-JJ).")
            return

        session_id = str(getattr(self.session, "id_session", "") or "").strip()
        try:
            created = self.emprunt_service.creer_emprunt(
                id_membre=id_membre,
                ids_objets=ids_objets,
                id_session=session_id,
                date_debut=date_debut,
            )
            emp_id = _read_field(created, "id_emprunt", "id") or "nouveau"
            self.result_message = f"Emprunt {emp_id} créé."
            self.grab_release()
            self.destroy()
        except ApplicationException as exc:
            self._show_error(str(exc))
        except Exception as exc:
            self._show_error(f"{type(exc).__name__}: {exc}")


class _RetourEmpruntDialog(tk.Toplevel):
    """Fenêtre modale (sans emoji ni icône) pour enregistrer le retour d'un emprunt."""

    _ETATS: list[tuple[str, str]] = [
        ("Bon_état", "Bon état"),
        ("Usure normale", "Usure normale"),
        ("Incomplet", "Incomplet"),
        ("Endommage", "Endommagé"),
        ("En_réparation", "En réparation"),
        ("Hors_service", "Hors service"),
    ]

    def __init__(
        self,
        parent: tk.Misc,
        emprunt_service: Any,
        target: dict[str, Any],
        membre_label: str = "",
        caution_max: int = 0,
    ) -> None:
        toplevel = parent.winfo_toplevel()
        super().__init__(toplevel)
        self.emprunt_service = emprunt_service
        self.target = target
        self.membre_label = membre_label
        self.caution_max = max(0, int(caution_max))
        self.id_emprunt = _read_field(target, "id_emprunt", "id")
        self.result_message: str | None = None

        self.title("Enregistrer le retour")
        self.configure(bg=COLORS["bg"])
        self.resizable(False, False)
        try:
            self.transient(toplevel)
        except tk.TclError:
            pass
        self.grab_set()

        self._label_to_code = {label: code for code, label in self._ETATS}
        self._etat_var = tk.StringVar(value=self._ETATS[0][1])
        self._date_var = tk.StringVar(value="")
        self._caution_var = tk.StringVar(value=str(self.caution_max))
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

        subtitle = f"Emprunt : {self.id_emprunt}" + (
            f" — {self.membre_label}" if self.membre_label else ""
        )
        tk.Label(
            card,
            text="Enregistrer le retour",
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(anchor="w")
        tk.Label(
            card,
            text=subtitle,
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9),
        ).pack(anchor="w", pady=(2, 12))

        tk.Label(
            card,
            text="État de retour",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        ttk.Combobox(
            card,
            textvariable=self._etat_var,
            values=tuple(label for _code, label in self._ETATS),
            state="readonly",
            width=40,
        ).pack(fill="x", pady=(3, 10))

        tk.Label(
            card,
            text="Date de retour (AAAA-MM-JJ, optionnel)",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        ttk.Entry(card, textvariable=self._date_var, width=43).pack(
            fill="x", pady=(3, 10)
        )

        tk.Label(
            card,
            text=f"Caution restituée (EUR) — max {self.caution_max} EUR",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        ttk.Entry(card, textvariable=self._caution_var, width=43).pack(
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
            btns, text="Valider retour", style="Accent.TButton", command=self._submit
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
        if self.emprunt_service is None:
            self._show_error("Service emprunts indisponible.")
            return
        try:
            date_retour = _parse_date_opt(self._date_var.get())
        except ValueError:
            self._show_error("Date de retour invalide (format AAAA-MM-JJ).")
            return

        caution_raw = self._caution_var.get().strip()
        try:
            caution_restituee = int(caution_raw) if caution_raw else 0
        except ValueError:
            self._show_error(
                "Le montant de caution restituée doit être un entier valide."
            )
            return

        if caution_restituee < 0:
            self._show_error("La caution restituée doit être positive ou nulle.")
            return
        if self.caution_max > 0 and caution_restituee > self.caution_max:
            self._show_error(
                f"La restitution ({caution_restituee} EUR) dépasse la caution ({self.caution_max} EUR)."
            )
            return

        code = self._label_to_code.get(self._etat_var.get(), self._etat_var.get())
        etat_val = _resolve_enum_value(EtatObjet, code, self.emprunt_service)
        try:
            self.emprunt_service.enregistrer_retour(
                id_emprunt=self.id_emprunt,
                nouvel_etat=etat_val,
                date_du_retour=date_retour,
                caution_restituee=caution_restituee,
            )
            self.result_message = (
                f"Retour enregistré pour {self.id_emprunt} "
                f"(caution restituée : {caution_restituee} EUR)."
            )
            self.grab_release()
            self.destroy()
        except ApplicationException as exc:
            self._show_error(str(exc))
        except Exception as exc:
            self._show_error(f"{type(exc).__name__}: {exc}")


class _ProlongerEmpruntDialog(tk.Toplevel):
    """Fenêtre modale (sans emoji ni icône) pour prolonger un emprunt."""

    def __init__(
        self,
        parent: tk.Misc,
        emprunt_service: Any,
        id_emprunt: str,
        membre_label: str = "",
    ) -> None:
        toplevel = parent.winfo_toplevel()
        super().__init__(toplevel)
        self.emprunt_service = emprunt_service
        self.id_emprunt = id_emprunt
        self.membre_label = membre_label
        self.result_message: str | None = None

        self.title("Prolonger l'emprunt")
        self.configure(bg=COLORS["bg"])
        self.resizable(False, False)
        try:
            self.transient(toplevel)
        except tk.TclError:
            pass
        self.grab_set()

        self._jours_var = tk.StringVar(value="")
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

        subtitle = f"Emprunt : {self.id_emprunt}" + (
            f" — {self.membre_label}" if self.membre_label else ""
        )
        tk.Label(
            card,
            text="Prolonger l'emprunt",
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(anchor="w")
        tk.Label(
            card,
            text=subtitle,
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9),
        ).pack(anchor="w", pady=(2, 12))

        tk.Label(
            card,
            text="Nombre de jours (optionnel)",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9, "bold"),
        ).pack(anchor="w")
        ttk.Entry(card, textvariable=self._jours_var, width=38).pack(
            fill="x", pady=(3, 12)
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
            wraplength=340,
        )

        btns = tk.Frame(card, bg=COLORS["surface"])
        btns.pack(fill="x")
        ttk.Button(btns, text="Annuler", command=self._cancel).pack(
            side="right", padx=(8, 0)
        )
        ttk.Button(
            btns, text="Prolonger", style="Accent.TButton", command=self._submit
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
        if self.emprunt_service is None:
            self._show_error("Service emprunts indisponible.")
            return
        raw = self._jours_var.get().strip()
        try:
            jours = int(raw) if raw else None
        except ValueError:
            self._show_error("Le nombre de jours doit être un entier.")
            return

        try:
            self.emprunt_service.prolonger_emprunt(
                id_emprunt=self.id_emprunt, jours=jours
            )
            self.result_message = f"Emprunt {self.id_emprunt} prolongé."
            self.grab_release()
            self.destroy()
        except ApplicationException as exc:
            self._show_error(str(exc))
        except Exception as exc:
            self._show_error(f"{type(exc).__name__}: {exc}")


class _FacturePreviewDialog(tk.Toplevel):
    """Aperçu d'une facture d'emprunt avec impression système directe."""

    def __init__(
        self, parent: tk.Misc, invoice_text: str, reference: str = "Emprunt"
    ) -> None:
        toplevel = parent.winfo_toplevel()
        super().__init__(toplevel)
        self._invoice_text = invoice_text
        self._reference = reference

        self.title(f"Facture — {reference}")
        self.configure(bg=COLORS["bg"])
        self.geometry("760x560")
        self.minsize(640, 440)
        try:
            self.transient(toplevel)
        except tk.TclError:
            pass
        self.grab_set()

        self._build_ui()
        self.update_idletasks()
        self.protocol("WM_DELETE_WINDOW", self._close)

    def _build_ui(self) -> None:
        card = tk.Frame(
            self,
            bg=COLORS["surface"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=18,
            pady=16,
        )
        card.pack(fill="both", expand=True, padx=14, pady=14)

        tk.Label(
            card,
            text=f"Facture — {self._reference}",
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(side="top", anchor="w", pady=(0, 10))

        btns = tk.Frame(card, bg=COLORS["surface"])
        btns.pack(side="bottom", fill="x", pady=(6, 0))

        self._status_lbl = tk.Label(
            card,
            text="",
            bg=COLORS["surface_alt"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 9),
            anchor="w",
            padx=10,
            pady=6,
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        self._status_lbl.pack(side="bottom", fill="x", pady=(0, 8))

        text_frame = tk.Frame(
            card,
            bg=COLORS["surface_alt"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        text_frame.pack(side="top", fill="both", expand=True, pady=(0, 8))

        txt = tk.Text(
            text_frame,
            wrap="none",
            bg=COLORS["surface_alt"],
            fg=COLORS["text"],
            font=("TkFixedFont", 9),
            relief="flat",
            padx=10,
            pady=10,
        )
        txt.insert("1.0", self._invoice_text)
        txt.configure(state="disabled")

        y_scroll = ttk.Scrollbar(text_frame, orient="vertical", command=txt.yview)
        x_scroll = ttk.Scrollbar(text_frame, orient="horizontal", command=txt.xview)
        txt.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)
        txt.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")
        text_frame.rowconfigure(0, weight=1)
        text_frame.columnconfigure(0, weight=1)

        btn_close = tk.Button(
            btns,
            text="Fermer",
            command=self._close,
            bg=COLORS["surface_alt"],
            fg=COLORS["text"],
            activebackground=COLORS["border"],
            activeforeground=COLORS["text"],
            relief="solid",
            bd=1,
            padx=16,
            pady=6,
            font=("TkDefaultFont", 10),
            cursor="arrow",
        )
        btn_close.pack(side="right")

        btn_print = tk.Button(
            btns,
            text="Imprimer",
            command=self._send_printer,
            bg=COLORS["accent"],
            fg="#FFFFFF",
            activebackground=COLORS["accent"],
            activeforeground="#FFFFFF",
            relief="flat",
            bd=0,
            padx=18,
            pady=6,
            font=("TkDefaultFont", 10, "bold"),
            cursor="arrow",
        )
        btn_print.pack(side="right", padx=(0, 8))

    def _send_printer(self) -> None:
        try:
            proc = subprocess.run(
                ["lp", "-t", f"Facture_{self._reference}"],
                input=self._invoice_text,
                capture_output=True,
                text=True,
                check=False,
                timeout=10,
            )
            if proc.returncode == 0:
                self._status_lbl.configure(text="Facture envoyée à l'imprimante.")
            else:
                err = (
                    proc.stderr or proc.stdout or "commande lp indisponible"
                ).strip()
                self._status_lbl.configure(text=f"Impression impossible : {err}")
        except Exception as exc:
            self._status_lbl.configure(text=f"Impression impossible : {exc}")

    def _close(self) -> None:
        self.grab_release()
        self.destroy()


class EmpruntsScreen(ttk.Frame):
    """Écran Tkinter de gestion des emprunts (sans emoji ni icône)."""

    COLUMNS: tuple[tuple[str, str, int], ...] = (
        ("num", "N°", 50),
        ("id_emprunt", "ID", 96),
        ("statut", "Statut", 104),
        ("membre", "Membre", 160),
        ("objets", "Objets", 200),
        ("caution_estimee", "Caution", 98),
        ("date_debut", "Début", 100),
        ("date_prevu_retour", "Retour prévu", 112),
        ("date_retour", "Retour réel", 108),
        ("etat_retour", "État retour", 112),
        ("caution", "Caution restituée", 125),
        ("prolonge", "Prolongé", 86),
        ("benevole", "Bénévole", 150),
    )

    _FILTER_LABELS: dict[str, str] = {
        "Tous": "ALL",
        "En cours": "EN_COURS",
        "En retard": "RETARD",
        "Rendus": "RENDU",
    }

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

        self._items: list[dict[str, Any]] = []
        self._filtered: list[dict[str, Any]] = []
        self._selected: dict[str, Any] | None = None
        self._iid_to_index: dict[str, int] = {}
        self._detail_vars: dict[str, tk.StringVar] = {}

        self._membre_labels: dict[str, str] = {}
        self._benevole_labels: dict[str, str] = {}
        self._objet_labels: dict[str, str] = {}
        self._objet_cautions: dict[str, int] = {}
        self._last_tree_width: int = 0

        self._configure_styles()
        self._build_ui()
        self._refresh_data()

    @property
    def _emprunt_service(self) -> Any:
        return getattr(self.services, "emprunt_service", None) or getattr(
            self.services, "emprunts_service", None
        )

    @property
    def _membre_service(self) -> Any:
        return getattr(self.services, "membre_service", None) or getattr(
            self.services, "membres_service", None
        )

    @property
    def _objet_service(self) -> Any:
        return getattr(self.services, "objet_service", None) or getattr(
            self.services, "objets_service", None
        )

    @property
    def _categorie_service(self) -> Any:
        return getattr(self.services, "categorie_valeur_service", None) or getattr(
            self.services, "categories_valeur_service", None
        )

    @property
    def _user_service(self) -> Any:
        return getattr(self.services, "user_service", None) or getattr(
            self.services, "utilisateur_service", None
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
            padding=(4, 6),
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
            text="Gestion des emprunts",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 20, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_col,
            text="Suivi des prêts, retours, cautions et prolongations.",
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
            text="0 emprunt",
            fill=COLORS["text"],
            font=("TkDefaultFont", 9, "bold"),
        )
        ttk.Button(
            right_col,
            text="Rafraîchir",
            command=lambda: self._refresh_data("Liste actualisée."),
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
        search_entry = ttk.Entry(toolbar, textvariable=self.search_var, width=40)
        search_entry.pack(side="left", padx=(0, 10))
        search_entry.bind("<Return>", lambda _e: self._apply_filters())

        self.filter_statut_var = tk.StringVar(value="Tous")
        statut_cb = ttk.Combobox(
            toolbar,
            textvariable=self.filter_statut_var,
            values=tuple(self._FILTER_LABELS.keys()),
            state="readonly",
            width=18,
        )
        statut_cb.pack(side="left", padx=(0, 10))
        statut_cb.bind("<<ComboboxSelected>>", lambda _e: self._apply_filters())

        ttk.Button(
            toolbar,
            text="Filtrer",
            style="Accent.TButton",
            command=self._apply_filters,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(toolbar, text="Réinitialiser", command=self._reset_filters).pack(
            side="left"
        )

        # Tableau principal (pleine largeur)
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
        self.tree.bind("<Configure>", self._on_tree_resize)

        # Fiche détaillée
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

        self._detail_title_var = tk.StringVar(value="Aucun emprunt sélectionné")
        tk.Label(
            title_info,
            textvariable=self._detail_title_var,
            bg=COLORS["surface"],
            fg=COLORS["text"],
            font=("TkDefaultFont", 13, "bold"),
        ).pack(anchor="w")

        self._detail_sub_var = tk.StringVar(
            value="Sélectionnez un emprunt pour afficher ses détails ou imprimer sa facture."
        )
        tk.Label(
            title_info,
            textvariable=self._detail_sub_var,
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            font=("TkDefaultFont", 9),
        ).pack(anchor="w", pady=(1, 0))

        self._statut_canvas = tk.Canvas(
            detail_header,
            width=136,
            height=26,
            bg=COLORS["surface"],
            highlightthickness=0,
            bd=0,
        )
        self._statut_canvas.pack(side="right")
        self._statut_rect = self._statut_canvas.create_rectangle(
            1, 1, 135, 25, fill=COLORS["surface_alt"], outline=COLORS["border"], width=1
        )
        self._statut_text = self._statut_canvas.create_text(
            68,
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
            ("membre", "Membre"),
            ("benevole", "Bénévole"),
            ("objets", "Objets"),
            ("caution_estimee", "Caution estimée"),
            ("periode", "Début / Prévu"),
            ("retour", "Retour réel"),
            ("etat_retour", "État retour"),
            ("caution", "Caution restituée"),
            ("prolonge", "Prolongé"),
        )
        cols_per_row = 5
        for idx, (key, label) in enumerate(fields):
            row = idx // cols_per_row
            col = idx % cols_per_row
            detail_grid.columnconfigure(col, weight=1)
            cell = tk.Frame(detail_grid, bg=COLORS["surface"])
            cell.grid(
                row=row,
                column=col,
                sticky="w",
                padx=(0, 20 if col < cols_per_row - 1 else 0),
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
            text="Créer",
            style="Accent.TButton",
            command=self._on_create,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            bottom_bar,
            text="Retour",
            command=self._on_retour,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            bottom_bar,
            text="Prolonger",
            command=self._on_prolonger,
        ).pack(side="left", padx=(0, 6))
        self._btn_invoice = ttk.Button(
            bottom_bar,
            text="Imprimer facture",
            command=self._on_print_invoice,
            state="disabled",
        )
        self._btn_invoice.pack(side="left", padx=(0, 6))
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

    def _on_tree_resize(self, event: tk.Event[tk.Misc]) -> None:
        available = int(getattr(event, "width", 0) or 0)
        if available <= 120 or available == self._last_tree_width:
            return
        self._last_tree_width = available

        base_total = sum(w for _k, _t, w in self.COLUMNS)
        if base_total <= 0:
            return

        if available > base_total:
            extra = available - base_total
            weights = {
                "objets": 0.32,
                "membre": 0.24,
                "benevole": 0.20,
                "caution_estimee": 0.08,
                "etat_retour": 0.09,
                "id_emprunt": 0.07,
            }
            for key, _title, base_w in self.COLUMNS:
                add = int(extra * weights.get(key, 0.0))
                self.tree.column(key, width=base_w + add)
        else:
            for key, _title, base_w in self.COLUMNS:
                self.tree.column(key, width=base_w)

    def _load_lookup_maps(self) -> None:
        membre_labels: dict[str, str] = {}
        benevole_labels: dict[str, str] = {}
        objet_labels: dict[str, str] = {}
        objet_cautions: dict[str, int] = {}

        membre_svc = self._membre_service
        if membre_svc is not None and callable(
            getattr(membre_svc, "list_membres", None)
        ):
            try:
                for row in membre_svc.list_membres() or []:
                    mid = _read_field(row, "id_membre", "id").strip().lower()
                    if not mid:
                        continue
                    prenom = _read_field(row, "prenom", "first_name")
                    nom = _read_field(row, "nom", "last_name")
                    membre_labels[mid] = f"{prenom} {nom}".strip() or mid
            except Exception:
                pass

        user_svc = self._user_service
        if user_svc is not None:
            raw_users: list[Any] = []
            for method_name in ("list_users_detailed", "list_users", "lister"):
                fn = getattr(user_svc, method_name, None)
                if callable(fn):
                    try:
                        raw_users = list(fn() or [])
                        break
                    except Exception:
                        raw_users = []
            for row in raw_users:
                mat = _read_field(row, "matricule", "mat_benevole").strip().lower()
                if not mat:
                    continue
                prenom = _read_field(row, "prenom", "first_name")
                nom = _read_field(row, "nom", "last_name")
                full_name = f"{prenom} {nom}".strip()
                if full_name:
                    benevole_labels[mat] = full_name

        cat_cautions: dict[str, int] = {}
        cat_svc = self._categorie_service
        if cat_svc is not None:
            for method_name in ("list_categories", "lister", "list_all", "get_all"):
                fn = getattr(cat_svc, method_name, None)
                if callable(fn):
                    try:
                        rows = list(fn() or [])
                        for cat in rows:
                            montant = _read_attr(
                                cat, "caution", "montant_caution", "montant"
                            )
                            if not (
                                isinstance(montant, (int, float))
                                and not isinstance(montant, bool)
                            ):
                                continue
                            val = max(0, int(montant))
                            for key in (
                                "id_categorie_valeur",
                                "id_categorie",
                                "id",
                                "code",
                                "nom",
                            ):
                                cid = _read_field(cat, key).strip().upper()
                                if cid:
                                    cat_cautions[cid] = val
                        break
                    except Exception:
                        pass

        objet_svc = self._objet_service
        if objet_svc is not None and callable(getattr(objet_svc, "list_objets", None)):
            try:
                for row in objet_svc.list_objets() or []:
                    oid = _read_field(row, "id_objet", "id").strip().upper()
                    if not oid:
                        continue
                    nom = _read_field(row, "nom", "titre", "libelle")
                    if nom:
                        objet_labels[oid] = nom
                    direct_caution = _read_attr(
                        row, "caution_categorie", "montant_caution", "caution"
                    )
                    if (
                        isinstance(direct_caution, (int, float))
                        and not isinstance(direct_caution, bool)
                        and direct_caution > 0
                    ):
                        objet_cautions[oid] = int(direct_caution)
                        continue
                    cid = (
                        _read_field(
                            row,
                            "id_categorie_valeur",
                            "categorie_valeur_id",
                            "id_categorie",
                            "categorie_valeur",
                            "categorie",
                        )
                        .strip()
                        .upper()
                    )
                    if cid in cat_cautions:
                        objet_cautions[oid] = cat_cautions[cid]
            except Exception:
                pass

        self._membre_labels = membre_labels
        self._benevole_labels = benevole_labels
        self._objet_labels = objet_labels
        self._objet_cautions = objet_cautions

    def _membre_label(self, item: dict[str, Any]) -> str:
        mid = _read_field(item, "id_membre")
        if not mid:
            return "—"
        return self._membre_labels.get(mid.strip().lower(), mid)

    def _benevole_label(self, item: dict[str, Any]) -> str:
        mat = _read_field(item, "id_benevole")
        if not mat:
            return "—"
        return self._benevole_labels.get(mat.strip().lower(), mat)

    def _objets_label(self, item: dict[str, Any]) -> str:
        ids = _read_ids_objets(item)
        if not ids:
            return "—"
        formatted = [
            self._objet_labels.get(oid.upper()) or oid for oid in ids if oid
        ]
        return ", ".join(formatted) if formatted else "—"

    def _statut_emprunt(self, item: dict[str, Any]) -> str:
        target = item.get("_obj", item) if isinstance(item, dict) and "_obj" in item else item
        raw = _read_field(target, "statut", "status_emprunt")
        raw_val = str(getattr(raw, "value", raw) or "").strip().lower()
        if raw_val in {"retourné", "retourne", "rendu"}:
            return "RENDU"
        if raw_val in {"en_retard", "en retard", "retard"}:
            return "RETARD"
        return "EN_COURS"

    @staticmethod
    def _statut_label(code: str) -> str:
        return {
            "EN_COURS": "En cours",
            "RETARD": "En retard",
            "RENDU": "Retourné",
        }.get(code, code)

    def _compute_caution_max(self, item: dict[str, Any]) -> int:
        ids = _read_ids_objets(item)
        total = 0
        for oid in ids:
            total += self._objet_cautions.get(oid.upper(), 0)
        return total

    def _get_facture_service(self) -> Any:
        existing = getattr(self.services, "facture_service", None)
        if existing is not None and callable(getattr(existing, "generer_facture", None)):
            if (
                getattr(existing, "_categorie_source", None) is None
                and self._categorie_service is not None
            ):
                existing._categorie_source = self._categorie_service
            return existing
        if FactureEmpruntService is None:
            return None
        return FactureEmpruntService(
            membre_source=self._membre_service,
            objet_source=self._objet_service,
            user_source=self._user_service
            or getattr(self.services, "auth_service", None),
            categorie_source=self._categorie_service,
        )

    def _build_invoice_payload(self, item: dict[str, Any]) -> dict[str, Any]:
        raw_obj = item.get("_obj", item) if isinstance(item, dict) else item
        if isinstance(raw_obj, dict):
            base = dict(raw_obj)
        else:
            base = {}
            for attr in (
                "id_emprunt",
                "id",
                "statut",
                "status_emprunt",
                "id_membre",
                "id_benevole",
                "ids_objets",
                "date_debut",
                "date_prevu_retour",
                "date_retour",
                "etat_retour",
                "a_ete_prolonge",
                "caution_restituer",
                "caution_restituee",
            ):
                val = _read_attr(item, attr)
                if val is not None:
                    base[attr] = val

        if isinstance(item, dict):
            for k, v in item.items():
                if k != "_obj":
                    base.setdefault(k, v)

        ids = _read_ids_objets(item)
        objets_cautions: dict[str, int] = {}
        total_estime = 0
        for oid in ids:
            key = oid.upper()
            montant = int(self._objet_cautions.get(key, 0))
            objets_cautions[key] = montant
            total_estime += montant

        base["objets_cautions"] = objets_cautions
        base["caution_estimee"] = total_estime
        base["caution_totale_estimee"] = total_estime

        caution_rest = _read_attr(item, "caution_restituer", "caution_restituee")
        if caution_rest is not None and caution_rest != "":
            try:
                base["caution_restituee"] = int(caution_rest)
            except (ValueError, TypeError):
                pass
        return base

    def _load_choices(self) -> tuple[list[str], list[str]]:
        membre_choices: list[str] = []
        objet_choices: list[str] = []

        membre_svc = self._membre_service
        if membre_svc is not None and callable(
            getattr(membre_svc, "list_membres", None)
        ):
            try:
                for row in membre_svc.list_membres() or []:
                    mid = _read_field(row, "id_membre", "id")
                    if mid:
                        nom = (
                            f"{_read_field(row, 'prenom')} {_read_field(row, 'nom')}".strip()
                        )
                        membre_choices.append(f"{mid} - {nom}" if nom else mid)
            except Exception:
                pass

        objet_svc = self._objet_service
        if objet_svc is not None and callable(getattr(objet_svc, "list_objets", None)):
            try:
                for row in objet_svc.list_objets() or []:
                    oid = _read_field(row, "id_objet", "id")
                    statut = _read_field(row, "statut").upper()
                    if oid and (not statut or "DISPON" in statut):
                        nom = _read_field(row, "nom", "titre", "libelle")
                        objet_choices.append(f"{oid} - {nom}" if nom else oid)
            except Exception:
                pass

        return membre_choices, objet_choices

    def _set_count(self, total: int) -> None:
        label = f"{total} emprunt{'s' if total > 1 else ''}"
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
        self.filter_statut_var.set("Tous")
        self._apply_filters("Filtres réinitialisés.")

    def _refresh_data(self, status_message: str | None = None) -> None:
        self._load_lookup_maps()
        service = self._emprunt_service
        try:
            if service is None:
                raw = []
            elif hasattr(service, "liste_emprunts"):
                raw = service.liste_emprunts()
            elif hasattr(service, "lister"):
                raw = service.lister()
            else:
                raw = []
            self._items = [
                x if isinstance(x, dict) else {"_obj": x} for x in (raw or [])
            ]
        except Exception as exc:
            self._items = []
            status_message = f"Erreur chargement emprunts : {exc}"
        self._apply_filters(status_message)

    def _apply_filters(self, status_message: str | None = None) -> None:
        query = self.search_var.get().strip().lower()
        mode = self._FILTER_LABELS.get(self.filter_statut_var.get(), "ALL")
        result = list(self._items)

        if mode != "ALL":
            result = [x for x in result if self._statut_emprunt(x) == mode]

        if query:
            result = [
                x
                for x in result
                if query in _read_field(x, "id_emprunt", "id").lower()
                or query in self._membre_label(x).lower()
                or query in self._benevole_label(x).lower()
                or query in self._objets_label(x).lower()
            ]

        self._filtered = result
        self._set_count(len(self._filtered))

        self.tree.delete(*self.tree.get_children())
        self._iid_to_index.clear()

        for index, item in enumerate(self._filtered):
            iid = f"row_{index}"
            self._iid_to_index[iid] = index
            tag = "even" if index % 2 else "odd"
            statut_code = self._statut_emprunt(item)
            prolonge = _read_bool(item, "a_ete_prolonge")
            caution_estimee_txt = _format_caution_eur(self._compute_caution_max(item))
            self.tree.insert(
                "",
                "end",
                iid=iid,
                tags=(tag,),
                values=(
                    str(index + 1),
                    _read_field(item, "id_emprunt", "id") or "—",
                    self._statut_label(statut_code),
                    self._membre_label(item),
                    self._objets_label(item),
                    caution_estimee_txt,
                    _read_field(item, "date_debut") or "—",
                    _read_field(item, "date_prevu_retour") or "—",
                    _read_field(item, "date_retour") or "—",
                    _read_field(item, "etat_retour") or "—",
                    _format_caution_restituer(item),
                    "Oui" if prolonge else "Non",
                    self._benevole_label(item),
                ),
            )

        if self._filtered:
            self.tree.selection_set("row_0")
            self._set_selected(self._filtered[0])
        else:
            self._set_selected(None)

        summary = f"{len(self._filtered)} emprunt(s) affiché(s)."
        msg = f"{status_message} — {summary}" if status_message else summary
        self._set_feedback("info", msg)

    def _set_selected(self, item: dict[str, Any] | None) -> None:
        self._selected = item
        self._btn_invoice.configure(state="normal" if item is not None else "disabled")
        if not item:
            self._detail_title_var.set("Aucun emprunt sélectionné")
            self._detail_sub_var.set(
                "Sélectionnez un emprunt pour afficher ses détails ou imprimer sa facture."
            )
            self._badge_canvas.itemconfigure(self._badge_text, text="—")
            self._statut_canvas.itemconfigure(
                self._statut_rect, fill=COLORS["surface_alt"], outline=COLORS["border"]
            )
            self._statut_canvas.itemconfigure(
                self._statut_text, text="—", fill=COLORS["muted"]
            )
            for var in self._detail_vars.values():
                var.set("—")
            return

        emp_id = _read_field(item, "id_emprunt", "id") or "—"
        statut_code = self._statut_emprunt(item)
        statut_txt = self._statut_label(statut_code)
        membre_txt = self._membre_label(item)
        benevole_txt = self._benevole_label(item)
        objets_txt = self._objets_label(item)
        caution_estimee_txt = _format_caution_eur(self._compute_caution_max(item))
        caution_txt = _format_caution_restituer(item)
        debut = _read_field(item, "date_debut") or "—"
        prevu = _read_field(item, "date_prevu_retour") or "—"
        retour = _read_field(item, "date_retour") or "—"
        etat_retour = _read_field(item, "etat_retour") or "—"
        prolonge_txt = "Oui" if _read_bool(item, "a_ete_prolonge") else "Non"

        self._detail_title_var.set(f"{emp_id} — {membre_txt}")
        self._detail_sub_var.set(f"Bénévole : {benevole_txt}")
        self._badge_canvas.itemconfigure(self._badge_text, text=_initials(membre_txt))

        if statut_code == "RETARD":
            bg_pill, fg_pill = COLORS["err_bg"], COLORS["err_fg"]
        elif statut_code == "RENDU":
            bg_pill, fg_pill = COLORS["ok_bg"], COLORS["ok_fg"]
        else:
            bg_pill, fg_pill = COLORS["surface_alt"], COLORS["accent"]

        self._statut_canvas.itemconfigure(
            self._statut_rect, fill=bg_pill, outline=fg_pill
        )
        self._statut_canvas.itemconfigure(self._statut_text, text=statut_txt, fill=fg_pill)

        self._detail_vars["membre"].set(membre_txt)
        self._detail_vars["benevole"].set(benevole_txt)
        self._detail_vars["objets"].set(objets_txt)
        self._detail_vars["caution_estimee"].set(caution_estimee_txt)
        self._detail_vars["periode"].set(f"{debut} -> {prevu}")
        self._detail_vars["retour"].set(retour)
        self._detail_vars["etat_retour"].set(etat_retour)
        self._detail_vars["caution"].set(caution_txt)
        self._detail_vars["prolonge"].set(prolonge_txt)

    def _on_tree_select(self, _event: tk.Event[tk.Misc]) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        idx = self._iid_to_index.get(sel[0])
        if idx is not None and 0 <= idx < len(self._filtered):
            self._set_selected(self._filtered[idx])

    def _on_create(self) -> None:
        membre_choices, objet_choices = self._load_choices()
        dlg = _CreerEmpruntDialog(
            self,
            emprunt_service=self._emprunt_service,
            session=self.session,
            membre_choices=membre_choices,
            objet_choices=objet_choices,
        )
        self.wait_window(dlg)
        if dlg.result_message:
            self._refresh_data(dlg.result_message)

    def _on_retour(self) -> None:
        if not self._selected:
            self._set_feedback("err", "Veuillez sélectionner un emprunt.")
            return
        if _read_field(self._selected, "date_retour"):
            self._set_feedback("warn", "Cet emprunt est déjà retourné.")
            return
        dlg = _RetourEmpruntDialog(
            self,
            emprunt_service=self._emprunt_service,
            target=self._selected,
            membre_label=self._membre_label(self._selected),
            caution_max=self._compute_caution_max(self._selected),
        )
        self.wait_window(dlg)
        if dlg.result_message:
            self._refresh_data(dlg.result_message)

    def _on_prolonger(self) -> None:
        if not self._selected:
            self._set_feedback("err", "Veuillez sélectionner un emprunt.")
            return
        emp_id = _read_field(self._selected, "id_emprunt", "id")
        dlg = _ProlongerEmpruntDialog(
            self,
            emprunt_service=self._emprunt_service,
            id_emprunt=emp_id,
            membre_label=self._membre_label(self._selected),
        )
        self.wait_window(dlg)
        if dlg.result_message:
            self._refresh_data(dlg.result_message)

    def _on_print_invoice(self) -> None:
        if not self._selected:
            self._set_feedback(
                "warn",
                "Veuillez d'abord sélectionner un emprunt pour imprimer sa facture.",
            )
            return
        facture_service = self._get_facture_service()
        if facture_service is None:
            self._set_feedback("err", "Service de facturation indisponible.")
            return
        payload = self._build_invoice_payload(self._selected)
        try:
            texte = facture_service.generer_facture(payload)
        except Exception as exc:
            self._set_feedback("err", f"Erreur génération facture : {exc}")
            return
        ref = _read_field(self._selected, "id_emprunt", "id") or "Emprunt"
        self._set_feedback("ok", f"Facture prête pour {ref}.")
        dlg = _FacturePreviewDialog(self, invoice_text=texte, reference=ref)
        self.wait_window(dlg)

    def _active_filter_summary(self) -> str:
        parts: list[str] = []
        query = self.search_var.get().strip()
        if query:
            parts.append(f"Recherche : {query}")
        statut = self.filter_statut_var.get().strip()
        if statut and statut != "Tous":
            parts.append(f"Statut : {statut}")
        return " | ".join(parts) if parts else "Aucun filtre actif"

    def _collect_displayed_rows(self) -> tuple[list[str], list[list[str]]]:
        headers = [title for _key, title, _width in self.COLUMNS]
        rows: list[list[str]] = []
        for index, item in enumerate(self._filtered):
            statut_code = self._statut_emprunt(item)
            prolonge = _read_bool(item, "a_ete_prolonge")
            caution_estimee_txt = _format_caution_eur(self._compute_caution_max(item))
            rows.append(
                [
                    str(index + 1),
                    _read_field(item, "id_emprunt", "id") or "—",
                    self._statut_label(statut_code),
                    self._membre_label(item),
                    self._objets_label(item),
                    caution_estimee_txt,
                    _read_field(item, "date_debut") or "—",
                    _read_field(item, "date_prevu_retour") or "—",
                    _read_field(item, "date_retour") or "—",
                    _read_field(item, "etat_retour") or "—",
                    _format_caution_restituer(item),
                    "Oui" if prolonge else "Non",
                    self._benevole_label(item),
                ]
            )
        return headers, rows

    def _on_export_pdf(self) -> None:
        if not self._filtered:
            self._set_feedback("warn", "Aucun emprunt affiché à exporter en PDF.")
            return

        default_name = (
            f"emprunts_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        )
        target_path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="Enregistrer les emprunts en PDF",
            defaultextension=".pdf",
            initialfile=default_name,
            filetypes=[("Fichiers PDF", "*.pdf"), ("Tous les fichiers", "*.*")],
        )
        if not target_path:
            return

        headers, rows = self._collect_displayed_rows()
        ratios = (
            0.035,  # N°
            0.070,  # ID
            0.070,  # Statut
            0.115,  # Membre
            0.160,  # Objets
            0.065,  # Caution
            0.070,  # Début
            0.075,  # Retour prévu
            0.070,  # Retour réel
            0.070,  # État retour
            0.080,  # Caution restituée
            0.055,  # Prolongé
            0.075,  # Bénévole
        )
        try:
            engine = export_table_pdf(
                target_path=target_path,
                title="Liste des emprunts",
                footer_label="Bibliothèque - Export emprunts",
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
                "ok", f"PDF exporté ({engine}, {len(rows)} emprunt(s)) : {target_path}"
            )
        except Exception as exc:
            self._set_feedback(
                "err", f"Erreur export PDF : {type(exc).__name__}: {exc}"
            )