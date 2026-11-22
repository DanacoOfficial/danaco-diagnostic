# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Obszar „Agenci i konta modelu” (P5.c): odczyt podagentów, zużycia, historii, kont modelu (bez treści tokenów), znaczników i zakresów."""
"""Obszar „Agenci i konta modelu” (nadzór): odczyt podagentów, zużycia, historii, kont modelu (bez treści tokenów), znaczników i zakresów."""

import json
import os
import subprocess
import unittest
from pathlib import Path

from danaco_diagnostic import model_agents as A
from danaco_diagnostic.management_reads import ODCZYTY

from .base import PrzypadekZKatalogiem

SESJA = "bea3481d-1b9f-49e5-86d7-5b4c512cffb1"


def wiersz(dane: dict) -> str:
    return json.dumps(dane, separators=(",", ":")) + "\n"


class TestZuzycie(unittest.TestCase):
    def test_suma_wynikow_i_przebieg_w_toku(self):
        wiersze = [
            wiersz({"type": "assistant", "message": {"id": "m1", "usage": {"output_tokens": 5}}}),
            wiersz({"type": "result", "usage": {"input_tokens": 10, "output_tokens": 20, "cache_read_input_tokens": 300}, "total_cost_usd": 0.5, "num_turns": 3}),
            wiersz({"type": "assistant", "message": {"id": "m2", "usage": {"output_tokens": 7, "cache_creation_input_tokens": 9}}}),
            wiersz({"type": "assistant", "message": {"id": "m2", "usage": {"output_tokens": 7, "cache_creation_input_tokens": 9}}}),
            "nie json\n",
            wiersz({"type": "user", "message": {"content": "tajne"}}),
        ]
        z = A.policz_zuzycie(wiersze)
        self.assertEqual((z["wejscie"], z["wyjscie"], z["cache_odczyt"], z["cache_zapis"]), (10, 27, 300, 9))
        self.assertEqual((z["tury"], z["przebiegi"], z["koszt_usd"], z["w_toku"]), (4, 1, 0.5, True))

    def test_pusty_przebieg(self):
        z = A.policz_zuzycie([])
        self.assertEqual((z["tury"], z["wyjscie"], z["w_toku"]), (0, 0, False))


