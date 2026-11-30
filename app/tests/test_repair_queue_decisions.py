# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""„Wymaga decyzji” w kolejce napraw: problemy bez bezpiecznej naprawy, wycofanie pozycji po odmowie przy zatwierdzaniu i alarm `naprawa-nieudana`."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from danaco_diagnostic import alerts
from danaco_diagnostic import repair_queue as kn
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.repair_queue import Decyzja, Propozycja
from danaco_diagnostic.authentication import BladAkcji

from .base import ustawienia_probne
from .test_repair_queue import T0, PodstawaKolejki, plan, propozycja


def decyzja(**pola: Any) -> Decyzja:
    domyslne: dict[str, Any] = {
        "preparer": "tunnel_restart", "server": "danaco-nexus", "problem": "Tunel danaco-vrack nie działa.", "reason": "Brak uprawnienia polkit.", "name": "Napraw tunel",
        "kind": "siec", "area": "polaczenia", "alarm_id": "siec:danaco-vrack-danaco-server:ostrzezenie", "cause": "tunel-brak-uprawnien",
    }
    domyslne.update(pola)
    return Decyzja(**domyslne)


class TestDecyzji(PodstawaKolejki):
    def uzgodnij_z_decyzjami(self, decyzje: list[Decyzja], teraz: float = T0, propozycje: list[Propozycja] | None = None, uruchomione: set[str] | None = None,
                             wylaczone: set[str] | None = None) -> kn.Uzgodnienie:
        return kn.uzgodnij(self.u, propozycje or [], {"tunnel_restart"} if uruchomione is None else uruchomione, teraz, wylaczone, decyzje)

    def test_decyzja_trafia_do_sekcji_stanu_z_powodem_i_nie_jest_pozycja_kolejki(self) -> None:
        wynik = self.uzgodnij_z_decyzjami([decyzja()])
        self.assertEqual(len(wynik.decyzje), 1)
        self.assertEqual(kn.pozycje(self.u), [])
        sekcja = kn.sekcja_stanu(self.u, T0 + 5)
        (d,) = sekcja["decisions"]
        self.assertRegex(d["id"], r"^dec-[0-9a-f]{12}$")
        self.assertEqual((d["reason"], d["problem"], d["name"], d["area"], d["since"], d["server"]),
                         ("Brak uprawnienia polkit.", "Tunel danaco-vrack nie działa.", "Napraw tunel", "polaczenia", "2026-09-21T14:13:20Z", "danaco-nexus"))
        self.assertNotIn("seen_at", d)
        self.assertEqual((sekcja["ready"], sekcja["running"], sekcja["counts"]["ready"]), ([], [], 0))

    def test_decyzja_trwa_z_pierwszym_czasem_i_znika_gdy_przygotowawca_jej_nie_zglasza(self) -> None:
        self.uzgodnij_z_decyzjami([decyzja()])
        self.assertEqual(self.uzgodnij_z_decyzjami([decyzja(reason="Nowy powód.")], T0 + 60).decyzje, [])
        (d,) = kn.decyzje(self.u)
        self.assertEqual((d["since"], d["reason"]), ("2026-09-21T14:13:20Z", "Nowy powód."))
        self.uzgodnij_z_decyzjami([], T0 + 120)
        self.assertEqual(kn.decyzje(self.u), [])

    def test_decyzja_przygotowawcy_ktory_nie_dzialal_zostaje_a_wylaczonego_znika(self) -> None:
        self.uzgodnij_z_decyzjami([decyzja()])
        self.uzgodnij_z_decyzjami([], T0 + 30, uruchomione=set())
        self.assertEqual(len(kn.decyzje(self.u)), 1)
        self.uzgodnij_z_decyzjami([], T0 + 60, uruchomione=set(), wylaczone={"tunnel_restart"})
        self.assertEqual(kn.decyzje(self.u), [])

    def test_dwie_rozne_przyczyny_to_dwie_decyzje_a_ta_sama_jedna(self) -> None:
        self.uzgodnij_z_decyzjami([decyzja(), decyzja(), decyzja(cause="inna")])
        self.assertEqual(len(kn.decyzje(self.u)), 2)

    def test_decyzja_nieodnowiona_przez_doba_wygasa_z_magazynu(self) -> None:
        self.uzgodnij_z_decyzjami([decyzja()])
        self.uzgodnij([propozycja("danaco-y.service")], T0 + 86400 + 10, uruchomione={"service_start"})
        self.assertEqual(kn.decyzje(self.u), [])

    def test_sekcja_przy_wylaczonej_kolejce_ma_pusta_liste_decyzji(self) -> None:
        wylaczona = ustawienia_probne(self.katalog, repair_queue={"enabled": False})
        self.assertEqual(kn.sekcja_stanu(wylaczona, T0)["decisions"], [])

    def test_stary_plik_bez_decyzji_wczytuje_sie_jako_pusty_zbior(self) -> None:
        self.pierwsza()
        plik = self.u.katalog_danych / kn.NAZWA_PLIKU
        dane = json.loads(plik.read_text(encoding="utf-8"))
        del dane["decyzje"]
        plik.write_text(json.dumps(dane), encoding="utf-8")
        self.assertEqual(kn.decyzje(self.u), [])
        self.assertEqual(len(kn.pozycje(self.u)), 1)


