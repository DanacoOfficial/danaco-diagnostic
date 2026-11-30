# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import ast
import json
import stat
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import repair_queue as kn
from danaco_diagnostic import settings as modul_ustawien
from danaco_diagnostic.log import Dziennik
from danaco_diagnostic.repair_queue import Propozycja
from danaco_diagnostic.authentication import BladAkcji

from .base import PrzypadekZKatalogiem, ustawienia_probne

T0 = 1_790_000_000.0
KOD = Path(__file__).resolve().parent.parent / "danaco_diagnostic"


def plan(**pola: Any) -> dict[str, Any]:
    return {
        "command": "systemctl start danaco-x.service", "preconditions": ["usługa nadal w stanie failed"],
        "verify": [{"name": "ActiveState", "expected": "active", "settle_s": 0, "deadline_s": 30}],
        "undo": {"action": "zatrzymaj-usluge", "target": {"jednostka": "danaco-x.service"}, "description": "Zatrzymanie usługi."},
        "risk": "niskie", "risk_reason": "usługa i tak nie działa", **pola,
    }


def propozycja(jednostka: str = "danaco-x.service", **pola: Any) -> Propozycja:
    domyslne: dict[str, Any] = {
        "preparer": "service_start", "server": "danaco-nexus", "action": "uruchom-usluge", "target": {"jednostka": jednostka}, "name": "Uruchom usługę",
        "problem": f"Usługa {jednostka} zatrzymała się.", "kind": "usluga", "plan": plan(), "alarm_id": f"usluga:{jednostka}:ostrzezenie", "cause": "exit-code",
    }
    domyslne.update(pola)
    return Propozycja(**domyslne)


class PodstawaKolejki(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(self.katalog, repair_queue={"enabled": True})
        self.wpisy: list[tuple[int, str]] = []
        self.dziennik = Dziennik(wyslij=lambda poziom, tekst: self.wpisy.append((poziom, tekst)))
        self.dziennik.ustaw_katalog_akcji(self.katalog / "logi")
        zalozenie = mock.patch("danaco_diagnostic.repair_queue.dziennik", self.dziennik)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)

    def zdarzenia(self, nazwa: str | None = None) -> list[dict[str, Any]]:
        return [w for w in reversed(self.dziennik.ostatnie_akcje(200)) if nazwa is None or w.get("zdarzenie") == nazwa]

    def uzgodnij(self, propozycje: list[Propozycja], teraz: float = T0, uruchomione: set[str] | None = None, wylaczone: set[str] | None = None) -> kn.Uzgodnienie:
        return kn.uzgodnij(self.u, propozycje, {"service_start"} if uruchomione is None else uruchomione, teraz, wylaczone)

    def pierwsza(self, jednostka: str = "danaco-x.service", **pola: Any) -> dict[str, Any]:
        (nowa,) = self.uzgodnij([propozycja(jednostka, **pola)]).nowe
        return nowa

    def kilka(self, *jednostki: str) -> list[dict[str, Any]]:
        """Kilka pozycji w jednym uzgodnieniu (kolejne uzgodnienia z jedną propozycją wycofałyby poprzednie, bo ich problem „zniknął”)."""
        nowe = self.uzgodnij([propozycja(j) for j in jednostki]).nowe
        self.assertEqual(len(nowe), len(jednostki))
        return nowe

    def zatwierdz(self, p: dict[str, Any], teraz: float = T0 + 5, tryb: str = "single") -> dict[str, Any]:
        return kn.zatwierdz(self.u, p["id"], p["server"], p["action"], p["target"], "klucz dostępu „laptop”", tryb, teraz, "10.0.0.1")


