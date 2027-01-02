from __future__ import annotations

import re
from typing import Iterable


def next_prefixed_id(prefix: str, existing_ids: Iterable[str], width: int = 4) -> str:
    """Signature : def next_prefixed_id(prefix: str, existing_ids: Iterable[str], width: int = 4) -> str

    Résumé : Calcule le prochain identifiant séquentiel formaté avec un préfixe à partir des identifiants existants.

    PRE : `prefix` est une chaîne non vide, `existing_ids` est itérable, et `width` est un entier strictement positif.

    POST : Ne modifie rien ; retourne `"{PREFFIXE}-{max_num + 1:0{width}d}"` en ignorant les entrées `None` ou non correspondantes.

    Exceptions :
    - AttributeError : si `prefix` est `None` ou n'expose pas `.strip()`.
    - ValueError : si `width <= 0` ou invalide pour le formatage numérique.
    """
    clean_prefix = prefix.strip().upper().rstrip("-")
    pattern = re.compile(rf"^{re.escape(clean_prefix)}-(\d+)$", re.IGNORECASE)

    max_num = 0
    for raw_id in existing_ids:
        if raw_id is None:
            continue
        match = pattern.match(str(raw_id).strip())
        if match:
            num = int(match.group(1))
            if num > max_num:
                max_num = num

    return f"{clean_prefix}-{max_num + 1:0{width}d}"