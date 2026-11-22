# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Nakładka kandydata konfiguracji: dowiązania w katalogu miejsca nie przenoszą zapisu kandydata poza kopię roboczą."""

import os
import shutil

from danaco_diagnostic import config_overlay

from .test_config_write import SCIEZKA_MIEJSCA, PodstawaZapisu


class TestZapisuKandydata(PodstawaZapisu):
    def kopia_miejsca(self, kopia):
        return kopia / "danaco-diagnostic" / "asystent"

    def test_plik_miejsca_bedacy_dowiazaniem_zostaje_zastapiony_a_cel_nietkniety(self) -> None:
        obcy = self.katalog / "obcy.json"
        obcy.write_text("cudzy", encoding="utf-8")
        plik = self.s.korzen / SCIEZKA_MIEJSCA / "profile.json"
        plik.unlink()
        os.symlink(obcy, plik)
        with config_overlay.nakladka(self.s.u, "diagnostic", "asystent", {"profile.json": "{\"kandydat\": true}"}) as (kopia, _):
            zapisany = self.kopia_miejsca(kopia) / "profile.json"
            self.assertFalse(zapisany.is_symlink())
            self.assertEqual(zapisany.read_text(encoding="utf-8"), "{\"kandydat\": true}")
        self.assertEqual(obcy.read_text(encoding="utf-8"), "cudzy")

    def test_katalog_tresci_bedacy_dowiazaniem_zostaje_zastapiony_kopia_a_cel_nietkniety(self) -> None:
        obca_tresc = self.katalog / "obca-tresc"
        obca_tresc.mkdir()
        (obca_tresc / "styl.md").write_text("cudzy styl", encoding="utf-8")
        (obca_tresc / "zasady.md").write_text("cudze zasady", encoding="utf-8")
        tresc = self.s.korzen / SCIEZKA_MIEJSCA / "tresc"
        shutil.rmtree(tresc)
        os.symlink(obca_tresc, tresc)
        with config_overlay.nakladka(self.s.u, "diagnostic", "asystent", {"tresc/styl.md": "styl kandydata"}) as (kopia, _):
            katalog = self.kopia_miejsca(kopia) / "tresc"
            self.assertFalse(katalog.is_symlink())
            self.assertEqual((katalog / "styl.md").read_text(encoding="utf-8"), "styl kandydata")
            self.assertEqual((katalog / "zasady.md").read_text(encoding="utf-8"), "cudze zasady")
        self.assertEqual((obca_tresc / "styl.md").read_text(encoding="utf-8"), "cudzy styl")

    def test_katalog_tresci_bedacy_dowiazaniem_wzglednym_jest_rozwiazany_wzgledem_oryginalu(self) -> None:
        obca_tresc = self.katalog / "obca-tresc"
        obca_tresc.mkdir()
        (obca_tresc / "zasady.md").write_text("cudze zasady", encoding="utf-8")
        tresc = self.s.korzen / SCIEZKA_MIEJSCA / "tresc"
        shutil.rmtree(tresc)
        os.symlink(os.path.relpath(obca_tresc, tresc.parent), tresc)
        with config_overlay.nakladka(self.s.u, "diagnostic", "asystent", {"tresc/styl.md": "styl kandydata"}) as (kopia, _):
            katalog = self.kopia_miejsca(kopia) / "tresc"
            self.assertFalse(katalog.is_symlink())
            self.assertEqual((katalog / "styl.md").read_text(encoding="utf-8"), "styl kandydata")
            self.assertEqual((katalog / "zasady.md").read_text(encoding="utf-8"), "cudze zasady")
        self.assertFalse((obca_tresc / "styl.md").exists())

    def test_obok_kopii_sa_dowiazania_do_sasiednich_repozytoriow(self) -> None:
        sasiad = self.s.korzen / "danaco-system-prompt-config"
        sasiad.mkdir(exist_ok=True)
        (sasiad / "instrukcja.md").write_text("oryginal", encoding="utf-8")
        with config_overlay.nakladka(self.s.u, "diagnostic", "asystent", {}) as (kopia, _):
            obok = kopia.parent / "danaco-system-prompt-config"
            self.assertTrue(obok.is_symlink())
            self.assertEqual((obok / "instrukcja.md").read_text(encoding="utf-8"), "oryginal")

    def test_plik_sasiedniego_repozytorium_jest_zmieniany_tylko_w_kopii(self) -> None:
        sasiad = self.s.korzen / "danaco-system-prompt-config"
        sasiad.mkdir(exist_ok=True)
        (sasiad / "instrukcja.md").write_text("oryginal", encoding="utf-8")
        (sasiad / "inna.md").write_text("inna", encoding="utf-8")
        with config_overlay.nakladka(self.s.u, "diagnostic", "asystent", {}, {"danaco-system-prompt-config/instrukcja.md": "kandydat"}) as (kopia, _):
            obok = kopia.parent / "danaco-system-prompt-config"
            self.assertFalse(obok.is_symlink())
            self.assertEqual((obok / "instrukcja.md").read_text(encoding="utf-8"), "kandydat")
            self.assertEqual((obok / "inna.md").read_text(encoding="utf-8"), "inna")
        self.assertEqual((sasiad / "instrukcja.md").read_text(encoding="utf-8"), "oryginal")

    def test_sciezka_poza_katalogiem_miejsca_jest_odrzucona(self) -> None:
        for sciezka in ("../inne.json", "/etc/passwd", "tresc/../../x"):
            with self.subTest(sciezka=sciezka), self.assertRaises(config_overlay.BladAkcji), config_overlay.nakladka(self.s.u, "diagnostic", "asystent", {sciezka: "x"}):
                pass