class TestOdczyt(PrzypadekZKatalogiem):
    def setUp(self):
        super().setUp()
        k = self.katalog
        self.zrodla = A.Zrodla(konta=k / "accounts", tokeny=k / "tokeny", stan_kont=k / "timeout-accounts.json", znaczniki=k / "znaczniki")
        agent = k / "accounts" / "admin" / "agenci-w-tle" / SESJA / "063"
        agent.mkdir(parents=True)
        (agent / "agent.json").write_text(json.dumps({
            "nr": 63, "sesja": SESJA, "typ": "wykonawca", "miejsce": "danaco-official/podagent-wykonawca-admin", "model": "claude-opus-5-5",
            "opis": "x" * 1000, "stan": "pracuje", "start": "2026-10-14T10:00:00Z", "koniec": None, "konto_systemowe": "admin", "uid": 1001,
            "konto_modelu": "konto-3", "tur": 0, "pid_procesu": os.getpid(), "zadanie": "pełne zlecenie nie trafia do odczytu"}), encoding="utf-8")
        (agent / "przebieg.jsonl").write_text(wiersz({"type": "result", "usage": {"output_tokens": 11}, "num_turns": 2}), encoding="utf-8")
        martwy = agent.parent / "064"
        martwy.mkdir()
        (martwy / "agent.json").write_text(json.dumps({"nr": 64, "sesja": SESJA, "stan": "pracuje", "pid_procesu": 2 ** 22 + 11, "konto_modelu": "konto-5"}), encoding="utf-8")
        (martwy / "zatrzymaj").write_text("", encoding="utf-8")
        (k / "accounts" / "admin" / "agenci-w-tle" / "dziennik.jsonl").write_text(
            wiersz({"czas": "2026-10-14T10:00:01Z", "zdarzenie": "przebieg", "sesja": SESJA, "nr": 63, "konto_modelu": "konto-3", "kod": 0, "wznowienie": False})
            + wiersz({"czas": "2026-10-14T10:05:00Z", "zdarzenie": "przebieg", "sesja": SESJA, "nr": 64, "konto_modelu": "konto-5", "kod": 1, "wznowienie": True}), encoding="utf-8")
        (k / "tokeny").mkdir()
        for nazwa in ("konto-1", "konto-3", "README.md"):
            (k / "tokeny" / nazwa).write_text("WARTOSC-TOKENU-NIE-DO-ODCZYTU", encoding="utf-8")
        (k / "timeout-accounts.json").write_text(json.dumps({"accounts": {"account-1": {"state": "limited", "util_5h": 0.0, "util_7d": 1.0, "checked_at": 1791974300},
                                                               "account-3": {"state": "ok", "util_5h": 0.13, "util_7d": 0.41},
                                                               "account-9": {"state": "error"}}, "host": "danaco-server", "version": 1,
                                                  "stale": False, "updated_at": 1791974361}), encoding="utf-8")
        (k / "znaczniki").mkdir()
        (k / "znaczniki" / "danaco-agent-danaco-official-asystent-0123abcd").write_text(json.dumps({
            "zakres": "danaco-agent-danaco-official-asystent-0123abcd", "konto": "danaco-nexus-agent", "miejsce": "danaco-official/asystent",
            "zawsze_odblokowane": True, "pochodzenie": "panel", "pid": os.getpid()}), encoding="utf-8")
        (k / "znaczniki" / ".danaco-agent-x.tmp").write_text("{}", encoding="utf-8")

    def systemctl(self, polecenie, **_):
        self.assertEqual(polecenie[:2], ["systemctl", "list-units"])
        return subprocess.CompletedProcess(polecenie, 0, stdout="danaco-agent-danaco-official-asystent-0123abcd.scope loaded active running Sesja Code CLI\n", stderr="")

    def test_calosc(self):
        d = A.zbierz(self.zrodla, self.systemctl)
        agenci = {a["nr"]: a for a in d["agenci"]}
        self.assertEqual(agenci[63]["stan_widoczny"], "pracuje")
        self.assertTrue(agenci[63]["proces_dziala"])
        self.assertLessEqual(len(agenci[63]["opis"]), A.MAKS_TEKSTU)
        self.assertNotIn("zadanie", agenci[63])
        self.assertEqual(agenci[63]["zuzycie"]["wyjscie"], 11)
        self.assertEqual(agenci[64]["stan_widoczny"], "bez-procesu")
        self.assertTrue(agenci[64]["zatrzymanie_zlecone"])
        self.assertEqual(d["podsumowanie"]["pracuje"], 1)
        self.assertEqual(d["podsumowanie"]["bez_procesu"], 1)
        self.assertEqual(d["podsumowanie"]["pracuja_na_kontach_modelu"], {"konto-3": 1})
        self.assertEqual([w["nr"] for w in d["historia"]], [64, 63])
        konta = {k["nazwa"]: k for k in d["konta_modelu"]["konta"]}
        # Nazwy kont pochodzą wyłącznie ze stanu bramy API: katalog tokenów (nieczytelny dla panelu) nie jest otwierany.
        self.assertEqual(sorted(konta), ["account-1", "account-3", "account-9"])
        self.assertTrue(all(k["w_rejestrze"] for k in konta.values()))
        self.assertEqual(konta["account-1"]["zmieniono"], "2026-10-14T10:38:20Z")
        self.assertIsNone(konta["account-3"]["zmieniono"])
        self.assertEqual(konta["account-3"]["stan_opis"], "dostępne")
        self.assertTrue(d["konta_modelu"]["rejestr_dostepny"])
        self.assertNotIn("WARTOSC-TOKENU", json.dumps(d, ensure_ascii=False))
        self.assertEqual(len(d["znaczniki"]), 1)
        self.assertEqual(d["znaczniki"][0]["pochodzenie"], "panel")
        self.assertTrue(d["znaczniki"][0]["proces_dziala"])
        self.assertEqual(d["systemd"]["zakresy"][0]["nazwa"], "danaco-agent-danaco-official-asystent-0123abcd")

    def test_brak_zrodel(self):
        puste = A.Zrodla(konta=self.katalog / "brak", tokeny=self.katalog / "brak", stan_kont=self.katalog / "brak.json", znaczniki=self.katalog / "brak")
        d = A.zbierz(puste, lambda *a, **k: subprocess.CompletedProcess(a, 1, stdout="", stderr="Failed to connect to bus"))
        self.assertEqual((d["agenci"], d["historia"], d["znaczniki"]), ([], [], []))
        self.assertFalse(d["konta_modelu"]["rejestr_dostepny"])
        self.assertFalse(d["systemd"]["dostepne"])

    def test_zuzycie_z_pamieci_po_rozmiarze(self):
        plik = self.katalog / "accounts" / "admin" / "agenci-w-tle" / SESJA / "063" / "przebieg.jsonl"
        pierwszy = A.zuzycie_przebiegu(plik)
        self.assertIs(A.zuzycie_przebiegu(plik), pierwszy)
        with open(plik, "a", encoding="utf-8") as strumien:
            strumien.write(wiersz({"type": "result", "usage": {"output_tokens": 4}, "num_turns": 1}))
        self.assertEqual(A.zuzycie_przebiegu(plik)["wyjscie"], 15)

    def test_odczyt_zarejestrowany(self):
        self.assertIs(ODCZYTY["agenci-modelu"], A.odczytaj)
        self.assertEqual(A.zrodla_serwera("danaco-nexus").konta, Path("/danaco-nexus/danaco-cache/accounts"))


if __name__ == "__main__":
    unittest.main()
