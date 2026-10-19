"""Diagnoza toru rozmowy, konta modelu i mowa asystenta: kolejność i odpoczynek kont, dostępność, widok stanu, rozpoznawanie i czytanie na głos (Google, jednostki lokalne, sąsiad przez SSH)."""

import dataclasses
import io
import json
import re
import shlex
import subprocess
import types
import urllib.request
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import asystent, asystent_mowa
from danaco_diagnostic.asystent_mowa import MAKS_TEKSTU_MOWY, tekst_do_czytania
from danaco_diagnostic.asystent import nazwy_kont, przygotuj_zapytanie
from danaco_diagnostic.mowa_google import FfmpegZdalny
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import ustawienia_probne
from .pomoce import srodowisko
from .test_asystent import KONTO_ASYSTENTA, KONTO_SSH, KlientGooglePodstawiony, PodstawaAsystenta, ProcesProbny, TOKEN_PROBNY_2, strumien_prosty, tekst_delta, wiersz, wynik_ok


class TestKontIDiagnozy(PodstawaAsystenta):
    """Konta modelu (kolejność, odpoczynek po limicie), diagnoza toru rozmowy, dostępność i widok stanu dla strony, kontrola zdarzenia `init`."""

    def test_kolejnosc_kont_jest_naturalna(self) -> None:
        self.assertEqual(nazwy_kont(self.tokeny), ["account-1", "account-2", "konto-10"])
        (self.tokeny / ".ukryte").write_text("x", encoding="utf-8")
        (self.tokeny / "puste").write_text("", encoding="utf-8")
        self.assertEqual(nazwy_kont(self.tokeny), ["account-1", "account-2", "konto-10"])

    def test_diagnoza_proba_startu_ok_i_chdir(self) -> None:
        with mock.patch.object(asystent.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "", "")) as run:
            wynik = self.asystent.diagnoza()
            self.asystent.diagnoza()
        kontrole = {k["klucz"]: k for k in wynik["kontrole"]}
        self.assertEqual(kontrole["katalog"]["stan"], "ok")
        argv = run.call_args.args[0]
        self.assertIn("WorkingDirectory=" + str(self.katalog / "asystent"), argv)
        self.assertEqual(argv[-1], "/bin/true")
        # Nazwa jednostki próbnej ma losowy przyrostek: dwie równoczesne diagnozy nie kolidują („Unit already exists”).
        jednostki = [next(a for a in wywolanie.args[0] if a.startswith("--unit=")) for wywolanie in run.call_args_list]
        self.assertTrue(all(re.fullmatch(rf"--unit=danaco-diagnostic-asystent-{self.u.port}-proba-[0-9a-f]{{8}}", j) for j in jednostki), jednostki)
        self.assertNotEqual(jednostki[0], jednostki[1])
        self.assertEqual(kontrole["konta"]["stan"], "ok")
        self.assertIn(kontrole["rozpoznawanie"]["stan"], ("ok", "blad"))
        with mock.patch.object(asystent.subprocess, "run", return_value=subprocess.CompletedProcess([], 200, "", "")):
            wynik = self.asystent.diagnoza()
        kontrole = {k["klucz"]: k for k in wynik["kontrole"]}
        self.assertEqual((kontrole["katalog"]["stan"], wynik["stan"]), ("blad", "blad"))
        self.assertIn("kod 200", kontrole["katalog"]["opis"])
        self.assertIn("nie mikrofonu", kontrole["katalog"]["rada"])
        self.assertNotIn("administrator", kontrole["katalog"]["rada"])
        self.assertNotIn("WorkingDirectory", kontrole["katalog"]["opis"])
        self.assertIn("WorkingDirectory", next(t for _, t in self.wpisy if "próbny start jednostki nieudany" in t))
        self.assertEqual((kontrole["rozpoznawanie"]["nazwa"], kontrole["synteza"]["nazwa"]), ("Rozpoznawanie mowy", "Czytanie odpowiedzi na głos"))

    def test_diagnoza_wylaczonego_asystenta_nie_probuje_startu(self) -> None:
        self.u = self.ustawienia(wlaczony=False)
        with mock.patch.object(asystent.subprocess, "run") as run:
            wynik = self.asystent.diagnoza()
        run.assert_not_called()
        self.assertEqual(wynik["kontrole"][0]["stan"], "blad")

    def test_limit_konta_przelacza_na_nastepne_i_zapisuje_odpoczynek(self) -> None:
        limit = ProcesProbny([wiersz(danaco="konto", nazwa="account-1"), wiersz(type="result", subtype="error", is_error=True, result="Claude AI usage limit reached")])
        self.uruchamiacz.procesy = [limit, ProcesProbny(strumien_prosty("Dzięki drugiemu kontu."))]
        zdarzenia = self.zdarzenia()
        self.assertEqual([z["nazwa"] for z in zdarzenia if z["typ"] == "konto"], ["account-1", "account-2"])
        self.assertEqual(zdarzenia[-1]["typ"], "koniec")
        self.assertEqual(self.uruchamiacz.uzyte[1].stdin.getvalue().decode().split("\n")[1], TOKEN_PROBNY_2)
        widok = self.asystent.widok_stanu()
        odpoczynek = {k["nazwa"]: k["odpoczywa_do"] for k in widok["konta"]}
        self.assertEqual(odpoczynek["account-1"], 1000.0 + 30 * 60)
        self.assertIsNone(odpoczynek["account-2"])
        self.zdarzenia()
        self.assertIn(TOKEN_PROBNY_2, self.uruchamiacz.uzyte[2].stdin.getvalue().decode())

    def test_odpoczynek_konca_sie_o_godzinie_odnowienia_limitu(self) -> None:
        self.asystent.odsun_konto("account-1", "limit", {"reset": 1000.0 + 7200})
        self.assertEqual(self.asystent.widok_stanu()["konta"][0]["odpoczywa_do"], 8200.0)
        self.zegar[0] = 9000.0
        self.assertIsNone(self.asystent.widok_stanu()["konta"][0]["odpoczywa_do"])

    def test_gdy_wszystkie_konta_odpoczywaja_dostaje_to_ktore_wroci_najwczesniej(self) -> None:
        self.asystent.odsun_konto("account-1", "limit", None)
        self.asystent.odsun_konto("account-2", "limit", {"reset": 1000.0 + 600})
        self.asystent.odsun_konto("konto-10", "limit", {"reset": 1000.0 + 3600})
        self.assertEqual(self.asystent.wybierz_konto([])[0], "account-2")

    def test_wszystkie_konta_wyprobowane_daje_czytelny_blad(self) -> None:
        wynik_limitu = [wiersz(type="result", subtype="error", is_error=True, result="usage limit reached")]
        self.uruchamiacz.procesy = [ProcesProbny(list(wynik_limitu)) for _ in range(3)]
        zdarzenia = self.zdarzenia()
        self.assertEqual(zdarzenia[-1]["typ"], "blad")
        self.assertEqual(zdarzenia[-1]["kod"], "brak-kont")
        self.assertIn("limit", zdarzenia[-1]["komunikat"])

    def test_kontrola_init_ostrzega_o_innym_modelu_i_serwerze_mcp_bez_polaczenia(self) -> None:
        init = wiersz(type="system", subtype="init", session_id="s", model="claude-sonnet-5", mcp_servers=[{"name": "danaco-programy", "status": "failed"}, {"name": "inny", "status": "connected"}])
        self.uruchamiacz.procesy = [ProcesProbny([init, tekst_delta("Gotowe."), wynik_ok("Gotowe.")])]
        self.zdarzenia()
        wpisy = "\n".join(t for _, t in self.wpisy)
        self.assertIn("proces działa na modelu claude-sonnet-5, a ustawienia wskazują claude-opus-5-5", wpisy)
        self.assertIn("serwer MCP danaco-programy ma stan failed", wpisy)
        self.assertNotIn("serwer MCP inny", wpisy)

    def test_kontrola_init_milczy_gdy_model_i_mcp_sa_poprawne(self) -> None:
        init = wiersz(type="system", subtype="init", session_id="s", model="claude-opus-5-5", mcp_servers=[{"name": "danaco-programy", "status": "connected"}])
        self.uruchamiacz.procesy = [ProcesProbny([init, tekst_delta("Gotowe."), wynik_ok("Gotowe.")])]
        self.zdarzenia()
        self.assertNotIn("proces działa na modelu", "\n".join(t for _, t in self.wpisy))

    def test_dostepnosc(self) -> None:
        self.assertEqual(self.asystent.dostepnosc(), (True, None))
        for zmiana, fragment in ((dict(wlaczony=False), "nie jest włączony"), (dict(code_cli=str(self.katalog / "brak")), "nie ma polecenia"), (dict(tokeny=str(self.katalog / "pusty")), "konta Claude")):
            self.u = self.ustawienia(**zmiana)
            dostepny, powod = self.asystent.dostepnosc()
            self.assertFalse(dostepny)
            self.assertIn(fragment, powod or "")
            with self.assertRaises(BladAkcji) as blad:
                self.asystent.rozpocznij(przygotuj_zapytanie({"pytanie": "a"}))
            self.assertEqual(blad.exception.kod, "asystent-niedostepny")
        self.u = dataclasses.replace(self.ustawienia(), serwer_akcji="danaco-server")
        self.assertIn("danaco-server", self.asystent.dostepnosc()[1] or "")

    def test_widok_stanu(self) -> None:
        widok = self.asystent.widok_stanu()
        self.assertTrue(widok["dostepny"])
        self.assertEqual([k["nazwa"] for k in widok["konta"]], ["account-1", "account-2", "konto-10"])
        self.assertEqual(widok["mowa"], {"rozpoznawanie": True, "synteza": True, "google": False})
        self.assertEqual(widok["limity"]["pytanie"], 4000)
        self.u = self.ustawienia(wlaczony=False)
        self.assertEqual(self.asystent.widok_stanu()["konta"], [])


