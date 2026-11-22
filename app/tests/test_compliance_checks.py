# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

from danaco_diagnostic import compliance_checks as cc
from danaco_diagnostic import external_checks

from .base import PrzypadekZKatalogiem
from .management_helpers import polecenie_wewnetrzne

NOW = datetime(2026, 10, 25, 12, 0, tzinfo=timezone.utc)


class TestConfigCompliance(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.calls: list[list[str]] = []
        self.results: dict[str, tuple[int, str]] = {}
        self.fingerprints: list[dict] = []
        self.k = self.kontekst(teraz=NOW, wykonawca=self.executor)
        self.root = self.k.ustawienia.danaco_config.korzen
        for name in ("file-names-check.py", "identifiers-check.py"):
            self.write(self.root / "danaco-server-config" / "tests" / name, "# validator\n")
        self.write(self.root / "danaco-code-cli-config" / "variables" / "build_variables.py", "# generator\n")
        self.write(self.root / "danaco-code-cli-config" / "variables" / "code-cli-variables.json", json.dumps({"code_cli_version": "2.1.308", "variables": {}}))

    @staticmethod
    def write(path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def executor(self, argv: list[str], limit_s: float) -> tuple[int, str]:
        inner = polecenie_wewnetrzne(argv)
        self.calls.append(inner)
        if "-c" in inner:
            return 0, json.dumps(self.fingerprints) + "\n"
        for fragment, result in self.results.items():
            if any(fragment in a for a in inner):
                return result
        return 0, ""

    def states(self) -> dict[str, str]:
        return {c["klucz"]: c["stan"] for c in cc.collect(self.k, self.k.ustawienia, NOW.timestamp())}

    @staticmethod
    def make_profile(name: str, version: str = "2.1.308", schema: int = 1) -> dict:
        return {"profile": name, "schema_version": schema, "fingerprint": {"schema_version": schema, "code_cli_version": version}}

    def test_everything_compliant(self) -> None:
        self.fingerprints = [self.make_profile("a/b"), self.make_profile("c/d")]
        self.assertEqual(self.states(), {"names-files": "ok", "names-identifiers": "ok", "isolation": "ok", "variables": "ok", "launch-fingerprint": "ok"})

    def test_names_and_isolation_violations_are_errors_with_text(self) -> None:
        self.fingerprints = [self.make_profile("a/b")]
        self.results = {"file-names-check.py": (1, "naruszenie: x_y.py człon polski\n"),
                        "danaco-model-isolation-check": (1, "NIEZGODNE sudo: konto z NOPASSWD\nZGODNE groups: ok\n")}
        checks = {c["klucz"]: c for c in cc.collect(self.k, self.k.ustawienia, NOW.timestamp())}
        self.assertEqual((checks["names-files"]["stan"], checks["isolation"]["stan"], checks["names-identifiers"]["stan"]), ("blad", "blad", "ok"))
        self.assertIn("x_y.py", checks["names-files"]["tekst"])
        self.assertIn("NIEZGODNE sudo", checks["isolation"]["tekst"])

    def test_variables_index_mismatch(self) -> None:
        self.fingerprints = [self.make_profile("a/b")]
        self.results = {"build_variables.py": (1, "plik nieaktualny wobec wykazu\n")}
        self.assertEqual(self.states()["variables"], "blad")

    def test_fingerprint_with_other_version_or_no_files_is_error(self) -> None:
        self.fingerprints = [self.make_profile("a/b"), self.make_profile("c/d", version="2.1.301")]
        check = {c["klucz"]: c for c in cc.collect(self.k, self.k.ustawienia, NOW.timestamp())}["launch-fingerprint"]
        self.assertEqual(check["stan"], "blad")
        self.assertIn("c/d", check["tekst"])
        self.fingerprints = []
        self.assertEqual(self.states()["launch-fingerprint"], "blad")

    def test_fingerprint_with_other_schema_inside_section_is_error(self) -> None:
        wrong = self.make_profile("a/b")
        wrong["fingerprint"]["schema_version"] = 2
        self.fingerprints = [wrong]
        self.assertEqual(self.states()["launch-fingerprint"], "blad")

    def test_missing_validator_is_warning_not_failure(self) -> None:
        (self.root / "danaco-server-config" / "tests" / "identifiers-check.py").unlink()
        self.fingerprints = [self.make_profile("a/b")]
        self.assertEqual(self.states()["names-identifiers"], "uwaga")

    def test_monitor_writes_file_readable_by_panel_and_keeps_interval(self) -> None:
        self.fingerprints = [self.make_profile("a/b")]
        clock = [NOW.timestamp()]
        monitor = cc.Monitor(self.k.ustawienia, lambda: self.k, clock=lambda: clock[0])
        self.assertTrue(monitor.step())
        self.assertFalse(monitor.step())
        clock[0] += cc.INTERVAL_S + 1
        self.assertTrue(monitor.step())
        path = external_checks.katalog(self.k.ustawienia) / cc.FILE
        path.chmod(0o644)
        result = external_checks.wczytaj(path, clock[0] + 10)
        self.assertIsNone(result["blad"])
        self.assertEqual(result["zrodlo"], "danaco-config-rules")
        self.assertEqual(sorted(c["klucz"] for c in result["kontrole"]), ["isolation", "launch-fingerprint", "names-files", "names-identifiers", "variables"])

    def test_no_config_repository_means_no_file(self) -> None:
        for path in sorted(self.root.rglob("*"), reverse=True):
            path.rmdir() if path.is_dir() else path.unlink()
        self.root.rmdir()
        monitor = cc.Monitor(self.k.ustawienia, lambda: self.k, clock=lambda: NOW.timestamp())
        self.assertFalse(monitor.step())


if __name__ == "__main__":
    unittest.main()