class TestPrzygotowania(PodstawaKolejki):
    def test_nowa_propozycja_staje_sie_gotowa_pozycja_z_pelnym_modelem(self) -> None:
        p = self.pierwsza()
        self.assertRegex(p["id"], r"^rep-20260921141320-[0-9a-f]{8}$")
        self.assertEqual(
            (p["state"], p["preparer"], p["server"], p["action"], p["target"], p["alarm_id"], p["attempt"]),
            ("ready", "service_start", "danaco-nexus", "uruchom-usluge", {"jednostka": "danaco-x.service"}, "usluga:danaco-x.service:ostrzezenie", 1),
        )
        self.assertEqual(p["plan"]["command"], "systemctl start danaco-x.service")
        self.assertEqual((p["approval"], p["run"], p["undo_run"]), (None, None, None))
        self.assertEqual((p["prepared_at"], p["expires_at"]), ("2026-09-21T14:13:20Z", "2026-09-22T14:13:20Z"))
        (wpis,) = self.zdarzenia("naprawa-przygotowana")
        self.assertEqual((wpis["kolejka"], wpis["przygotowawca"], wpis["alarm"], wpis["ryzyko"], wpis["akcja"], wpis["serwer"]),
                         (p["id"], "service_start", "usluga:danaco-x.service:ostrzezenie", "niskie", "uruchom-usluge", "danaco-nexus"))

    def test_deduplikacja_jedna_aktywna_pozycja_na_cel(self) -> None:
        pierwsza = self.pierwsza()
        drugi = self.uzgodnij([propozycja(), propozycja()], T0 + 20)
        self.assertEqual(drugi.nowe, [])
        self.assertEqual(len(kn.pozycje(self.u)), 1)
        # Drugi przygotowawca z tym samym celem i akcją nie tworzy drugiej pozycji; inny cel tak.
        self.uzgodnij([propozycja(), propozycja(preparer="inny")], T0 + 30, {"service_start", "inny"})
        self.assertEqual(len(kn.pozycje(self.u)), 1)
        self.assertEqual(len(self.uzgodnij([propozycja(), propozycja("danaco-y.service")], T0 + 40).nowe), 1)
        self.assertEqual(kn.pozycja(self.u, pierwsza["id"])["state"], "ready")

    def test_gotowa_pozycja_dostaje_swieze_fakty_ale_zachowuje_termin_wygasniecia(self) -> None:
        p = self.pierwsza()
        self.uzgodnij([propozycja(problem="Nowy opis problemu.", plan=plan(command="nowe polecenie"))], T0 + 100)
        po = kn.pozycja(self.u, p["id"])
        self.assertEqual((po["problem"], po["plan"]["command"], po["expires_at"]), ("Nowy opis problemu.", "nowe polecenie", p["expires_at"]))

    def test_znikniecie_problemu_wycofuje_gotowa_pozycje_tylko_gdy_przygotowawca_dzialal(self) -> None:
        p = self.pierwsza()
        # Przygotowawca nie działał w tym kroku (np. błąd odczytu): pozycja zostaje.
        self.uzgodnij([], T0 + 30, uruchomione=set())
        self.assertEqual(kn.pozycja(self.u, p["id"])["state"], "ready")
        wynik = self.uzgodnij([], T0 + 60)
        self.assertEqual([w["id"] for w in wynik.wycofane], [p["id"]])
        po = kn.pozycja(self.u, p["id"])
        self.assertEqual((po["state"], po["withdrawn_reason"]), ("withdrawn", "problem-znikl"))
        (wpis,) = self.zdarzenia("naprawa-wycofana")
        self.assertEqual((wpis["kolejka"], wpis["powod"]), (p["id"], "problem-znikl"))

    def test_wylaczony_przygotowawca_wycofuje_swoje_gotowe_pozycje(self) -> None:
        p = self.pierwsza()
        self.uzgodnij([], T0 + 30, uruchomione=set(), wylaczone={"service_start"})
        self.assertEqual(kn.pozycja(self.u, p["id"])["withdrawn_reason"], "przygotowawca-wylaczony")

    def test_wygasanie_po_expire_after_s(self) -> None:
        p = self.pierwsza()
        self.uzgodnij([propozycja()], T0 + 86399)
        self.assertEqual(kn.pozycja(self.u, p["id"])["state"], "ready")
        wynik = self.uzgodnij([propozycja()], T0 + 86400)
        self.assertEqual(kn.pozycja(self.u, p["id"])["withdrawn_reason"], "wygasla")
        self.assertEqual([w["id"] for w in wynik.wycofane], [p["id"]])
        # Problem trwa, więc po wygaśnięciu powstaje nowa pozycja (nowe przygotowanie), a stara zostaje w historii.
        self.assertEqual(len(wynik.nowe), 1)
        self.assertNotEqual(wynik.nowe[0]["id"], p["id"])

    def test_zatwierdzona_i_w_toku_pozycja_nie_znika_z_zanikiem_alarmu(self) -> None:
        p = self.pierwsza()
        self.zatwierdz(p)
        self.uzgodnij([], T0 + 30)
        self.assertEqual(kn.pozycja(self.u, p["id"])["state"], "approved")