class TestMowy(PodstawaAsystenta):
    def proces_rozpoznania(self, tekst: str = "Jak się ma serwer?") -> ProcesProbny:
        proces = ProcesProbny([])
        proces.wyjscie_binarne = json.dumps({"tekst": tekst, "czas_nagrania_s": 2.0}).encode()
        self.uruchamiacz.procesy = [proces]
        return proces

    def test_rozpoznawanie_lokalne_ma_audio_na_wejsciu_i_nie_ma_go_w_argumentach(self) -> None:
        proces = self.proces_rozpoznania("Jak się ma serwer? password=tajne1234")
        nagranie = b"RIFFnagranie-probne-" + bytes(range(50))
        tekst, rozpoznawanie = self.asystent.mowa.rozpoznaj(nagranie)
        self.assertEqual((tekst, rozpoznawanie), ("Jak się ma serwer? password=•••", "lokalnie"))
        self.assertTrue(any("rozpoznawanie=lokalnie" in t for _, t in self.wpisy), self.wpisy)
        polecenie = self.uruchamiacz.polecenia[0]
        self.assertEqual(polecenie[polecenie.index(str(self.python_mowy)):][:2], [str(self.python_mowy), "-I"])
        self.assertTrue(any(p.endswith("mowa_rozpoznawanie.py") for p in polecenie))
        self.assertIn(f"--unit=danaco-diagnostic-mowa-rozpoznawanie-{self.u.port}", polecenie)
        self.assertIn("--uid=danaco-nexus-agent", polecenie)
        self.assertNotIn(b"nagranie-probne", " ".join(polecenie).encode())
        wejscie = proces.stdin.getvalue()
        self.assertEqual(json.loads(wejscie.split(b"\n")[0])["jezyk"], "pl")
        self.assertTrue(wejscie.endswith(nagranie))
        self.assertEqual(self.google.wywolania, [])

    def test_klient_google_dostaje_sasiada_z_ffmpeg_i_jest_budowany_od_nowa_po_zmianie(self) -> None:
        zbudowane: list[tuple[Any, ...]] = []

        def fabryka(klucz: Path, ffmpeg: str, ffmpeg_zdalny: Any = None) -> KlientGooglePodstawiony:
            zbudowane.append((ffmpeg, ffmpeg_zdalny))
            klient = KlientGooglePodstawiony()
            klient.dostepny_ = True
            return klient
        sasiad = {"serwer": "danaco-server", "adresy": ["http://10.77.0.1:9180"], "ssh": "danaco-server-ssh", "ssh_konto": KONTO_SSH}
        mowa = {"google_klucz": str(self.katalog / "brak-klucza-google"), "ffmpeg": "/opt/ffmpeg", "ffmpeg_serwer": "danaco-server"}
        self.u = ustawienia_probne(self.katalog, sasiedzi=[sasiad], asystent={"wlaczony": True, "uzytkownik": KONTO_ASYSTENTA, "code_cli": str(self.code_cli), "tokeny": str(self.tokeny),
                                                                                "katalog_roboczy": str(self.katalog / "asystent"), "program": ["/opt/program"], "mowa": mowa})
        mowa_asystenta = asystent_mowa.MowaAsystenta(lambda: self.u, self.asystent.dostepnosc, lambda: self.katalog, fabryka_klienta=fabryka)
        self.assertIsNotNone(mowa_asystenta.klient_google())
        mowa_asystenta.klient_google()
        self.assertEqual(zbudowane, [("/opt/ffmpeg", FfmpegZdalny("danaco-server", KONTO_SSH, "danaco-server-ssh"))])
        self.u = self.ustawienia(mowa={"ffmpeg": "/opt/ffmpeg"})
        mowa_asystenta.klient_google()
        self.assertEqual(zbudowane[-1], ("/opt/ffmpeg", None))
        self.assertEqual(len(zbudowane), 2)

    def test_prawdziwy_klient_google_w_fabryce_zwraca_glosy_i_zamienia_nagranie_na_sasiedzie(self) -> None:
        """Fabryka buduje prawdziwą `KlientGoogle` z argumentami dokładnie tak, jak podaje je `MowaAsystenta`: błędny argument pozycyjny
        (sąsiad jako `otworz`) dawał `TypeError` przy liście głosów i uruchamiał lokalny `ffmpeg` przy rozpoznawaniu."""
        klucz = self.katalog / "klucz-google"
        klucz.write_text("klucz-probny\n", encoding="utf-8")
        zadania: list[str] = []
        polecenia: list[list[str]] = []

        class Odpowiedz(io.BytesIO):
            def __enter__(self) -> "Odpowiedz":
                return self

            def __exit__(self, *_: Any) -> None:
                return None

        def otworz(zadanie: Any, timeout: float = 0) -> Odpowiedz:
            zadania.append(zadanie.full_url)
            if "voices" in zadanie.full_url:
                return Odpowiedz(json.dumps({"voices": [{"name": "pl-PL-Chirp3-HD-Aoede", "ssmlGender": "FEMALE"}]}).encode("utf-8"))
            return Odpowiedz(json.dumps({"results": [{"alternatives": [{"transcript": "Sprawdź dysk."}]}]}).encode("utf-8"))

        def uruchom(polecenie: list[str], **opcje: Any) -> Any:
            polecenia.append(polecenie)
            return types.SimpleNamespace(returncode=0, stdout=b"\x01\x02" * 16000, stderr=b"")

        def fabryka(*argumenty: Any, **nazwane: Any) -> asystent_mowa.KlientGoogle:
            return asystent_mowa.KlientGoogle(*argumenty, otworz=otworz, uruchom=uruchom, **nazwane)
        sasiad = {"serwer": "danaco-server", "adresy": ["http://10.77.0.1:9180"], "ssh": "danaco-server-ssh", "ssh_konto": KONTO_SSH}
        mowa = {"google_klucz": str(klucz), "ffmpeg": "/opt/ffmpeg", "ffmpeg_serwer": "danaco-server", "piper": str(self.katalog / "brak-pipera")}
        self.u = ustawienia_probne(self.katalog, sasiedzi=[sasiad], asystent={"wlaczony": True, "uzytkownik": KONTO_ASYSTENTA, "code_cli": str(self.code_cli), "tokeny": str(self.tokeny),
                                                                                "katalog_roboczy": str(self.katalog / "asystent"), "program": ["/opt/program"], "mowa": mowa})
        mowa_asystenta = asystent_mowa.MowaAsystenta(lambda: self.u, self.asystent.dostepnosc, lambda: self.katalog, fabryka_klienta=fabryka)
        self.assertEqual([g["id"] for g in mowa_asystenta.glosy()], ["google:pl-PL-Chirp3-HD-Aoede"])
        self.assertEqual(mowa_asystenta.rozpoznaj(b"nagranie-webm"), ("Sprawdź dysk.", "google"))
        self.assertEqual(polecenia[0][-2:], ["danaco-server-ssh", "/opt/ffmpeg -nostdin -loglevel error -i pipe:0 -ac 1 -ar 16000 -f s16le pipe:1"])

    def test_domyslna_fabryka_klienta_przyjmuje_sasiada_jako_ffmpeg_zdalny(self) -> None:
        sasiad = {"serwer": "danaco-server", "adresy": ["http://10.77.0.1:9180"], "ssh": "danaco-server-ssh", "ssh_konto": KONTO_SSH}
        klucz = self.katalog / "klucz-google"
        klucz.write_text("klucz-probny\n", encoding="utf-8")
        mowa = {"google_klucz": str(klucz), "ffmpeg_serwer": "danaco-server"}
        self.u = ustawienia_probne(self.katalog, sasiedzi=[sasiad], asystent={"wlaczony": True, "uzytkownik": KONTO_ASYSTENTA, "code_cli": str(self.code_cli), "tokeny": str(self.tokeny),
                                                                                "katalog_roboczy": str(self.katalog / "asystent"), "program": ["/opt/program"], "mowa": mowa})
        klient = asystent_mowa.MowaAsystenta(lambda: self.u, self.asystent.dostepnosc, lambda: self.katalog).klient_google()
        self.assertIsNotNone(klient)
        self.assertEqual(klient._zdalny, FfmpegZdalny("danaco-server", KONTO_SSH, "danaco-server-ssh"))
        self.assertIs(klient._otworz, urllib.request.urlopen)

    def test_rozpoznawanie_google_ma_pierwszenstwo_i_nie_uruchamia_procesu(self) -> None:
        self.google.dostepny_ = True
        self.google.rozpoznanie = ("Sprawdź dzienniki usługi. token=abcdef123456", 3.0)
        tekst, rozpoznawanie = self.asystent.mowa.rozpoznaj(b"RIFFx")
        self.assertEqual((tekst, rozpoznawanie), ("Sprawdź dzienniki usługi. token=•••", "google"))
        self.assertEqual(self.uruchamiacz.polecenia, [])
        self.assertEqual(self.google.wywolania, [("rozpoznaj", b"RIFFx")])
        self.assertIn(self.u.serwer, self.google.frazy)

    def test_blad_google_przechodzi_na_model_lokalny_i_trafia_do_dziennika_bez_klucza(self) -> None:
        self.google.dostepny_ = True
        self.google.blad_rozpoznawania = True
        self.proces_rozpoznania("Dzień dobry")
        self.assertEqual(self.asystent.mowa.rozpoznaj(b"RIFFx"), ("Dzień dobry", "lokalnie"))
        wpisy = "\n".join(t for _, t in self.wpisy)
        self.assertIn("rozpoznawanie Google niedostępne", wpisy)
        self.assertNotIn("AIzaTAJNYKLUCZ", wpisy)

    def test_pusty_wynik_google_przy_dluzszym_nagraniu_jest_sprawdzany_modelem_lokalnym(self) -> None:
        self.google.dostepny_ = True
        self.google.rozpoznanie = ("", 4.0)
        self.proces_rozpoznania("Coś powiedziałem")
        self.assertEqual(self.asystent.mowa.rozpoznaj(b"RIFFx"), ("Coś powiedziałem", "lokalnie"))
        self.google.rozpoznanie = ("", 0.4)
        self.assertEqual(self.asystent.mowa.rozpoznaj(b"RIFFx"), ("", "google"))
        self.assertEqual(len(self.uruchamiacz.uzyte), 1)

    def test_pusty_wynik_google_bez_modelu_lokalnego_zwraca_pusty_tekst(self) -> None:
        self.google.dostepny_ = True
        self.google.rozpoznanie = ("", 4.0)
        self.u = self.ustawienia(mowa={"python_rozpoznawania": str(self.katalog / "brak")})
        self.assertEqual(self.asystent.mowa.rozpoznaj(b"RIFFx"), ("", "google"))

    def test_rozpoznawanie_bez_zadnego_programu_rozpoznawania_daje_czytelny_blad(self) -> None:
        self.google.dostepny_ = True
        self.google.blad_rozpoznawania = True
        self.u = self.ustawienia(mowa={"python_rozpoznawania": str(self.katalog / "brak")})
        with self.assertRaises(BladAkcji) as blad:
            self.asystent.mowa.rozpoznaj(b"RIFFx")
        self.assertEqual(blad.exception.kod, "mowa-blad")

    def test_rozpoznawanie_odrzuca_puste_za_duze_i_bledy(self) -> None:
        for nagranie in (b"", b"x" * (asystent.MAKS_NAGRANIA_B + 1)):
            with self.assertRaises(BladAkcji) as blad:
                self.asystent.mowa.rozpoznaj(nagranie)
            self.assertEqual(blad.exception.kod, "zle-zadanie")
        zepsuty = ProcesProbny([], kod=1)
        zepsuty.wyjscie_binarne = b"nie json"
        self.uruchamiacz.procesy = [zepsuty]
        with self.assertRaises(BladAkcji) as blad:
            self.asystent.mowa.rozpoznaj(b"RIFFx")
        self.assertEqual(blad.exception.kod, "mowa-blad")

    def test_blad_jednostki_rozpoznawania_trafia_do_dziennika_z_kodem_i_bez_sekretow(self) -> None:
        zepsuty = ProcesProbny([], kod=1)
        zepsuty.bledy_binarne = (b"Failed to start transient service unit: Unit danaco-diagnostic-mowa-rozpoznawanie-18999.service failed\n"
                                 b"Traceback: ModuleNotFoundError: No module named 'faster_whisper' password=tajne1234 token=sekretABCDEF99\n" + b"x" * 5000)
        self.uruchamiacz.procesy = [zepsuty]
        with self.assertRaises(BladAkcji) as blad:
            self.asystent.mowa.rozpoznaj(b"RIFFx")
        self.assertEqual(blad.exception.kod, "mowa-blad")
        wpis = next(t for _, t in self.wpisy if "rozpoznawanie lokalnie nieudane" in t)
        self.assertIn("kod=1", wpis)
        self.assertIn("Failed to start transient service unit", wpis)
        self.assertIn("No module named 'faster_whisper'", wpis)
        self.assertNotIn("tajne1234", wpis)
        self.assertNotIn("sekretABCDEF99", wpis)
        self.assertLess(len(wpis), asystent_mowa.MAKS_BLEDU_JEDNOSTKI_B + 200)
        polecenie = self.uruchamiacz.polecenia[0]
        self.assertIn("systemd-run", polecenie)
        self.assertEqual(self.uruchamiacz.opcje[0]["stderr"], subprocess.PIPE, "stderr jednostki musi być czytany, inaczej błąd startu znika bez śladu")

    def test_blad_jednostki_syntezy_trafia_do_dziennika_a_udana_synteza_nie(self) -> None:
        zepsuty = ProcesProbny([], kod=203)
        zepsuty.bledy_binarne = b"/opt/piper/piper: error while loading shared libraries: libonnxruntime.so\n"
        self.uruchamiacz.procesy = [zepsuty]
        with self.assertRaises(BladAkcji) as blad:
            self.asystent.mowa.syntezuj("Dzień dobry.")
        self.assertEqual(blad.exception.kod, "mowa-blad")
        wpis = next(t for _, t in self.wpisy if "synteza lokalnie nieudane" in t)
        self.assertIn("kod=203", wpis)
        self.assertIn("libonnxruntime.so", wpis)
        self.assertEqual(self.uruchamiacz.opcje[0]["stderr"], subprocess.PIPE)
        udany = ProcesProbny([])
        udany.wyjscie_binarne = b"RIFF" + b"\x00" * 40
        udany.bledy_binarne = b"ostrzezenie bez znaczenia\n"
        self.uruchamiacz.procesy = [udany]
        self.wpisy.clear()
        self.assertEqual(self.asystent.mowa.syntezuj("Dzień dobry.")[1], "audio/wav")
        self.assertFalse([t for _, t in self.wpisy if "nieudane" in t])

    def test_rozpoznawanie_lokalne_jedno_naraz_a_google_najwyzej_dwa(self) -> None:
        self.assertTrue(self.asystent.mowa._rozpoznawanie.acquire(blocking=False))
        with self.assertRaises(BladAkcji) as blad:
            self.asystent.mowa.rozpoznaj(b"RIFFx")
        self.assertEqual(blad.exception.kod, "mowa-zajeta")
        self.google.dostepny_ = True
        for _ in range(2):
            self.assertTrue(self.asystent.mowa._rozpoznawanie_google.acquire(blocking=False))
        with self.assertRaises(BladAkcji) as blad:
            self.asystent.mowa.rozpoznaj(b"RIFFx")
        self.assertEqual(blad.exception.kod, "mowa-zajeta")

    def test_wylaczona_mowa(self) -> None:
        self.u = self.ustawienia(mowa={"wlaczona": False})
        for dzialanie in (lambda: self.asystent.mowa.rozpoznaj(b"RIFFx"), lambda: self.asystent.mowa.syntezuj("Dzień dobry."), self.asystent.mowa.konfiguracja):
            with self.assertRaises(BladAkcji) as blad:
                dzialanie()
            self.assertEqual(blad.exception.kod, "mowa-wylaczona")

    def test_synteza_google_zwraca_mp3_wybranym_glosem_z_tempem(self) -> None:
        self.google.dostepny_ = True
        dzwiek, typ = self.asystent.mowa.syntezuj("**Usługa** działa — bez błędów. https://x.pl/a", "google:pl-PL-Chirp3-HD-Aoede", 1.25)
        self.assertEqual(typ, "audio/mpeg")
        self.assertEqual(self.google.wywolania, [("syntezuj", "Usługa działa , bez błędów. link", "google:pl-PL-Chirp3-HD-Aoede", 1.25)])
        self.assertTrue(dzwiek.startswith(b"\xff\xf3"))
        self.assertEqual(self.uruchamiacz.polecenia, [])

    def test_synteza_bez_glosu_bierze_domyslny_kobiecy_glos_google(self) -> None:
        self.google.dostepny_ = True
        self.asystent.mowa.syntezuj("Dzień dobry.")
        self.assertEqual(self.google.wywolania[0][2], "google:pl-PL-Chirp3-HD-Achernar")
        self.u = self.ustawienia(mowa={"glos_domyslny": "google:pl-PL-Chirp3-HD-Aoede"})
        self.asystent.mowa.syntezuj("Dzień dobry.")
        self.assertEqual(self.google.wywolania[1][2], "google:pl-PL-Chirp3-HD-Aoede")

    def test_synteza_odrzuca_zly_glos_i_pusty_tekst(self) -> None:
        self.google.dostepny_ = True
        for glos in ("../../etc/passwd", "google:", "google:a b", "inny:glos", "x" * 100):
            with self.assertRaises(BladAkcji) as blad:
                self.asystent.mowa.syntezuj("Dzień dobry.", glos)
            self.assertEqual(blad.exception.kod, "zle-zadanie", glos)
        with self.assertRaises(BladAkcji) as blad:
            self.asystent.mowa.syntezuj("``` ```")
        self.assertEqual(blad.exception.kod, "zle-zadanie")
        self.assertEqual(self.google.wywolania, [])

    def test_blad_syntezy_google_przechodzi_na_piper(self) -> None:
        self.google.dostepny_ = True
        self.google.blad_syntezy = True
        proces = ProcesProbny([])
        proces.wyjscie_binarne = b"RIFF....WAVEdane"
        self.uruchamiacz.procesy = [proces]
        dzwiek, typ = self.asystent.mowa.syntezuj("Dzień dobry.", "google:pl-PL-Chirp3-HD-Aoede")
        self.assertEqual((typ, dzwiek[:4]), ("audio/wav", b"RIFF"))
        self.assertIn("synteza Google niedostępna", "\n".join(t for _, t in self.wpisy))

    def test_synteza_lokalna_czyta_oczyszczony_tekst_przez_standardowe_wejscie(self) -> None:
        proces = ProcesProbny([])
        proces.wyjscie_binarne = b"RIFF....WAVEdane"
        self.uruchamiacz.procesy = [proces]
        dzwiek, typ = self.asystent.mowa.syntezuj("**Usługa** działa. Zobacz [raport](https://x.pl/a) `kod` ```akcja\n{}\n```", "lokalny:glos")
        self.assertEqual((typ, dzwiek[:4]), ("audio/wav", b"RIFF"))
        self.assertEqual(proces.stdin.getvalue().decode().strip(), "Usługa działa. Zobacz raport kod")
        polecenie = self.uruchamiacz.polecenia[0]
        self.assertEqual(polecenie[polecenie.index(str(self.piper)):][:2], [str(self.piper), "-q"])
        self.assertNotIn("Usługa", " ".join(polecenie))

    def test_synteza_bledy(self) -> None:
        zly = ProcesProbny([], kod=134)
        zly.wyjscie_binarne = b"nie wav"
        self.uruchamiacz.procesy = [zly]
        with self.assertRaises(BladAkcji) as blad:
            self.asystent.mowa.syntezuj("Dzień dobry.")
        self.assertEqual(blad.exception.kod, "mowa-blad")
        self.u = self.ustawienia(mowa={"piper": str(self.katalog / "brak")})
        with self.assertRaises(BladAkcji) as blad:
            self.asystent.mowa.syntezuj("Dzień dobry.")
        self.assertEqual(blad.exception.kod, "mowa-blad")

    def test_konfiguracja_glosow(self) -> None:
        self.google.dostepny_ = True
        konfiguracja = self.asystent.mowa.konfiguracja()
        self.assertEqual([g["id"] for g in konfiguracja["glosy"]], ["google:pl-PL-Chirp3-HD-Achernar", "google:pl-PL-Chirp3-HD-Aoede", "lokalny:glos"])
        self.assertEqual(konfiguracja["glosy"][-1]["nazwa"], "glos (lokalny)")
        self.assertEqual((konfiguracja["dostepna"], konfiguracja["glos_domyslny"]), (True, "google:pl-PL-Chirp3-HD-Achernar"))
        self.u = self.ustawienia(mowa={"glos_domyslny": "nie-ma-takiego"})
        self.assertEqual(self.asystent.mowa.konfiguracja()["glos_domyslny"], "google:pl-PL-Chirp3-HD-Achernar")
        self.google.dostepny_ = False
        self.assertEqual([g["id"] for g in self.asystent.mowa.konfiguracja()["glosy"]], ["lokalny:glos"])
        self.u = self.ustawienia(mowa={"piper": str(self.katalog / "brak")})
        self.assertEqual(self.asystent.mowa.konfiguracja(), {"dostepna": False, "glosy": [], "glos_domyslny": ""})

    def test_stan_mowy_dla_strony(self) -> None:
        self.assertEqual(self.asystent.widok_stanu()["mowa"], {"rozpoznawanie": True, "synteza": True, "google": False})
        self.google.dostepny_ = True
        self.assertEqual(self.asystent.widok_stanu()["mowa"], {"rozpoznawanie": True, "synteza": True, "google": True})
        self.u = self.ustawienia(mowa={"piper": str(self.katalog / "brak"), "python_rozpoznawania": str(self.katalog / "brak")})
        self.assertEqual(self.asystent.widok_stanu()["mowa"], {"rozpoznawanie": True, "synteza": True, "google": True})
        self.google.dostepny_ = False
        self.assertEqual(self.asystent.widok_stanu()["mowa"], {"rozpoznawanie": False, "synteza": False, "google": False})

    def test_tekst_do_czytania_zachowuje_cala_tresc(self) -> None:
        self.assertEqual(tekst_do_czytania("Wykonałem:\n```bash\nsudo systemctl restart danaco_caddy.service\n```\nPlik `/etc/caddy/Caddyfile`, 12 linii, 3.5 GB."),
                         "Wykonałem: Plik (ścieżka na ekranie) , 12 linii, 3.5 GB.")
        self.assertEqual(tekst_do_czytania("Zobacz https://x.pl/abc. Potem [raport](https://x.pl/r)."), "Zobacz link. Potem raport.")
        self.assertEqual(tekst_do_czytania("Tak.\n```akcja\n{\"serwer\": \"x\"}\n```"), "Tak.")

    def test_jednostki_mowy_maja_ograniczenia_konta_bez_uprawnien_i_ukryte_sciezki(self) -> None:
        polecenie = self.asystent.mowa.polecenie_izolowane("danaco-diagnostic-mowa-probna", 90, ["/opt/program", "arg"], pamiec="3G")
        wlasciwosci = [polecenie[i + 1] for i, a in enumerate(polecenie) if a == "-p"]
        for wymagana in ("NoNewPrivileges=yes", "ProtectSystem=strict", "PrivateTmp=yes", "PrivateDevices=yes", "CapabilityBoundingSet=", "RestrictSUIDSGID=yes", "MemoryMax=3G", "TasksMax=256", "RuntimeMaxSec=90"):
            self.assertIn(wymagana, wlasciwosci)
        self.assertIn(f"ReadWritePaths={self.katalog / 'asystent'}", wlasciwosci)
        ukryte = next(w for w in wlasciwosci if w.startswith("InaccessiblePaths="))
        for sciezka in (*self.u.asystent.mowa.ukryte, self.u.asystent.tokeny):
            self.assertIn(f"-{sciezka}", ukryte)
        self.assertEqual((polecenie[polecenie.index("--unit=danaco-diagnostic-mowa-probna")], f"--uid={self.u.asystent.mowa.uzytkownik}" in polecenie, f"--gid={self.u.asystent.mowa.uzytkownik}" in polecenie), ("--unit=danaco-diagnostic-mowa-probna", True, False))
        self.assertEqual(polecenie[-2:], ["/opt/program", "arg"])
        self.assertNotIn("--uid=root", polecenie)

    def test_synteza_nie_ucina_tekstu_tylko_odrzuca_za_dlugi(self) -> None:
        self.google.dostepny_ = True
        pelny = "a" * MAKS_TEKSTU_MOWY
        self.asystent.mowa.syntezuj(pelny, "google:pl-PL-Chirp3-HD-Aoede")
        self.assertEqual(self.google.wywolania[-1][1], pelny)
        with self.assertRaises(BladAkcji) as blad:
            self.asystent.mowa.syntezuj(pelny + "b", "google:pl-PL-Chirp3-HD-Aoede")
        self.assertEqual(blad.exception.kod, "zle-zadanie")
        self.assertIn("Podziel", blad.exception.komunikat)
        self.assertEqual(len(self.google.wywolania), 1)

    def test_tekst_do_czytania(self) -> None:
        self.assertEqual(tekst_do_czytania("Działa – bez błędów — sprawdzone."), "Działa , bez błędów , sprawdzone.")


