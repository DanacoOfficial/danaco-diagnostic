"""Zapis atomowy plików stanu: plik tymczasowy powstaje pod nową nazwą i nie podąża za dowiązaniem podstawionym w jej miejscu;
treść jest zsynchronizowana z dyskiem przed podmianą nazwy, a wpis katalogu po niej."""

import os
import stat
from pathlib import Path
from typing import Any, cast
from unittest import mock

from danaco_diagnostic.pliki import zapisz_atomowo
from danaco_diagnostic.rdzen import pliki

from .podstawa import PrzypadekZKatalogiem


class TestZapisuAtomowego(PrzypadekZKatalogiem):
    def test_fsync_pliku_przed_podmiana_i_katalogu_po_niej(self) -> None:
        kolejnosc: list[str] = []
        prawdziwy_fsync, prawdziwy_replace = os.fsync, os.replace
        katalog_fd = os.open(self.katalog, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, katalog_fd)

        def fsync(fd: int) -> None:
            kolejnosc.append("fsync-katalogu" if fd == katalog_fd else "fsync-pliku")
            prawdziwy_fsync(fd)

        def replace(*argumenty: Any, **opcje: Any) -> None:
            kolejnosc.append("podmiana")
            prawdziwy_replace(*argumenty, **opcje)

        with mock.patch.object(pliki.os, "fsync", side_effect=fsync), mock.patch.object(pliki.os, "replace", side_effect=replace):
            pliki.zapisz_atomowo_w_katalogu(katalog_fd, "plik.json", "treść", 0o600)
        self.assertEqual(kolejnosc, ["fsync-pliku", "podmiana", "fsync-katalogu"])
        self.assertEqual((self.katalog / "plik.json").read_text(encoding="utf-8"), "treść")

    def test_katalog_otwarty_jako_o_path_jest_synchronizowany_przez_zwykly_deskryptor(self) -> None:
        """Eksplorator i zapis konfiguracji przekazują katalog otwarty `O_PATH`, na którym `fsync` daje EBADF — zapis nie może się przez to wywrócić."""
        katalog_fd = os.open(self.katalog, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        self.addCleanup(os.close, katalog_fd)
        i_node_katalogu = os.fstat(katalog_fd).st_ino
        zsynchronizowane: list[int] = []
        prawdziwy_fsync = os.fsync

        def fsync(fd: int) -> None:
            prawdziwy_fsync(fd)  # EBADF dla O_PATH leci stąd
            zsynchronizowane.append(os.fstat(fd).st_ino)

        with mock.patch.object(pliki.os, "fsync", side_effect=fsync):
            pliki.zapisz_atomowo_w_katalogu(katalog_fd, "plik.json", b"x", 0o600)
        self.assertEqual((self.katalog / "plik.json").read_bytes(), b"x")
        self.assertIn(i_node_katalogu, zsynchronizowane)
        self.assertEqual(sorted(p.name for p in self.katalog.iterdir()), ["plik.json"])

    def test_zapisz_atomowo_synchronizuje_takze_katalog_otwarty_samodzielnie(self) -> None:
        with mock.patch.object(pliki.os, "fsync", wraps=os.fsync) as fsync:
            zapisz_atomowo(self.katalog / "a" / "plik.json", b"x", 0o600)
        self.assertEqual(fsync.call_count, 2)
        self.assertEqual(sorted(p.name for p in (self.katalog / "a").iterdir()), ["plik.json"])

    def test_zapis_tworzy_plik_z_prawami_i_katalogi_nadrzedne(self) -> None:
        cel = self.katalog / "a" / "b" / "plik.json"
        zapisz_atomowo(cel, "treść", 0o600)
        self.assertEqual(cel.read_text(encoding="utf-8"), "treść")
        self.assertEqual(stat.S_IMODE(cel.stat().st_mode), 0o600)
        zapisz_atomowo(cel, b"nowa", 0o640)
        self.assertEqual((cel.read_bytes(), stat.S_IMODE(cel.stat().st_mode)), (b"nowa", 0o640))
        self.assertEqual([p.name for p in cel.parent.iterdir()], ["plik.json"])

    def test_dowiazanie_pod_dawna_przewidywalna_nazwa_tymczasowa_nie_przekierowuje_zapisu(self) -> None:
        obcy = self.katalog / "obcy.txt"
        obcy.write_text("cudzy", encoding="utf-8")
        cel = self.katalog / "plik.json"
        os.symlink(obcy, self.katalog / f".plik.json.{os.getpid()}.tmp")
        zapisz_atomowo(cel, "moja treść", 0o600)
        self.assertEqual(obcy.read_text(encoding="utf-8"), "cudzy")
        self.assertEqual(cel.read_text(encoding="utf-8"), "moja treść")
        self.assertFalse(cel.is_symlink())

    def test_dowiazanie_w_miejscu_pliku_docelowego_jest_zastapione_a_nie_zapisane_przez(self) -> None:
        obcy = self.katalog / "obcy.txt"
        obcy.write_text("cudzy", encoding="utf-8")
        cel = self.katalog / "plik.json"
        os.symlink(obcy, cel)
        zapisz_atomowo(cel, "moja treść", 0o600)
        self.assertEqual(obcy.read_text(encoding="utf-8"), "cudzy")
        self.assertEqual((cel.read_text(encoding="utf-8"), cel.is_symlink()), ("moja treść", False))

    def test_nieudany_zapis_nie_zostawia_pliku_tymczasowego(self) -> None:
        cel = self.katalog / "plik.json"
        with self.assertRaises(TypeError):
            zapisz_atomowo(cel, cast(Any, 5), 0o600)
        self.assertEqual(list(Path(self.katalog).glob(".plik.json*")), [])