class TestMaszynyStanow(PodstawaKolejki):
    def test_pelna_sciezka_ready_approved_running_verified_reverted(self) -> None:
        p = self.pierwsza()
        zatwierdzona = self.zatwierdz(p, tryb="bulk")
        self.assertEqual(zatwierdzona["state"], "approved")
        self.assertEqual(zatwierdzona["approval"], {"by": "klucz dostępu „laptop”", "at": "2026-09-21T14:13:25Z", "mode": "bulk", "source": "10.0.0.1"})
        w_toku = kn.uruchomiona(self.u, p["id"], "Usługa uruchomiona.", "ok", T0 + 10, {"NRestarts": 0})
        self.assertEqual((w_toku["state"], w_toku["run"]["effect"], w_toku["run"]["baseline"]), ("running", "ok", {"NRestarts": 0}))
        kontrole = [{"nazwa": "ActiveState", "oczekiwane": "active", "zaobserwowane": "active", "ok": True}]
        zweryfikowana = kn.zakoncz(self.u, p["id"], True, kontrole, None, T0 + 70)
        self.assertEqual((zweryfikowana["state"], zweryfikowana["run"]["checks"]), ("verified", kontrole))
        self.assertIsNone(kn.mozna_cofnac(zweryfikowana))
        kn.rozpocznij_cofniecie(self.u, p["id"], T0 + 80)
        cofnieta = kn.zakoncz_cofniecie(self.u, p["id"], True, [], "Cofnięto.", T0 + 85, akcja="zatrzymaj-usluge")
        self.assertEqual((cofnieta["state"], cofnieta["undo_run"]["ok"]), ("reverted", True))
        self.assertEqual([w["zdarzenie"] for w in self.zdarzenia() if w["zdarzenie"] != "naprawa-przygotowana"], ["naprawa-zatwierdzona", "weryfikacja", "cofniecie"])
        zatwierdzenie = self.zdarzenia("naprawa-zatwierdzona")[0]
        self.assertEqual((zatwierdzenie["zatwierdzil"], zatwierdzenie["tryb"], zatwierdzenie["kolejka"]), ("klucz dostępu „laptop”", "bulk", p["id"]))
        weryfikacja = self.zdarzenia("weryfikacja")[0]
        self.assertEqual((weryfikacja["wynik"], weryfikacja["kontrole"]), ("ok", kontrole))

    def test_failed_i_mozliwosc_cofniecia(self) -> None:
        p = self.pierwsza()
        self.zatwierdz(p)
        kn.uruchomiona(self.u, p["id"], "Uruchomiona.", "ok", T0 + 10)
        kontrole = [{"nazwa": "ActiveState", "oczekiwane": "active", "zaobserwowane": "failed", "ok": False}]
        nieudana = kn.zakoncz(self.u, p["id"], False, kontrole, "ActiveState: oczekiwano active, jest failed", T0 + 200)
        self.assertEqual((nieudana["state"], nieudana["run"]["failure"]), ("failed", "ActiveState: oczekiwano active, jest failed"))
        self.assertIsNone(kn.mozna_cofnac(nieudana))
        self.assertEqual(self.zdarzenia("weryfikacja")[0]["wynik"], "blad")

    def test_niedozwolone_przejscia_koncza_sie_bledem_a_nie_ciszą(self) -> None:
        p = self.pierwsza()
        with self.assertRaises(BladAkcji) as kontekst:
            kn.uruchomiona(self.u, p["id"], "x", "ok", T0)
        self.assertEqual(kontekst.exception.kod, "cel-zmienil-sie")
        with self.assertRaises(BladAkcji):
            kn.zakoncz(self.u, p["id"], True, [], None, T0)
        self.zatwierdz(p)
        for proba in (lambda: self.zatwierdz(p), lambda: kn.odrzuc(self.u, p["id"], T0 + 9), lambda: kn.zakoncz(self.u, p["id"], True, [], None, T0 + 9)):
            with self.assertRaises(BladAkcji):
                proba()
        self.assertEqual(kn.pozycja(self.u, p["id"])["state"], "approved")

    def test_tabela_dozwolonych_przejsc(self) -> None:
        self.assertEqual({s: set(k) for s, k in kn.PRZEJSCIA.items()}, {
            "ready": {"approved", "withdrawn"}, "approved": {"running", "withdrawn"}, "running": {"verified", "failed"},
            "verified": {"reverted"}, "failed": {"reverted"}, "reverted": set(), "withdrawn": set(),
        })

    def test_niepowodzenie_zatwierdzonej_przechodzi_przez_running_do_failed(self) -> None:
        p = self.pierwsza()
        self.zatwierdz(p)
        nieudana = kn.niepowodzenie(self.u, p["id"], "blad-wykonania", "Usługa nie wystartowała.", T0 + 40)
        self.assertEqual((nieudana["state"], nieudana["run"]["error_code"], nieudana["run"]["failure"]), ("failed", "blad-wykonania", "Usługa nie wystartowała."))

    def test_wycofanie_zatwierdzonej_przy_zmianie_celu(self) -> None:
        p = self.pierwsza()
        self.zatwierdz(p)
        wycofana = kn.wycofaj(self.u, p["id"], "cel-zmienil-sie", "Usługa już działa.", T0 + 6)
        self.assertEqual((wycofana["state"], wycofana["withdrawn_reason"]), ("withdrawn", "cel-zmienil-sie"))
        with self.assertRaises(BladAkcji):
            kn.wycofaj(self.u, p["id"], "x", "y", T0 + 7)

    def test_zatwierdzenie_wymaga_dokladnie_tej_akcji_celu_i_serwera(self) -> None:
        p = self.pierwsza()
        for serwer, akcja, cel in (("danaco-server", p["action"], p["target"]), (p["server"], "restart-uslugi", p["target"]), (p["server"], p["action"], {"jednostka": "inna.service"})):
            with self.subTest(akcja=akcja):
                with self.assertRaises(BladAkcji) as kontekst:
                    kn.zatwierdz(self.u, p["id"], serwer, akcja, cel, "x", "single", T0 + 5, "10.0.0.1")
                self.assertEqual(kontekst.exception.kod, "cel-zmienil-sie")
        self.assertEqual(kn.pozycja(self.u, p["id"])["state"], "ready")
        with self.assertRaises(BladAkcji):
            kn.zatwierdz(self.u, p["id"], p["server"], p["action"], p["target"], "x", "kiedykolwiek", T0 + 5, "10.0.0.1")

    def test_zatwierdzenie_wygaslej_albo_nieznanej_pozycji(self) -> None:
        p = self.pierwsza()
        with self.assertRaises(BladAkcji) as kontekst:
            self.zatwierdz(p, teraz=T0 + 86400)
        self.assertIn("wygasło", kontekst.exception.komunikat)
        with self.assertRaises(BladAkcji):
            kn.zatwierdz(self.u, "rep-20260101000000-deadbeef", "s", "a", {}, "x", "single", T0, "z")

    def test_zatwierdzenie_przy_wylaczonej_kolejce_jest_odmowa(self) -> None:
        p = self.pierwsza()
        self.u = ustawienia_probne(self.katalog, repair_queue={"enabled": False})
        with self.assertRaises(BladAkcji) as kontekst:
            self.zatwierdz(p)
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")


