import unittest
from unittest import mock

from danaco_diagnostic import kontrola_skladni as k


class TestRodzajuKontroli(unittest.TestCase):
    def test_rodzaj_z_rozszerzenia_i_wiersza_interpretera(self) -> None:
        przypadki = [
            ("a/b.json", b"{}", "json"), ("a/b.YAML", b"", "yaml"), ("b.yml", b"", "yaml"), ("b.toml", b"", "toml"), ("b.py", b"", "python"),
            ("b.sh", b"echo", "bash"), ("b.sh", b"#!/bin/sh\necho", "sh"), ("b.bash", b"echo", "bash"),
            ("deploy/danaco-config-deploy", b"#!/bin/bash\necho", "bash"), ("deploy/skrypt", b"#!/usr/bin/env bash\n", "bash"),
            ("sbin/narzedzie", b"#!/usr/bin/python3\nimport os\n", "python"), ("sbin/narzedzie", b"#!/usr/bin/env python3\n", "python"),
            ("sbin/dash", b"#!/bin/dash\n", "sh"), ("README.md", b"# x", None), ("bez-rozszerzenia", b"zwykly tekst", None),
            (".gitignore", b"/secrets/\n", None), ("b.service", b"[Unit]", None), ("sbin/perl", b"#!/usr/bin/perl\n", None), ("p", b"#!\n", None),
        ]
        for sciezka, tresc, oczekiwany in przypadki:
            with self.subTest(sciezka=sciezka, tresc=tresc):
                self.assertEqual(k.rodzaj_kontroli(sciezka, tresc), oczekiwany)


class TestKontroliSkladni(unittest.TestCase):
    def test_json_poprawny_i_z_bledem_w_wierszu(self) -> None:
        self.assertEqual(k.sprawdz("a.json", b'{"a": [1, 2]}'), {"rodzaj": "json", "ok": True})
        wynik = k.sprawdz("a.json", b'{\n  "a": 1,\n  "b": \n}')
        self.assertEqual((wynik["rodzaj"], wynik["ok"], wynik["wiersz"]), ("json", False, 4))
        self.assertIn("Expecting value", wynik["komunikat"])
        self.assertFalse(k.sprawdz("a.json", b"")["ok"])

    def test_yaml_poprawny_blad_i_wiele_dokumentow(self) -> None:
        self.assertTrue(k.sprawdz("a.yaml", b"a: 1\nb:\n  - x\n---\nc: 2\n")["ok"])
        wynik = k.sprawdz("a.yaml", b"a: 1\nb: [x\n")
        self.assertFalse(wynik["ok"])
        self.assertEqual(wynik["rodzaj"], "yaml")
        self.assertIn("wiersz", wynik)

    def test_yaml_bez_biblioteki_jest_pominiety_z_powodem(self) -> None:
        with mock.patch.dict("sys.modules", {"yaml": None}):
            wynik = k.sprawdz("a.yaml", b"a: [")
        self.assertTrue(wynik["ok"])
        self.assertEqual(wynik["pominieta"], "Plik YAML bez kontroli składni (brak pakietu python3-yaml).")

    def test_toml(self) -> None:
        self.assertTrue(k.sprawdz("a.toml", b'[a]\nb = "c"\n')["ok"])
        wynik = k.sprawdz("a.toml", b"[a\nb = 1\n")
        self.assertEqual((wynik["rodzaj"], wynik["ok"]), ("toml", False))

    def test_python(self) -> None:
        self.assertTrue(k.sprawdz("a.py", "def f():\n    return 'zażółć'\n".encode())["ok"])
        wynik = k.sprawdz("a.py", b"def f(:\n    pass\n")
        self.assertEqual((wynik["rodzaj"], wynik["ok"], wynik["wiersz"]), ("python", False, 1))
        self.assertTrue(k.sprawdz("narzedzie", b"#!/usr/bin/python3\nprint(1)\n")["ok"])

    def test_tresc_nie_jest_wykonywana(self) -> None:
        with mock.patch("builtins.exec") as wykonaj, mock.patch("builtins.eval") as oblicz:
            k.sprawdz("a.py", b"import os\nos.system('echo x')\n")
        wykonaj.assert_not_called()
        oblicz.assert_not_called()

    def test_przedrostek_powloki_jest_zdejmowany_tylko_z_poczatku_wiersza(self) -> None:
        """`.replace("bash: ", "")` psuło ścieżkę interpretera w komunikacie (`/usr/bin/bash: line 1` → `/usr/bin/line 1`) — A04-14."""
        przypadki = [
            ("bash: line 3: syntax error near unexpected token `fi'", "line 3: syntax error near unexpected token `fi'"),
            ("/usr/bin/bash: line 1: unexpected EOF", "line 1: unexpected EOF"),
            ("sh: 3: Syntax error: \"(\" unexpected", "3: Syntax error: \"(\" unexpected"),
            ("/bin/dash: 2: Syntax error: end of file unexpected", "2: Syntax error: end of file unexpected"),
            ("bash: line 2: a\nbash: line 5: b", "line 2: a\nline 5: b"),
            ("line 3: /home/x/bash: nie ma takiego pliku", "line 3: /home/x/bash: nie ma takiego pliku"),
            ("komunikat bez przedrostka", "komunikat bez przedrostka"),
        ]
        for opis, oczekiwany in przypadki:
            with self.subTest(opis=opis):
                self.assertEqual(k.bez_przedrostka_powloki(opis), oczekiwany)

    def test_skrypty_bash_i_sh(self) -> None:
        self.assertTrue(k.sprawdz("a.sh", b"#!/bin/bash\nif true; then echo ok; fi\n")["ok"])
        wynik = k.sprawdz("a.sh", b"#!/bin/bash\nif true; then echo ok\n")
        self.assertEqual((wynik["rodzaj"], wynik["ok"]), ("bash", False))
        self.assertIn("syntax error", wynik["komunikat"])
        self.assertFalse(k.sprawdz("a.sh", b"#!/bin/sh\nfi\n")["ok"])

    def test_skrypt_nie_jest_wykonywany_przez_kontrole(self) -> None:
        wynik = k.sprawdz("a.sh", b"#!/bin/bash\ntouch /nie/ma/takiego/katalogu/znacznik\n")
        self.assertTrue(wynik["ok"])

    def test_brak_powloki_to_kontrola_pominieta(self) -> None:
        with mock.patch.object(k.shutil, "which", return_value=None):
            wynik = k.sprawdz("a.sh", b"if\n")
        self.assertEqual((wynik["ok"], "powłoki" in wynik["pominieta"]), (True, True))

    def test_kodowanie_i_bajt_zerowy_dla_kazdego_rodzaju_pliku(self) -> None:
        for sciezka in ("a.md", "a.json", "bez"):
            with self.subTest(sciezka=sciezka):
                self.assertFalse(k.sprawdz(sciezka, b"a\x00b")["ok"])
                self.assertFalse(k.sprawdz(sciezka, b"\xff\xfe")["ok"])
        self.assertEqual(k.sprawdz("a.md", "Zażółć gęślą jaźń\n".encode()), {"rodzaj": None, "ok": True})
