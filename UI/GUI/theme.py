from __future__ import annotations

import tkinter as tk
from tkinter import ttk

APP_TITLE = "Bibliotheque d'objets"

COLORS: dict[str, str] = {
    "bg": "#F4F7FB",
    "surface": "#FFFFFF",
    "surface_alt": "#EBF1F8",
    "text": "#0F172A",
    "muted": "#475569",
    "border": "#CBD5E1",
    "accent": "#1D4ED8",
    "accent_hover": "#1E40AF",
    "ok_bg": "#ECFDF3",
    "ok_fg": "#166534",
    "warn_bg": "#FFFBEB",
    "warn_fg": "#92400E",
    "err_bg": "#FEF2F2",
    "err_fg": "#991B1B",
}


def apply_theme(root: tk.Misc) -> ttk.Style:
    """Applique un theme blanc/bleu sobre sur Tkinter et ttk (sans emoji ni icone)."""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    root.configure(bg=COLORS["bg"])

    # Conteneurs
    style.configure("App.TFrame", background=COLORS["bg"])
    style.configure("Surface.TFrame", background=COLORS["surface"])
    style.configure("Card.TFrame", background=COLORS["surface"], relief="flat")

    # Labels (forcer bg et fg pour eviter les heritages sombres/casses)
    style.configure(
        "TLabel",
        background=COLORS["bg"],
        foreground=COLORS["text"],
        font=("TkDefaultFont", 10),
    )
    style.configure(
        "Surface.TLabel",
        background=COLORS["surface"],
        foreground=COLORS["text"],
        font=("TkDefaultFont", 10),
    )
    style.configure(
        "Muted.TLabel",
        background=COLORS["bg"],
        foreground=COLORS["muted"],
        font=("TkDefaultFont", 9),
    )
    style.configure(
        "Title.TLabel",
        background=COLORS["bg"],
        foreground=COLORS["text"],
        font=("TkDefaultFont", 16, "bold"),
    )

    # Boutons standards
    style.configure(
        "TButton",
        background=COLORS["surface"],
        foreground=COLORS["text"],
        bordercolor=COLORS["border"],
        lightcolor=COLORS["surface"],
        darkcolor=COLORS["surface_alt"],
        padding=(10, 6),
    )
    style.map(
        "TButton",
        background=[
            ("active", COLORS["surface_alt"]),
            ("pressed", "#DCE6F3"),
            ("disabled", COLORS["surface_alt"]),
        ],
        foreground=[
            ("disabled", COLORS["muted"]),
        ],
    )

    # Bouton principal bleu
    style.configure(
        "Accent.TButton",
        background=COLORS["accent"],
        foreground="#FFFFFF",
        bordercolor=COLORS["accent"],
        lightcolor=COLORS["accent"],
        darkcolor=COLORS["accent_hover"],
        padding=(12, 6),
    )
    style.map(
        "Accent.TButton",
        background=[
            ("active", COLORS["accent_hover"]),
            ("pressed", COLORS["accent_hover"]),
            ("disabled", "#93C5FD"),
        ],
        foreground=[
            ("disabled", "#F8FAFC"),
        ],
    )

    # Champs de saisie
    style.configure(
        "TEntry",
        fieldbackground=COLORS["surface"],
        foreground=COLORS["text"],
        bordercolor=COLORS["border"],
        insertcolor=COLORS["text"],
    )
    style.configure(
        "TCombobox",
        fieldbackground=COLORS["surface"],
        background=COLORS["surface_alt"],
        foreground=COLORS["text"],
        bordercolor=COLORS["border"],
    )

    # Onglets (utile pour Membres + Abonnements fusionnes)
    style.configure("TNotebook", background=COLORS["bg"], bordercolor=COLORS["border"])
    style.configure(
        "TNotebook.Tab",
        background=COLORS["surface_alt"],
        foreground=COLORS["muted"],
        padding=(12, 6),
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", COLORS["surface"])],
        foreground=[("selected", COLORS["accent"])],
    )

    # Tableaux
    style.configure(
        "Treeview",
        background=COLORS["surface"],
        fieldbackground=COLORS["surface"],
        foreground=COLORS["text"],
        bordercolor=COLORS["border"],
        rowheight=26,
    )
    style.configure(
        "Treeview.Heading",
        background=COLORS["surface_alt"],
        foreground=COLORS["text"],
        bordercolor=COLORS["border"],
        relief="flat",
    )
    style.map(
        "Treeview",
        background=[("selected", "#DBEAFE")],
        foreground=[("selected", "#0F172A")],
    )

    style.configure("TSeparator", background=COLORS["border"])
    # Boutons standards (texte toujours sombre sur fond clair)
    style.configure(
        "TButton",
        background=COLORS["surface"],
        foreground=COLORS["text"],
        bordercolor=COLORS["border"],
        lightcolor=COLORS["surface"],
        darkcolor=COLORS["surface_alt"],
        padding=(10, 6),
    )
    style.map(
        "TButton",
        background=[
            ("disabled", COLORS["surface_alt"]),
            ("pressed", "#DBEAFE"),
            ("active", COLORS["surface_alt"]),
            ("selected", "#DBEAFE"),
        ],
        foreground=[
            ("disabled", COLORS["muted"]),
            ("pressed", COLORS["text"]),
            ("active", COLORS["text"]),
            ("selected", COLORS["accent"]),
            ("focus", COLORS["text"]),
        ],
    )

    # Bouton principal bleu (texte blanc garanti)
    style.configure(
        "Accent.TButton",
        background=COLORS["accent"],
        foreground="#FFFFFF",
        bordercolor=COLORS["accent"],
        lightcolor=COLORS["accent"],
        darkcolor=COLORS["accent_hover"],
        padding=(12, 6),
    )
    style.map(
        "Accent.TButton",
        background=[
            ("disabled", "#93C5FD"),
            ("pressed", COLORS["accent_hover"]),
            ("active", COLORS["accent_hover"]),
            ("selected", COLORS["accent_hover"]),
        ],
        foreground=[
            ("disabled", "#FFFFFF"),
            ("pressed", "#FFFFFF"),
            ("active", "#FFFFFF"),
            ("selected", "#FFFFFF"),
            ("focus", "#FFFFFF"),
        ],
    )
    style.map(
        "TButton",
        background=[
            ("disabled", COLORS["surface_alt"]),
            ("pressed", "#DBEAFE"),
            ("active", COLORS["surface_alt"]),
            ("selected", "#DBEAFE"),
        ],
        foreground=[
            ("disabled", COLORS["muted"]),
            ("pressed", COLORS["text"]),
            ("active", COLORS["text"]),
            ("selected", COLORS["text"]),
            ("alternate", COLORS["text"]),
            ("focus", COLORS["text"]),
        ],
    )



    return style