class TestPonownegoPrzygotowania(PodstawaKolejki):
    def nieudana(self, **pola: Any) -> dict[str, Any]:
        p = self.pierwsza(**pola)
        self.zatwierdz(p)
        kn.niepowodzenie(self.u, p["id"], "blad-wykonania", "Nie wystartowała.", T0 + 40)
        return kn.pozycja(self.u, p["id"])

    def test_po_porazce_ta_sama_przyczyna_czeka_reprepare_after_failure_s(self) -> None:
        p = self.nieudana()
        self.assertEqual(self.uzgodnij([propozycja()], T0 + 100).nowe, [])
        self.assertEqual(self.uzgodnij([propozycja()], T0 + 40 + 3599).nowe, [])
        (nowa,) = self.uzgodnij([propozycja()], T0 + 40 + 3600).nowe
        self.assertEqual((nowa["attempt"], nowa["state"]), (2, "ready"))
        self.assertNotEqual(nowa["id"], p["id"])
        self.assertEqual(self.zdarzenia("naprawa-przygotowana")[-1]["proba"], 2)

    def test_po_porazce_zmiana_przyczyny_pozwala_przygotowac_od_razu(self) -> None:
        self.nieudana()
        (nowa,) = self.uzgodnij([propozycja(cause="oom-killed")], T0 + 100).nowe
        self.assertEqual(nowa["attempt"], 2)

    def test_odrzucona_naprawa_nie_wraca_dopoki_problem_nie_zniknie(self) -> None:
        p = self.pierwsza()
        odrzucona = kn.odrzuc(self.u, p["id"], T0 + 10)
        self.assertEqual((odrzucona["state"], odrzucona["withdrawn_reason"]), ("withdrawn", "odrzucona"))
        for kolejny in range(1, 4):
            self.assertEqual(self.uzgodnij([propozycja()], T0 + 10 + kolejny * 60).nowe, [])
        self.uzgodnij([], T0 + 600)  # problem zniknął choć raz
        self.assertEqual(len(self.uzgodnij([propozycja()], T0 + 660).nowe), 1)

    def test_cofnieta_naprawa_tez_czeka_na_koniec_epizodu(self) -> None:
        p = self.pierwsza()
        self.zatwierdz(p)
        kn.uruchomiona(self.u, p["id"], "ok", "ok", T0 + 10)
        kn.zakoncz(self.u, p["id"], True, [], None, T0 + 20)
        kn.rozpocznij_cofniecie(self.u, p["id"], T0 + 30)
        kn.zakoncz_cofniecie(self.u, p["id"], True, [], "Cofnięto.", T0 + 31)
        self.assertEqual(self.uzgodnij([propozycja()], T0 + 100).nowe, [])
        self.uzgodnij([], T0 + 200)
        self.assertEqual(len(self.uzgodnij([propozycja()], T0 + 260).nowe), 1)

    def test_odrzucenie_dozwolone_tylko_dla_gotowej(self) -> None:
        p = self.pierwsza()
        self.zatwierdz(p)
        with self.assertRaises(BladAkcji):
            kn.odrzuc(self.u, p["id"], T0 + 10)