class TestKrokuZDecyzjami(PodstawaKolejki):
    def krok(self, wynik: list[Propozycja | Decyzja], teraz: float) -> kn.Uzgodnienie | None:
        przygotowanie = self.przygotowanie
        przygotowanie._przygotowawcy = {"tunnel_restart": lambda k, stan, opcje: wynik}
        return przygotowanie.krok(Kontekst(self.u), {}, teraz, wymus=True)

    def setUp(self) -> None:
        super().setUp()
        self.przygotowanie = kn.PrzygotowanieNapraw({})

    def test_decyzja_czeka_ten_sam_czas_co_pozycja_zanim_sie_pojawi(self) -> None:
        self.krok([decyzja()], T0)
        self.assertEqual(kn.decyzje(self.u), [])
        self.krok([decyzja()], T0 + 179)
        self.assertEqual(kn.decyzje(self.u), [])
        self.krok([decyzja()], T0 + 180)
        self.assertEqual(len(kn.decyzje(self.u)), 1)

    def test_zapisana_decyzja_nie_znika_po_restarcie_usługi_przed_uplywem_czasu_warunku(self) -> None:
        self.krok([decyzja()], T0)
        self.krok([decyzja()], T0 + 200)
        nowe = kn.PrzygotowanieNapraw({})
        nowe._przygotowawcy = {"tunnel_restart": lambda k, stan, opcje: [decyzja()]}
        nowe.krok(Kontekst(self.u), {}, T0 + 210, wymus=True)
        self.assertEqual(len(kn.decyzje(self.u)), 1)

    def test_propozycja_i_decyzja_z_jednego_kroku_trafiaja_osobno(self) -> None:
        wynik = [propozycja(preparer="tunnel_restart"), decyzja(cause="x")]
        self.krok(wynik, T0)
        wynik_kroku = self.krok(wynik, T0 + 200)
        assert wynik_kroku is not None
        self.assertEqual((len(wynik_kroku.nowe), len(kn.decyzje(self.u))), (1, 1))


class TestWycofaniaPoOdmowie(PodstawaKolejki):
    def test_odmowa_przygotowania_wycofuje_pozycje_i_pokazuje_powod_jako_decyzje(self) -> None:
        p = self.pierwsza()
        po = kn.wycofaj_po_odmowie(self.u, p["id"], "cel-niedozwolony", "Plan sprzątania jest pusty.", T0 + 10)
        self.assertEqual((po["state"], po["withdrawn_reason"], po["withdrawn_message"]), ("withdrawn", "cel-niedozwolony", "Plan sprzątania jest pusty."))
        (d,) = kn.decyzje(self.u)
        self.assertEqual((d["reason"], d["name"], d["problem"], d["alarm_id"], d["server"]), ("Plan sprzątania jest pusty.", p["name"], p["problem"], p["alarm_id"], p["server"]))
        (wpis,) = self.zdarzenia("naprawa-wycofana")
        self.assertEqual((wpis["kolejka"], wpis["powod"]), (p["id"], "cel-niedozwolony"))

    def test_wycofana_po_odmowie_nie_wraca_przy_kolejnym_kroku_dopoki_problem_trwa(self) -> None:
        p = self.pierwsza()
        kn.wycofaj_po_odmowie(self.u, p["id"], "cel-niedozwolony", "Odmowa.", T0 + 10)
        self.assertEqual(self.uzgodnij([propozycja()], T0 + 20).nowe, [])
        self.assertEqual(self.uzgodnij([propozycja()], T0 + 40).nowe, [])
        self.assertEqual(len(kn.decyzje(self.u)), 1)
        # Problem znika na jeden krok: koniec epizodu zwalnia blokadę i decyzję.
        self.uzgodnij([], T0 + 60)
        self.assertEqual(kn.decyzje(self.u), [])
        self.assertEqual(len(self.uzgodnij([propozycja()], T0 + 80).nowe), 1)

    def test_odrzucona_przez_wlasciciela_nie_jest_decyzja(self) -> None:
        p = self.pierwsza()
        kn.odrzuc(self.u, p["id"], T0 + 10)
        self.assertEqual(kn.decyzje(self.u), [])

    def test_brak_pozycji_to_odmowa_cel_zmienil_sie(self) -> None:
        with self.assertRaises(BladAkcji) as blad:
            kn.wycofaj_po_odmowie(self.u, "rep-20260921000000-00000000", "cel-niedozwolony", "x", T0)
        self.assertEqual(blad.exception.kod, "cel-zmienil-sie")