class TestMowyNaSasiedzie(PodstawaAsystenta):
    """`asystent.mowa.mowa_serwer`: zapasowa mowa lokalna (rozpoznawanie i Piper) przez SSH na sąsiedzie; na tym serwerze nie ma żadnych programów mowy."""

    SASIAD = {"serwer": "danaco-nexus", "adresy": ["http://10.77.0.2:9180"], "ssh": "danaco-nexus", "ssh_konto": KONTO_SSH}
    PYTHON = "/danaco-nexus/danaco-programs/dzwiek/mowa/srodowisko/bin/python"
    PIPER = "/danaco-nexus/danaco-programs/dzwiek/lektor/piper/program/piper"
    GLOS = "/danaco-nexus/danaco-programs/modele/piper/pl_PL-gosia-medium.onnx"

    def setUp(self) -> None:
        super().setUp()
        self.enterContext(srodowisko.udawaj_root())
        self.ustaw_zdalna()

    def ustaw_zdalna(self, **mowa: Any) -> None:
        dane = {"wlaczony": True, "uzytkownik": KONTO_ASYSTENTA, "code_cli": str(self.code_cli), "tokeny": str(self.tokeny), "katalog_roboczy": str(self.katalog / "asystent"), "program": ["/opt/program"],
                "mowa": {"python_rozpoznawania": self.PYTHON, "model_rozpoznawania": "/danaco-nexus/danaco-programs/modele/whisper-large-v3-turbo", "piper": self.PIPER,
                         "glos": self.GLOS, "google_klucz": str(self.katalog / "brak-klucza-google"), "mowa_serwer": "danaco-nexus", **mowa}}
        self.u = ustawienia_probne(self.katalog, sasiedzi=[self.SASIAD], asystent=dane)

    def polecenie_zdalne(self) -> list[str]:
        return self.uruchamiacz.polecenia[-1]

    def proces(self, wyjscie: bytes, kod: int = 0) -> ProcesProbny:
        proces = ProcesProbny([], kod=kod)
        proces.wyjscie_binarne = wyjscie
        self.uruchamiacz.procesy = [proces]
        return proces

    def test_rozpoznawanie_idzie_przez_ssh_stalym_poleceniem_a_nagranie_standardowym_wejsciem(self) -> None:
        proces = self.proces(json.dumps({"tekst": "Jak się ma serwer?", "czas_nagrania_s": 2.0}).encode())
        nagranie = b"RIFFnagranie-probne-" + bytes(range(50))
        self.assertEqual(self.asystent.mowa.rozpoznaj(nagranie), ("Jak się ma serwer?", "lokalnie"))
        polecenie = self.polecenie_zdalne()
        self.assertEqual(polecenie[:7], ["setpriv", "--reuid", KONTO_SSH, "--regid", KONTO_SSH, "--init-groups", "ssh"])
        self.assertEqual(polecenie[-2], "danaco-nexus")
        self.assertNotIn("systemd-run", polecenie)
        zdalne = shlex.split(polecenie[-1])
        self.assertEqual(zdalne[:5], ["timeout", "-k", "5", "90", self.PYTHON])
        self.assertEqual(zdalne[5:7], ["-I", "-c"])
        self.assertIn("faster_whisper", zdalne[7])
        self.assertEqual(len(zdalne), 8)
        self.assertNotIn(b"nagranie-probne", " ".join(polecenie).encode())
        wejscie = proces.stdin.getvalue()
        parametry = json.loads(wejscie.split(b"\n")[0])
        self.assertEqual((parametry["model"], parametry["jezyk"]), ("/danaco-nexus/danaco-programs/modele/whisper-large-v3-turbo", "pl"))
        self.assertTrue(wejscie.endswith(nagranie))

    def test_polecenie_zdalne_nie_zalezy_od_tresci_nagrania_ani_tekstu(self) -> None:
        self.proces(json.dumps({"tekst": "a", "czas_nagrania_s": 1.0}).encode())
        self.asystent.mowa.rozpoznaj(b"RIFF-pierwsze")
        self.proces(json.dumps({"tekst": "b", "czas_nagrania_s": 1.0}).encode())
        self.asystent.mowa.rozpoznaj(b"RIFF-drugie; rm -rf /")
        self.assertEqual(self.uruchamiacz.polecenia[0], self.uruchamiacz.polecenia[1])
        self.proces(b"RIFF....WAVEdane")
        self.asystent.mowa.syntezuj("Pierwszy tekst; $(reboot)")
        pierwsze = self.polecenie_zdalne()
        self.proces(b"RIFF....WAVEdane")
        self.asystent.mowa.syntezuj("Drugi tekst `id`")
        self.assertEqual(pierwsze, self.polecenie_zdalne())

    def test_synteza_piperem_na_sasiedzie_czyta_tekst_ze_standardowego_wejscia(self) -> None:
        proces = self.proces(b"RIFF....WAVEdane")
        dzwiek, typ = self.asystent.mowa.syntezuj("**Usługa** działa. Zobacz [raport](https://x.pl/a)", "lokalny:pl_PL-gosia-medium", 1.25)
        self.assertEqual((typ, dzwiek[:4]), ("audio/wav", b"RIFF"))
        polecenie = self.polecenie_zdalne()
        zdalne = shlex.split(polecenie[-1])
        self.assertEqual(zdalne, ["timeout", "-k", "5", "90", self.PIPER, "-q", "-m", self.GLOS, "--sentence_silence", "0.15", "--length_scale", "0.800", "-f", "-"])
        self.assertNotIn("Usługa", " ".join(polecenie))
        self.assertEqual(proces.stdin.getvalue().decode().strip(), "Usługa działa. Zobacz raport")

    def test_sciezki_z_ustawien_sa_cytowane_w_poleceniu_zdalnym(self) -> None:
        zla = "/opt/mowa; rm -rf /tmp/x $(id)/piper"
        self.ustaw_zdalna(piper=zla)
        self.proces(b"RIFF....WAVEdane")
        self.asystent.mowa.syntezuj("Dzień dobry.")
        zdalne = shlex.split(self.polecenie_zdalne()[-1])
        self.assertEqual(zdalne[4], zla)
        self.assertEqual(len(zdalne), 14)

    def test_mowa_na_sasiedzie_nie_wymaga_plikow_na_tym_serwerze(self) -> None:
        # Ścieżki programów mowy w katalogu testu, w którym niczego nie ma: wynik nie zależy od tego, czy na serwerze testów istnieją prawdziwe pliki Pipera i Whispera.
        brak = self.katalog / "brak-programow-mowy"
        python, piper = brak / "python", brak / "piper"
        self.ustaw_zdalna(python_rozpoznawania=str(python), model_rozpoznawania=str(brak / "model-rozpoznawania"), piper=str(piper), glos=str(brak / "pl_PL-gosia-medium.onnx"))
        self.assertFalse(python.exists())
        self.assertFalse(piper.exists())
        self.assertTrue(self.asystent.mowa.lokalne_rozpoznawanie())
        self.assertTrue(self.asystent.mowa.lokalna_synteza())
        self.assertEqual(self.asystent.widok_stanu()["mowa"], {"rozpoznawanie": True, "synteza": True, "google": False})
        konfiguracja = self.asystent.mowa.konfiguracja()
        self.assertEqual([g["id"] for g in konfiguracja["glosy"]], ["lokalny:pl_PL-gosia-medium"])
        self.assertEqual(konfiguracja["glosy"][0]["nazwa"], "Gosia (lokalny)")

    def test_bez_ustawienia_mowa_dziala_lokalnie_jak_dotad(self) -> None:
        self.u = self.ustawienia()
        self.assertEqual(self.asystent.mowa._zdalna(), None)
        self.proces(json.dumps({"tekst": "x", "czas_nagrania_s": 1.0}).encode())
        self.asystent.mowa.rozpoznaj(b"RIFFx")
        self.assertIn("--uid=danaco-nexus-agent", self.polecenie_zdalne())

    def test_google_ma_pierwszenstwo_przed_mowa_na_sasiedzie(self) -> None:
        self.google.dostepny_ = True
        self.google.rozpoznanie = ("Sprawdź dzienniki.", 3.0)
        self.assertEqual(self.asystent.mowa.rozpoznaj(b"RIFFx"), ("Sprawdź dzienniki.", "google"))
        self.assertEqual(self.uruchamiacz.polecenia, [])

    def test_bledy_ssh_brak_programu_i_limit_czasu_trafiaja_do_dziennika_a_strona_dostaje_zwykly_komunikat(self) -> None:
        for kod, powod in ((255, "brak połączenia SSH z serwerem danaco-nexus"), (127, "na serwerze danaco-nexus nie ma programu mowy"),
                           (124, "program mowy na serwerze danaco-nexus przekroczył limit czasu")):
            for dzialanie in (lambda: self.asystent.mowa.rozpoznaj(b"RIFFx"), lambda: self.asystent.mowa.syntezuj("Dzień dobry.")):
                with self.subTest(kod=kod):
                    self.proces(b"", kod=kod)
                    with self.assertRaises(BladAkcji) as blad:
                        dzialanie()
                    self.assertEqual(blad.exception.kod, "mowa-blad")
                    self.assertNotIn("SSH", blad.exception.komunikat)
                    self.assertIn(powod, "\n".join(t for _, t in self.wpisy))
                    self.wpisy.clear()

    def test_zwykla_porazka_programu_mowy_nie_jest_podawana_jako_blad_polaczenia(self) -> None:
        self.proces(b"nie json", kod=1)
        with self.assertRaises(BladAkcji):
            self.asystent.mowa.rozpoznaj(b"RIFFx")
        self.assertNotIn("niedostępna", "\n".join(t for _, t in self.wpisy))

    def test_przekroczenie_czasu_rozmowy_ssh_zabija_proces_i_daje_blad(self) -> None:
        class Zawieszony(ProcesProbny):
            def communicate(self, wejscie=None, timeout=None):
                if not self.zabity:
                    raise subprocess.TimeoutExpired("ssh", timeout)
                return b"", b""

        zawieszony = Zawieszony([])
        self.uruchamiacz.procesy = [zawieszony]
        with self.assertRaises(BladAkcji) as blad:
            self.asystent.mowa.syntezuj("Dzień dobry.")
        self.assertEqual(blad.exception.kod, "mowa-blad")
        self.assertTrue(zawieszony.zabity)

    def test_na_drugim_serwerze_bez_klucza_ssh_mowa_nie_jest_uznana_za_zdalna(self) -> None:
        self.u = ustawienia_probne(self.katalog, sasiedzi=[{**self.SASIAD, "ssh": None}], asystent={"wlaczony": True, "uzytkownik": KONTO_ASYSTENTA, "mowa": {"google_klucz": str(self.katalog / "brak")}})
        self.assertIsNone(self.asystent.mowa._zdalna())