class TestMagazynu(PodstawaKolejki):
    def plik(self) -> Path:
        return self.u.katalog_danych / kn.NAZWA_PLIKU

    def test_plik_ma_prawa_0600_i_zapis_atomowy_bez_resztek(self) -> None:
        self.pierwsza()
        self.assertEqual(stat.S_IMODE(self.plik().stat().st_mode), 0o600)
        self.assertEqual([p.name for p in self.u.katalog_danych.iterdir() if p.name.startswith(".")], [])
        dane = json.loads(self.plik().read_text(encoding="utf-8"))
        self.assertEqual((dane["wersja"], len(dane["pozycje"])), (1, 1))

    def test_trwalosc_po_restarcie_czyli_nowym_odczycie_pliku(self) -> None:
        p = self.pierwsza()
        self.zatwierdz(p)
        po_restarcie = ustawienia_probne(self.katalog, repair_queue={"enabled": True})
        self.assertEqual(kn.pozycja(po_restarcie, p["id"])["state"], "approved")
        self.assertEqual(kn.pozycja(po_restarcie, p["id"])["approval"]["by"], "klucz dostępu „laptop”")

    def test_uszkodzony_plik_albo_zla_wersja_daje_pusta_kolejke_a_nie_awarie(self) -> None:
        self.plik().parent.mkdir(parents=True, exist_ok=True)
        for tresc in ("nie json", "[]", json.dumps({"wersja": 99, "pozycje": {}}), json.dumps({"wersja": 1, "pozycje": {"x": {"id": "x"}, "rep-1": 5}})):
            with self.subTest(tresc=tresc[:20]):
                self.plik().write_text(tresc, encoding="utf-8")
                self.assertEqual(kn.pozycje(self.u), [])

    def test_blad_zapisu_to_blad_wykonania(self) -> None:
        with mock.patch.object(kn, "_zapisz", side_effect=OSError("brak miejsca")), self.assertRaises(BladAkcji) as kontekst:
            self.uzgodnij([propozycja()])
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")

    def test_retencja_wiek_i_limit_pozycji_koncowych(self) -> None:
        stare = self.kilka("a.service", "b.service")
        for p in stare:
            kn.odrzuc(self.u, p["id"], T0 + 10)
        # Po history_days dniach pozycje końcowe znikają przy najbliższej zmianie; aktywne zostają.
        aktywna = self.uzgodnij([propozycja("c.service")], T0 + 31 * 86400).nowe[0]
        self.assertEqual([p["id"] for p in kn.pozycje(self.u)], [aktywna["id"]])
        ustawienia = ustawienia_probne(self.katalog, repair_queue={"enabled": True, "history_limit": 50})
        for i in range(60):
            p = kn.uzgodnij(ustawienia, [propozycja(f"u{i}.service")], {"service_start"}, T0 + 40 * 86400 + i).nowe[0]
            kn.odrzuc(ustawienia, p["id"], T0 + 40 * 86400 + i)
        koncowe = [p for p in kn.pozycje(ustawienia) if p["state"] not in kn.STANY_AKTYWNE]
        self.assertEqual(len(koncowe), 50)
        self.assertNotIn("u0.service", [p["target"]["jednostka"] for p in koncowe])

    def test_zastoj_zatwierdzonej_i_weryfikacji_nie_trwa_w_nieskonczonosc(self) -> None:
        zatwierdzona, w_toku = self.kilka("a.service", "b.service")
        self.zatwierdz(zatwierdzona, T0 + 1)
        kn.zatwierdz(self.u, w_toku["id"], w_toku["server"], w_toku["action"], w_toku["target"], "x", "single", T0 + 800, "z")
        kn.uruchomiona(self.u, w_toku["id"], "ok", "ok", T0 + 800)
        wynik = self.uzgodnij([propozycja("a.service"), propozycja("b.service")], T0 + 1 + kn.LIMIT_ZATWIERDZONEJ_S + 1)
        self.assertEqual([p["state"] for p in wynik.nieudane], ["failed"])
        self.assertEqual(kn.pozycja(self.u, zatwierdzona["id"])["run"]["error_code"], "przerwane")
        self.assertEqual(kn.pozycja(self.u, w_toku["id"])["state"], "running")
        # Czas oczekiwania na kontrolę skutku: największy termin kontroli albo domyślny (180 s) i margines.
        dopiero_potem = self.uzgodnij([propozycja("b.service")], T0 + 800 + 180 + kn.MARGINES_KONTROLI_S + 1)
        self.assertEqual(kn.pozycja(self.u, w_toku["id"])["run"]["error_code"], "weryfikacja-przeterminowana")
        self.assertEqual(len(dopiero_potem.nieudane), 1)


