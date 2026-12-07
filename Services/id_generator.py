from __future__ import annotations

import re
from typing import Iterable


def next_prefixed_id(prefix: str, existing_ids: Iterable[str], width: int = 4) -> str:
    """Génère le prochain identifiant séquentiel avec préfixe, ex. MEM-0001 -> MEM-0002."""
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