class TestAlarmuNaprawaNieudana(PodstawaKolejki):
    def doprowadz_do_porazki(self, p: dict[str, Any], teraz: float = T0 + 100, powod: str = "Kontrola skutku nie przeszła w terminie.") -> dict[str, Any]:
        self.zatwierdz(p, T0 + 5)
        kn.uruchomiona(self.u, p["id"], "Wykonano.", "ok", T0 + 6)
        return kn.zakoncz(self.u, p["id"], False, [{"nazwa": "ActiveState", "oczekiwane": "active", "zaobserwowane": "failed", "ok": False}], powod, teraz)

    def alarmy(self, teraz: float) -> list[dict[str, Any]]:
        k = Kontekst(self.u, teraz=datetime.fromtimestamp(teraz, timezone.utc), zapisuje_historie_alarmow=False)
        return alerts.zbierz(k, {})

    def test_nieudana_naprawa_daje_alarm_krytyczny_w_obszarze_naprawa(self) -> None:
        p = self.pierwsza()
        self.doprowadz_do_porazki(p)
        (alarm,) = [a for a in self.alarmy(T0 + 110) if a["obszar"] == "naprawa"]
        self.assertEqual((alarm["id"], alarm["poziom"], alarm["cel"]), (f"naprawa:{p['id']}:krytyczny", "krytyczny", p["id"]))
        self.assertIn("Uruchom usługę", alarm["tekst"])
        self.assertIn("danaco-nexus", alarm["tekst"])
        self.assertIn("Kontrola skutku nie przeszła w terminie.", alarm["tekst"])
        self.assertIn("Usługa danaco-x.service zatrzymała się.", alarm["tekst"])
        self.assertIn("Centrum napraw", alarm["rada"])
        self.assertIn("cofnąć", alarm["rada"])
        self.assertIn("nie ponowi jej sam", alarm["rada"])

    def test_alarm_nie_ma_wzmianki_o_cofnieciu_gdy_naprawy_nie_da_sie_cofnac(self) -> None:
        p = self.pierwsza(plan=plan(undo=None, undo_reason="Nie da się."))
        self.doprowadz_do_porazki(p)
        (alarm,) = [a for a in self.alarmy(T0 + 110) if a["obszar"] == "naprawa"]
        self.assertNotIn("cofnąć", alarm["rada"])

    def test_alarm_znika_po_cofnieciu_naprawy(self) -> None:
        p = self.pierwsza()
        self.doprowadz_do_porazki(p)
        kn.rozpocznij_cofniecie(self.u, p["id"], T0 + 120)
        kn.zakoncz_cofniecie(self.u, p["id"], True, [], "Cofnięto.", T0 + 125)
        self.assertEqual([a for a in self.alarmy(T0 + 130) if a["obszar"] == "naprawa"], [])

    def test_alarm_znika_po_dobie_i_po_udanej_kolejnej_naprawie_tego_celu(self) -> None:
        p = self.pierwsza()
        self.doprowadz_do_porazki(p)
        self.assertEqual(len([a for a in self.alarmy(T0 + 100 + 86399) if a["obszar"] == "naprawa"]), 1)
        self.assertEqual([a for a in self.alarmy(T0 + 100 + 86400) if a["obszar"] == "naprawa"], [])
        # Druga próba po godzinie, zweryfikowana: porażka jest rozwiązana.
        (druga,) = self.uzgodnij([propozycja()], T0 + 3700).nowe
        self.zatwierdz(druga, T0 + 3710)
        kn.uruchomiona(self.u, druga["id"], "Wykonano.", "ok", T0 + 3711)
        kn.zakoncz(self.u, druga["id"], True, [], None, T0 + 3720)
        self.assertEqual([a for a in self.alarmy(T0 + 3730) if a["obszar"] == "naprawa"], [])

    def test_alarm_trwa_gdy_kolejna_proba_jest_dopiero_gotowa(self) -> None:
        p = self.pierwsza()
        self.doprowadz_do_porazki(p)
        self.uzgodnij([propozycja()], T0 + 3700)
        self.assertEqual(len([a for a in self.alarmy(T0 + 3710) if a["obszar"] == "naprawa"]), 1)

    def test_bledy_wykonania_i_wycofane_nie_daja_alarmu_a_wylaczona_kolejka_nie_ma_alarmow(self) -> None:
        p = self.pierwsza()
        kn.wycofaj(self.u, p["id"], "cel-zmienil-sie", "Cel się zmienił.", T0 + 10)
        self.assertEqual([a for a in self.alarmy(T0 + 20) if a["obszar"] == "naprawa"], [])
        druga = self.pierwsza("danaco-y.service")
        self.doprowadz_do_porazki(druga)
        self.u = ustawienia_probne(self.katalog, repair_queue={"enabled": False})
        self.assertEqual([a for a in self.alarmy(T0 + 110) if a["obszar"] == "naprawa"], [])

    def test_naprawa_przerwana_przez_restart_usługi_tez_jest_porazka_z_alarmem(self) -> None:
        p = self.pierwsza()
        self.zatwierdz(p, T0 + 5)
        self.uzgodnij([propozycja()], T0 + 5 + kn.LIMIT_ZATWIERDZONEJ_S + 1)
        self.assertEqual(kn.pozycja(self.u, p["id"])["state"], "failed")
        (alarm,) = [a for a in self.alarmy(T0 + 5 + kn.LIMIT_ZATWIERDZONEJ_S + 10) if a["obszar"] == "naprawa"]
        self.assertIn("przerwane", alarm["tekst"])