class TestSekcjiStanu(PodstawaKolejki):
    def test_sekcja_przy_wylaczonej_kolejce_nie_pokazuje_pozycji(self) -> None:
        self.pierwsza()
        wylaczona = ustawienia_probne(self.katalog, repair_queue={"enabled": False})
        sekcja = kn.sekcja_stanu(wylaczona, T0)
        self.assertEqual((sekcja["enabled"], sekcja["ready"], sekcja["running"], sekcja["recent"]), (False, [], [], []))

    def test_sekcja_grupuje_gotowe_w_toku_i_ostatnie_oraz_liczy_stany(self) -> None:
        gotowa, zatwierdzona, odrzucona = self.kilka("a.service", "b.service", "c.service")
        self.zatwierdz(zatwierdzona)
        kn.odrzuc(self.u, odrzucona["id"], T0 + 10)
        sekcja = kn.sekcja_stanu(self.u, T0 + 20)
        self.assertEqual([p["id"] for p in sekcja["ready"]], [gotowa["id"]])
        self.assertEqual([(p["id"], p["state"]) for p in sekcja["running"]], [(zatwierdzona["id"], "approved")])
        self.assertEqual([p["id"] for p in sekcja["recent"]], [odrzucona["id"]])
        self.assertEqual({k: v for k, v in sekcja["counts"].items() if v}, {"ready": 1, "approved": 1, "withdrawn": 1})
        self.assertNotIn("key", sekcja["ready"][0])
        self.assertEqual({p["id"] for p in sekcja["preparers"]} >= {"service_start", "task_retry", "tunnel_restart"}, True)

    def test_przygotowawcy_wartosc_startowa_i_nadpisanie_z_widoku(self) -> None:
        self.assertEqual({p["id"]: p["enabled"] for p in kn.przygotowawcy(self.u)}["service_start"], True)
        self.assertEqual({p["id"]: p["enabled"] for p in kn.przygotowawcy(self.u)}["backup_job_start"], False)
        kn.przelacz_przygotowawce(self.u, "service_start", False, T0)
        przygotowawca = next(p for p in kn.przygotowawcy(self.u) if p["id"] == "service_start")
        self.assertEqual((przygotowawca["enabled"], przygotowawca["default_enabled"], przygotowawca["overridden"]), (False, True, True))
        self.assertFalse(kn.przygotowawca_wlaczony(self.u, "service_start"))
        with self.assertRaises(BladAkcji):
            kn.przelacz_przygotowawce(self.u, "nie-ma", True, T0)

    def test_pole_naprawa_w_alarmie_powiazanym_z_pozycja(self) -> None:
        p = self.pierwsza()
        alarmy = [{"id": p["alarm_id"], "poziom": "ostrzezenie"}, {"id": "dysk:/:krytyczny"}, "nie-slownik"]
        kn.polacz_z_alarmami(alarmy, kn.sekcja_stanu(self.u, T0))
        self.assertEqual(alarmy[0]["naprawa"], {"id": p["id"], "state": "ready", "name": "Uruchom usługę"})
        self.assertNotIn("naprawa", alarmy[1])
        kn.polacz_z_alarmami("nie lista", kn.sekcja_stanu(self.u, T0))
        kn.polacz_z_alarmami(alarmy, kn.sekcja_stanu(ustawienia_probne(self.katalog), T0))


