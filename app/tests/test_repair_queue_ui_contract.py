# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Zgodność interfejsu kolejki napraw z usługą: stany, powody wycofania, przygotowawcy i akcje, których używa strona (komponent `repair-queue`)."""

import re
import unittest
from pathlib import Path

from danaco_diagnostic import repair_queue, repair_queue_actions
from danaco_diagnostic.settings import PRZYGOTOWAWCY_KOLEJKI

from .test_repair_queue import T0, PodstawaKolejki

SZABLON = Path(__file__).resolve().parent.parent / "template" / "components"
MODEL = (SZABLON / "repair-queue" / "repair-queue-model.js").read_text(encoding="utf-8")
WIDOK = (SZABLON / "repair-queue" / "repair-queue.js").read_text(encoding="utf-8")
LADOWANIE = (SZABLON / "repair-center" / "repair-center-loading.js").read_text(encoding="utf-8")
OKNO = (SZABLON / "repair-window" / "repair-window.js").read_text(encoding="utf-8")


def _klucze_obiektu(tekst: str, nazwa: str) -> dict[str, str]:
    """Pary klucz → wartość tekstowa z literału `export const NAZWA = { … };` modelu (klucze bez cudzysłowu albo w cudzysłowie)."""
    blok = re.search(rf"export const {nazwa} = \{{(.*?)\n?\}};", tekst, re.S)
    assert blok, nazwa
    return {k.strip('"'): v for k, v in re.findall(r'("?[\w-]+"?): "([^"]*)"', blok.group(1))}


class RepairQueueUiContract(unittest.TestCase):
    def test_states_in_the_page_are_the_states_of_the_service(self) -> None:
        etykiety = _klucze_obiektu(MODEL, "ETYKIETY_STANOW_KOLEJKI")
        self.assertEqual(list(etykiety), list(repair_queue.STANY))
        for stan, tekst in etykiety.items():
            self.assertEqual(tekst.lower(), repair_queue.ETYKIETY_STANOW[stan], stan)
        for nazwa in ("POZIOMY_STANOW_KOLEJKI", "OPISY_STANOW_KOLEJKI"):
            self.assertEqual(sorted(_klucze_obiektu(MODEL, nazwa)), sorted(repair_queue.STANY), nazwa)
        self.assertIn(f'export const STANY_KOLEJKI = {list(repair_queue.STANY)!r}'.replace("'", '"'), MODEL)

    def test_every_preparer_of_the_service_has_a_polish_name_in_the_page(self) -> None:
        nazwy = _klucze_obiektu(MODEL, "NAZWY_PRZYGOTOWAWCOW")
        self.assertEqual(sorted(nazwy), sorted(PRZYGOTOWAWCY_KOLEJKI))
        self.assertTrue(all(len(n) > 8 for n in nazwy.values()))

    def test_withdrawal_reasons_of_the_service_have_labels(self) -> None:
        etykiety = _klucze_obiektu(MODEL, "ETYKIETY_POWODOW_WYCOFANIA")
        for powod in (repair_queue.POWOD_ODRZUCENIA, repair_queue.POWOD_WYGASNIECIA, repair_queue.POWOD_ZNIKNIECIA, repair_queue.POWOD_WYLACZENIA):
            self.assertIn(powod, etykiety)

    def test_page_uses_the_actions_and_fields_the_service_accepts(self) -> None:
        for akcja in repair_queue_actions.AKCJE:
            self.assertIn(f'"{akcja}"', WIDOK, akcja)
        self.assertIn("queue_id: p.id", WIDOK)
        self.assertIn('tryb: "bulk"', WIDOK)
        self.assertIn("queue_id", OKNO)
        self.assertIn("kolejka: p.id", LADOWANIE)
        self.assertIn("bulk", repair_queue.TRYBY_ZATWIERDZENIA)

    def test_model_does_not_import_anything(self) -> None:
        self.assertIsNone(re.search(r"^import ", MODEL, re.M), "model jest czysty: bez importów i bez DOM")
        self.assertNotIn("document.", MODEL)


class RepairQueueSectionShape(PodstawaKolejki):
    def test_section_of_the_service_has_the_fields_the_page_reads(self) -> None:
        self.pierwsza()
        sekcja = repair_queue.sekcja_stanu(self.u, T0 + 1)
        self.assertIs(sekcja["enabled"], True)
        for pole in ("ready", "running", "recent", "preparers"):
            self.assertIn(pole, sekcja)
        pozycja = sekcja["ready"][0]
        for pole in ("id", "server", "action", "target", "name", "problem", "kind", "plan", "state", "prepared_at", "updated_at", "attempt", "approval", "run", "undo_run", "withdrawn_reason"):
            self.assertIn(pole, pozycja, pole)
        for pole in ("command", "verify", "undo", "risk", "risk_reason", "preconditions"):
            self.assertIn(pole, pozycja["plan"], pole)
        self.assertEqual({k for p in sekcja["preparers"] for k in p}, {"id", "enabled", "default_enabled", "overridden"})

    def test_disabled_section_is_recognised_by_the_page(self) -> None:
        wylaczona = repair_queue.sekcja_stanu(self.u, T0, wlaczona=False)
        self.assertIs(wylaczona["enabled"], False)
        self.assertEqual((wylaczona["ready"], wylaczona["running"], wylaczona["recent"]), ([], [], []))


if __name__ == "__main__":
    unittest.main()
