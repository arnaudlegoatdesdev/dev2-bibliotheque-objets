from __future__ import annotations

import sys
import time
import unittest
from collections import defaultdict
from pathlib import Path


class _ProgressResult(unittest.TestResult):
    """Résultat unittest qui met à jour un pourcentage en direct."""

    def __init__(self, total: int, show_bar: bool = True) -> None:
        super().__init__()
        self.total = max(total, 1)
        self.done = 0
        self.show_bar = show_bar
        self.module_stats: dict[str, dict[str, int]] = defaultdict(
            lambda: {"ok": 0, "fail": 0, "err": 0, "skip": 0}
        )
        self.records: list[tuple[str, str, str]] = []
        self._current_status = "OK"

    def _module_name(self, test: unittest.TestCase) -> str:
        mod = test.__class__.__module__
        return mod.split(".")[-1]

    def _render(self, label: str = "") -> None:
        if not self.show_bar:
            return
        pct = (self.done / self.total) * 100.0
        bar_len = 30
        filled = int(round(bar_len * (self.done / self.total)))
        bar = "#" * filled + "-" * (bar_len - filled)
        ok = self.done - len(self.failures) - len(self.errors) - len(self.skipped)
        msg = (
            f"\r[{bar}] {pct:6.1f}% ({self.done}/{self.total}) "
            f"| OK:{ok} FAIL:{len(self.failures)} ERR:{len(self.errors)} SKIP:{len(self.skipped)}"
        )
        if label:
            msg += f" | {label[:45]:<45}"
        sys.stdout.write(msg)
        sys.stdout.flush()

    def startTest(self, test: unittest.TestCase) -> None:
        super().startTest(test)
        self._current_status = "OK"

    def addSuccess(self, test: unittest.TestCase) -> None:
        super().addSuccess(test)
        self._current_status = "OK"
        self.module_stats[self._module_name(test)]["ok"] += 1

    def addFailure(self, test: unittest.TestCase, err) -> None:
        super().addFailure(test, err)
        self._current_status = "FAIL"
        self.module_stats[self._module_name(test)]["fail"] += 1

    def addError(self, test: unittest.TestCase, err) -> None:
        super().addError(test, err)
        self._current_status = "ERR"
        self.module_stats[self._module_name(test)]["err"] += 1

    def addSkip(self, test: unittest.TestCase, reason: str) -> None:
        super().addSkip(test, reason)
        self._current_status = "SKIP"
        self.module_stats[self._module_name(test)]["skip"] += 1

    def stopTest(self, test: unittest.TestCase) -> None:
        super().stopTest(test)
        self.done += 1
        name = test.id().split(".")[-1]
        self.records.append((self._module_name(test), name, self._current_status))
        self._render(name)


def _flatten_tests(suite: unittest.TestSuite) -> list[unittest.TestCase]:
    out: list[unittest.TestCase] = []
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            out.extend(_flatten_tests(item))
        else:
            out.append(item)
    return out


def _print_summary(result: _ProgressResult, elapsed: float) -> None:
    sys.stdout.write("\n\n")
    print("=== Resume par module ===")
    for mod in sorted(result.module_stats.keys()):
        st = result.module_stats[mod]
        total_mod = st["ok"] + st["fail"] + st["err"] + st["skip"]
        taux = (st["ok"] / total_mod * 100.0) if total_mod else 0.0
        print(
            f"  {mod:<30} {taux:6.1f}%  "
            f"(OK={st['ok']}, FAIL={st['fail']}, ERR={st['err']}, SKIP={st['skip']})"
        )

    if result.failures:
        print("\n=== Echecs (FAIL) ===")
        for test, tb in result.failures:
            print(f"\n--- {test.id()} ---\n{tb.strip()}")

    if result.errors:
        print("\n=== Erreurs (ERROR) ===")
        for test, tb in result.errors:
            print(f"\n--- {test.id()} ---\n{tb.strip()}")

    total_ok = len(result.records) - len(result.failures) - len(result.errors) - len(result.skipped)
    global_pct = (total_ok / result.total * 100.0) if result.total else 0.0
    print(
        f"\nScore global : {global_pct:.1f}% ({total_ok}/{result.total} OK) en {elapsed:.2f}s"
    )


def main() -> int:
    root = Path(__file__).resolve().parent
    tests_dir = root / "tests" if (root / "tests").is_dir() else root

    # Ajoute la racine au sys.path pour les imports de services/modèles
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=str(tests_dir), pattern="test_*.py")
    tests = _flatten_tests(suite)

    if not tests:
        print(f"Aucun fichier test_*.py trouve dans {tests_dir}")
        return 1

    print(f"Lancement de {len(tests)} tests depuis {tests_dir} ...")
    show_bar = sys.stdout.isatty()
    result = _ProgressResult(total=len(tests), show_bar=show_bar)

    start = time.perf_counter()
    for test in tests:
        test.run(result)
    elapsed = time.perf_counter() - start

    if not show_bar:
        for mod, name, status in result.records:
            print(f"[{status}] {mod}.{name}")

    _print_summary(result, elapsed)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())