class TestBrakuAutomatycznegoWykonania(PodstawaKolejki):
    """Gwarancje kolejki napraw: przygotowanie niczego nie wykonuje, a ustawienia nie mają pola „wykonuj automatycznie”."""

    def test_przygotowanie_nie_woluje_wykonania_nawet_gdy_wykonanie_zglasza_wyjatek(self) -> None:
        from danaco_diagnostic import actions

        def nie_wolno(*_: Any, **__: Any) -> None:
            raise AssertionError("przygotowanie wywołało wykonanie naprawy")

        przygotowanie = kn.PrzygotowanieNapraw({"service_start": lambda k, stan, opcje: [propozycja()]})
        k = mock.Mock(ustawienia=self.u)
        k.teraz_unix.return_value = T0
        with mock.patch.object(actions.Akcje, "wykonaj_lokalnie", nie_wolno), mock.patch.object(actions.Akcje, "wykonaj", nie_wolno), \
                mock.patch.object(actions.Akcje, "wykonaj_podpisane", nie_wolno), mock.patch.object(actions.Akcje, "_wykonaj_zatwierdzona", nie_wolno):
            przygotowanie.krok(k, {"alarmy": []}, T0 + 1000)
            wynik = przygotowanie.krok(k, {"alarmy": []}, T0 + 1200)
        self.assertEqual(len(wynik.nowe), 1)
        self.assertEqual(kn.pozycje(self.u)[0]["state"], "ready")

    def test_moduly_przygotowujace_nie_importuja_akcji_ani_wykonania(self) -> None:
        for nazwa in ("repair_queue.py", "repair_preparers.py", "repair_preparers_new_actions.py", "repair_preflight.py"):
            drzewo = ast.parse((KOD / nazwa).read_text(encoding="utf-8"))
            zaimportowane = {a.name.split(".")[0] for w in ast.walk(drzewo) if isinstance(w, ast.Import) for a in w.names}
            zaimportowane |= {w.module.split(".")[0] if w.level == 0 else (w.module or "") for w in ast.walk(drzewo) if isinstance(w, ast.ImportFrom) and w.module}
            zaimportowane |= {a.name for w in ast.walk(drzewo) if isinstance(w, ast.ImportFrom) for a in w.names}
            with self.subTest(modul=nazwa):
                self.assertFalse({"akcje", "akcje_zadan", "akcje_zarzadzania", "repair_queue_actions", "repair_verification"} & zaimportowane, zaimportowane)
                self.assertNotIn("wykonaj_lokalnie", (KOD / nazwa).read_text(encoding="utf-8").replace("`wykonaj_lokalnie`", "").replace("wykonaj_lokalnie` ", ""))

    def test_ustawienia_nie_maja_pola_wykonuj_automatycznie(self) -> None:
        pola = {*modul_ustawien.KolejkaNaprawUstawienia.__dataclass_fields__, *modul_ustawien.PowiadomieniaKolejkiNapraw.__dataclass_fields__,
                *modul_ustawien.PrzygotowawcaKolejkiNapraw.__dataclass_fields__, *modul_ustawien.OknoWeryfikacjiNapraw.__dataclass_fields__}
        self.assertFalse([p for p in pola if any(s in p for s in ("auto", "execute", "wykonuj", "run"))], pola)
        for zakazane in ("auto_execute", "execute", "auto_approve", "wykonuj_automatycznie"):
            with self.subTest(pole=zakazane), self.assertRaises(modul_ustawien.BladUstawien):
                ustawienia_probne(self.katalog, repair_queue={"enabled": True, zakazane: True})

    def test_wylaczona_kolejka_nie_przygotowuje_i_nie_woluje_przygotowawcow(self) -> None:
        wolane: list[str] = []
        przygotowanie = kn.PrzygotowanieNapraw({"service_start": lambda k, stan, opcje: wolane.append("tak") or [propozycja()]})
        k = mock.Mock(ustawienia=ustawienia_probne(self.katalog))
        k.teraz_unix.return_value = T0
        self.assertIsNone(przygotowanie.krok(k, {}, T0 + 1000))
        self.assertEqual((wolane, kn.pozycje(k.ustawienia)), ([], []))


class TestKrokuPrzygotowania(PodstawaKolejki):
    def krok(self, przygotowanie: kn.PrzygotowanieNapraw, teraz: float, **ustawienia: Any) -> kn.Uzgodnienie | None:
        k = mock.Mock(ustawienia=self.u)
        k.teraz_unix.return_value = teraz
        return przygotowanie.krok(k, {"alarmy": []}, teraz)

    def test_problem_musi_trwac_condition_min_age_s_zanim_powstanie_pozycja(self) -> None:
        przygotowanie = kn.PrzygotowanieNapraw({"service_start": lambda k, stan, opcje: [propozycja()]})
        self.assertEqual(self.krok(przygotowanie, T0).nowe, [])
        self.assertEqual(self.krok(przygotowanie, T0 + 100).nowe, [])
        self.assertEqual(self.krok(przygotowanie, T0 + 179).nowe, [])
        self.assertEqual(len(self.krok(przygotowanie, T0 + 195).nowe), 1)

    def test_pozycja_istniejaca_po_restarcie_uslugi_nie_jest_wycofywana_przez_filtr_wieku(self) -> None:
        p = self.pierwsza()
        po_restarcie = kn.PrzygotowanieNapraw({"service_start": lambda k, stan, opcje: [propozycja()]})
        wynik = self.krok(po_restarcie, T0 + 60)
        self.assertEqual((wynik.nowe, wynik.wycofane), ([], []))
        self.assertEqual(kn.pozycja(self.u, p["id"])["state"], "ready")

    def test_przerwa_w_problemie_zeruje_odliczanie(self) -> None:
        obecny = [True]
        przygotowanie = kn.PrzygotowanieNapraw({"service_start": lambda k, stan, opcje: [propozycja()] if obecny[0] else []})
        self.krok(przygotowanie, T0)
        obecny[0] = False
        self.krok(przygotowanie, T0 + 100)
        obecny[0] = True
        self.assertEqual(self.krok(przygotowanie, T0 + 200).nowe, [])
        self.assertEqual(self.krok(przygotowanie, T0 + 300).nowe, [])
        self.assertEqual(len(self.krok(przygotowanie, T0 + 380).nowe), 1)

    def test_krok_nie_czesciej_niz_check_interval_s(self) -> None:
        wolania = []
        przygotowanie = kn.PrzygotowanieNapraw({"service_start": lambda k, stan, opcje: wolania.append(1) or []})
        self.krok(przygotowanie, T0)
        self.assertIsNone(self.krok(przygotowanie, T0 + 14))
        self.krok(przygotowanie, T0 + 15)
        self.assertEqual(len(wolania), 2)

    def test_blad_jednego_przygotowawcy_nie_zatrzymuje_pozostalych_ani_nie_wycofuje_jego_pozycji(self) -> None:
        p = self.pierwsza()

        def zepsuty(k: Any, stan: Any, opcje: Any) -> list[Propozycja]:
            raise RuntimeError("awaria odczytu")
        przygotowanie = kn.PrzygotowanieNapraw({"service_start": zepsuty, "tunnel_restart": lambda k, stan, opcje: [propozycja("t.service", preparer="tunnel_restart")]})
        self.krok(przygotowanie, T0 + 1000)
        self.krok(przygotowanie, T0 + 1000 + 200)
        self.assertEqual(kn.pozycja(self.u, p["id"])["state"], "ready")
        self.assertEqual([x["preparer"] for x in kn.pozycje(self.u)].count("tunnel_restart"), 1)

    def test_wylaczony_w_widoku_przygotowawca_nie_jest_wolany(self) -> None:
        wolania = []
        kn.przelacz_przygotowawce(self.u, "service_start", False, T0)
        przygotowanie = kn.PrzygotowanieNapraw({"service_start": lambda k, stan, opcje: wolania.append(1) or []})
        self.krok(przygotowanie, T0 + 1000)
        self.assertEqual(wolania, [])

    def test_opcje_przygotowawcy_z_ustawien_trafiaja_do_przygotowawcy(self) -> None:
        self.u = ustawienia_probne(self.katalog, repair_queue={"enabled": True, "preparers": {"service_start": {"include_units": ["x*.service"]}}})
        odebrane: list[Any] = []
        przygotowanie = kn.PrzygotowanieNapraw({"service_start": lambda k, stan, opcje: odebrane.append(opcje) or []})
        self.krok(przygotowanie, T0 + 1000)
        self.assertEqual(odebrane, [{"include_units": ["x*.service"]}])


class TestOpisuDlaOkna(PodstawaKolejki):
    def test_opis_okna_ma_problem_polecenie_kontrole_cofniecie_i_warunki(self) -> None:
        p = self.pierwsza()
        szczegoly = dict(kn.opis_okna(p))
        self.assertEqual(szczegoly["Problem"], p["problem"])
        self.assertEqual(szczegoly["Polecenie"], "systemctl start danaco-x.service")
        self.assertIn("ActiveState: active (po 0 s, do 30 s)", szczegoly["Kontrola skutku"])
        self.assertEqual(szczegoly["Cofnięcie"], "Zatrzymanie usługi.")
        self.assertEqual(szczegoly["Warunki"], "usługa nadal w stanie failed")
        opis = kn.opis_pozycji(p)
        self.assertEqual((opis.ryzyko, opis.odwracalne), ("niskie", "tak"))

    def test_brak_cofniecia_ma_powod(self) -> None:
        p = self.pierwsza(plan=plan(undo=None, undo_reason="restart nie zmienia konfiguracji"))
        self.assertEqual(dict(kn.opis_okna(p))["Cofnięcie"], "restart nie zmienia konfiguracji")
        self.assertEqual(kn.opis_pozycji(p).odwracalne, "nie")

    def test_cofniecie_nie_moze_wywolywac_akcji_kolejki(self) -> None:
        p = self.pierwsza(plan=plan(undo={"action": "repair-undo", "target": {"kolejka": "x"}, "description": "pętla"}))
        self.assertIsNone(p["plan"]["undo"])
        self.assertTrue(p["plan"]["undo_reason"])


if __name__ == "__main__":
    unittest.main()
