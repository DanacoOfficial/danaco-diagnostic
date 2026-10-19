"""Klient Google Cloud do mowy: głosy, synteza, rozpoznawanie, błędy usługi i ffmpeg (bez sieci: żądania i program podstawione)."""

import base64
import inspect
import io
import json
import subprocess
import tempfile
import unittest
import urllib.error
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic.kontekst import SRODOWISKO_POLECEN
from danaco_diagnostic.mowa_google import BladGoogle, FfmpegZdalny, KlientGoogle, polecenie_ffmpeg_zdalne

from .pomoce import srodowisko

KLUCZ = "AIzaProbnyKluczDoTestow0123456789abcd"
KONTO_SSH = "danaco-official"  # konto właściciela, z którego usługa łączy się przez SSH z sąsiadem (`ssh_konto`); nie musi istnieć w systemie testów


class Odpowiedz(io.BytesIO):
    def __enter__(self) -> "Odpowiedz":
        return self

    def __exit__(self, *_: Any) -> None:
        return None


class PodstawaKlienta(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.klucz = Path(tmp.name) / "klucz"
        self.klucz.write_text(KLUCZ + "\n", encoding="utf-8")
        self.zadania: list[Any] = []
        self.odpowiedzi: list[Any] = []
        self.polecenia: list[list[str]] = []
        self.opcje_uruchomien: list[dict[str, Any]] = []
        self.pcm = b"\x01\x02" * 16000
        self.czas = [0.0]
        self.klient = KlientGoogle(self.klucz, "ffmpeg", self.otworz, self.uruchom, lambda: self.czas[0])

    def otworz(self, zadanie: Any, timeout: float = 0) -> Odpowiedz:
        self.zadania.append(zadanie)
        odpowiedz = self.odpowiedzi.pop(0)
        if isinstance(odpowiedz, Exception):
            raise odpowiedz
        return Odpowiedz(json.dumps(odpowiedz).encode("utf-8"))

    def uruchom(self, polecenie: list[str], **opcje: Any) -> subprocess.CompletedProcess:
        self.polecenia.append(polecenie)
        self.opcje_uruchomien.append(opcje)
        return subprocess.CompletedProcess(polecenie, 0, stdout=self.pcm, stderr=b"")

    def blad_http(self, kod: int, komunikat: str) -> urllib.error.HTTPError:
        return urllib.error.HTTPError("https://x", kod, "blad", {}, io.BytesIO(json.dumps({"error": {"message": komunikat}}).encode("utf-8")))  # type: ignore[arg-type]


class TestGlosow(PodstawaKlienta):
    LISTA = {"voices": [
        {"name": "pl-PL-Wavenet-A", "ssmlGender": "FEMALE"}, {"name": "pl-PL-Chirp3-HD-Charon", "ssmlGender": "MALE"},
        {"name": "pl-PL-Chirp3-HD-Aoede", "ssmlGender": "FEMALE"}, {"name": "pl-PL-Chirp3-HD-Achernar", "ssmlGender": "FEMALE"}, {"name": "pl-PL-Neural2-B", "ssmlGender": "MALE"},
    ]}

    def test_najlepsza_rodzina_kobiece_najpierw_z_etykietami(self) -> None:
        self.odpowiedzi = [self.LISTA]
        self.assertEqual(self.klient.glosy(), [
            {"id": "google:pl-PL-Chirp3-HD-Achernar", "nazwa": "Achernar (kobieta)"}, {"id": "google:pl-PL-Chirp3-HD-Aoede", "nazwa": "Aoede (kobieta)"},
            {"id": "google:pl-PL-Chirp3-HD-Charon", "nazwa": "Charon (mężczyzna)"},
        ])
        zadanie = self.zadania[0]
        self.assertEqual(zadanie.get_header("X-goog-api-key"), KLUCZ)
        self.assertIn("languageCode=pl-PL", zadanie.full_url)
        self.assertNotIn(KLUCZ, zadanie.full_url)

    def test_starsza_rodzina_gdy_brak_chirp3(self) -> None:
        self.odpowiedzi = [{"voices": [{"name": "pl-PL-Wavenet-A", "ssmlGender": "FEMALE"}, {"name": "pl-PL-Neural2-B", "ssmlGender": "MALE"}]}]
        self.assertEqual([g["id"] for g in self.klient.glosy()], ["google:pl-PL-Neural2-B"])

    def test_lista_jest_w_pamieci_przez_6_godzin_a_blad_zostawia_poprzednia(self) -> None:
        self.odpowiedzi = [self.LISTA]
        pierwsza = self.klient.glosy()
        self.assertEqual(self.klient.glosy(), pierwsza)
        self.assertEqual(len(self.zadania), 1)
        self.czas[0] = 6 * 3600 + 1
        self.odpowiedzi = [self.blad_http(503, "chwilowo")]
        self.assertEqual(self.klient.glosy(), pierwsza)
        self.assertEqual(len(self.zadania), 2)

    def test_lista_glosow_jest_pobierana_poza_blokada_klienta(self) -> None:
        # Zapytanie o głosy trwa do 20 s; trzymanie blokady przez ten czas wstrzymywało równoległą syntezę, która też czyta listę.
        zablokowana: list[bool] = []

        def otworz(zadanie: Any, timeout: float = 0) -> Odpowiedz:
            zablokowana.append(self.klient._blokada.locked())
            return Odpowiedz(json.dumps(self.LISTA).encode("utf-8"))

        self.klient = KlientGoogle(self.klucz, "ffmpeg", otworz, self.uruchom, lambda: self.czas[0])
        self.assertEqual(len(self.klient.glosy()), 3)
        self.assertEqual(len(self.klient.glosy()), 3)
        self.assertEqual(zablokowana, [False])

    def test_bez_klucza_nie_jest_dostepny_i_daje_pusta_liste(self) -> None:
        self.klucz.write_text("  \n", encoding="utf-8")
        self.assertFalse(self.klient.dostepny())
        self.assertEqual(self.klient.glosy(), [])
        self.klucz.unlink()
        self.assertFalse(self.klient.dostepny())
        self.assertEqual(self.zadania, [])


class TestSyntezy(PodstawaKlienta):
    def test_zadanie_zawiera_glos_tempo_i_zwraca_mp3(self) -> None:
        self.odpowiedzi = [{"audioContent": base64.b64encode(b"\xff\xf3dzwiek").decode()}]
        self.assertEqual(self.klient.syntezuj("Dzień dobry.", "google:pl-PL-Chirp3-HD-Aoede", 1.2), b"\xff\xf3dzwiek")
        zadanie = self.zadania[0]
        tresc = json.loads(zadanie.data)
        self.assertEqual(tresc["voice"], {"languageCode": "pl-PL", "name": "pl-PL-Chirp3-HD-Aoede"})
        self.assertEqual((tresc["input"]["text"], tresc["audioConfig"]), ("Dzień dobry.", {"audioEncoding": "MP3", "speakingRate": 1.2}))
        self.assertEqual(zadanie.get_method(), "POST")
        self.assertEqual(zadanie.get_header("Content-type"), "application/json")

    def test_tempo_jest_ograniczone_do_zakresu_google(self) -> None:
        self.odpowiedzi = [{"audioContent": "AA=="}, {"audioContent": "AA=="}]
        self.klient.syntezuj("a", "google:x", 9)
        self.klient.syntezuj("a", "google:x", 0.1)
        self.assertEqual([json.loads(z.data)["audioConfig"]["speakingRate"] for z in self.zadania], [2.0, 0.5])

    def test_bledy_http_i_sieci_nie_ujawniaja_klucza(self) -> None:
        self.odpowiedzi = [self.blad_http(403, "API key not valid"), urllib.error.URLError("brak sieci"), TimeoutError(), {"brak": "dzwieku"}]
        komunikaty = []
        for _ in range(4):
            with self.assertRaises(BladGoogle) as blad:
                self.klient.syntezuj("a", "google:x")
            komunikaty.append(str(blad.exception))
        self.assertIn("HTTP 403: API key not valid", komunikaty[0])
        self.assertIn("Brak połączenia z Google Cloud", komunikaty[1])
        self.assertIn("Brak połączenia", komunikaty[2])
        self.assertIn("nie zwrócił dźwięku", komunikaty[3])
        self.assertFalse([k for k in komunikaty if KLUCZ in k])

    def test_brak_klucza_to_blad(self) -> None:
        self.klucz.unlink()
        with self.assertRaises(BladGoogle):
            self.klient.syntezuj("a", "google:x")


class TestRozpoznawania(PodstawaKlienta):
    def test_nagranie_idzie_przez_ffmpeg_do_16_khz_mono_a_tekst_jest_sklejony(self) -> None:
        self.odpowiedzi = [{"results": [{"alternatives": [{"transcript": " Sprawdź dzienniki. "}]}, {"alternatives": [{"transcript": "I zrestartuj usługę."}]}, {"alternatives": []}]}]
        tekst, czas = self.klient.rozpoznaj(b"nagranie")
        self.assertEqual((tekst, czas), ("Sprawdź dzienniki. I zrestartuj usługę.", 1.0))
        polecenie = self.polecenia[0]
        self.assertEqual(polecenie[0], "ffmpeg")
        self.assertEqual(polecenie[polecenie.index("-ac") + 1], "1")
        self.assertEqual(polecenie[polecenie.index("-ar") + 1], "16000")
        self.assertEqual(polecenie[polecenie.index("-f") + 1], "s16le")
        tresc = json.loads(self.zadania[0].data)
        self.assertEqual(tresc["config"], {"encoding": "LINEAR16", "sampleRateHertz": 16000, "languageCode": "pl-PL", "model": "default", "enableAutomaticPunctuation": True})
        self.assertEqual(base64.b64decode(tresc["audio"]["content"]), self.pcm)
        # Lokalny ffmpeg dostaje to samo okrojone środowisko usługi co polecenie zdalne; język rozpoznawania nie jest parametrem (zawsze polski).
        self.assertEqual(self.opcje_uruchomien[0]["env"], SRODOWISKO_POLECEN)
        self.assertEqual(list(inspect.signature(KlientGoogle.rozpoznaj).parameters), ["self", "nagranie", "frazy"])

    def test_frazy_trafiaja_do_kontekstu_rozpoznawania_z_limitem(self) -> None:
        self.odpowiedzi = [{}, {}]
        self.klient.rozpoznaj(b"nagranie", frazy=("danaco-nexus", "danaco-server"))
        self.assertEqual(json.loads(self.zadania[0].data)["config"]["speechContexts"], [{"phrases": ["danaco-nexus", "danaco-server"], "boost": 15}])
        self.klient.rozpoznaj(b"nagranie", frazy=tuple(f"serwer-{n}" for n in range(150)))
        self.assertEqual(len(json.loads(self.zadania[1].data)["config"]["speechContexts"][0]["phrases"]), 100)

    def test_zbyt_krotkie_nagranie_nie_jest_wysylane(self) -> None:
        self.pcm = b"\x00\x00" * 100
        self.assertEqual(self.klient.rozpoznaj(b"nagranie"), ("", 0.00625))
        self.assertEqual(self.zadania, [])

    def test_brak_wynikow_to_pusty_tekst(self) -> None:
        self.odpowiedzi = [{}]
        self.assertEqual(self.klient.rozpoznaj(b"nagranie")[0], "")

    def test_ffmpeg_nie_odczytal_nagrania_albo_nie_istnieje(self) -> None:
        self.uruchom = lambda polecenie, **opcje: subprocess.CompletedProcess(polecenie, 1, stdout=b"", stderr=b"blad")  # type: ignore[method-assign]
        klient = KlientGoogle(self.klucz, "ffmpeg", self.otworz, self.uruchom)
        with self.assertRaises(BladGoogle) as blad:
            klient.rozpoznaj(b"smieci")
        self.assertIn("odczytać nagrania", str(blad.exception))

        def brak(*_: Any, **__: Any) -> Any:
            raise FileNotFoundError(2, "brak")
        with self.assertRaises(BladGoogle):
            KlientGoogle(self.klucz, "ffmpeg", self.otworz, brak).rozpoznaj(b"x")

    def test_plik_tymczasowy_z_nagraniem_znika(self) -> None:
        self.odpowiedzi = [{}]
        self.klient.rozpoznaj(b"nagranie")
        sciezka = Path(next(a for a in self.polecenia[0] if "asystent-nagranie-" in a))
        self.assertFalse(sciezka.exists())


if __name__ == "__main__":
    unittest.main()


class TestFfmpegZdalny(PodstawaKlienta):
    ZDALNY = FfmpegZdalny("danaco-nexus", KONTO_SSH, "danaco-nexus")

    def setUp(self) -> None:
        super().setUp()
        self.enterContext(srodowisko.udawaj_root())
        self.opcje: list[dict[str, Any]] = []
        self.kod = 0
        self.klient = KlientGoogle(self.klucz, "ffmpeg", self.otworz, self.uruchom_zdalnie, lambda: self.czas[0], ffmpeg_zdalny=self.ZDALNY)

    def uruchom_zdalnie(self, polecenie: list[str], **opcje: Any) -> subprocess.CompletedProcess:
        self.polecenia.append(polecenie)
        self.opcje.append(opcje)
        if isinstance(self.kod, Exception):
            raise self.kod
        return subprocess.CompletedProcess(polecenie, self.kod, stdout=self.pcm if self.kod == 0 else b"", stderr=b"komunikat ssh")

    def test_polecenie_idzie_przez_ssh_na_sasiada_a_nagranie_standardowym_wejsciem(self) -> None:
        self.odpowiedzi = [{"results": [{"alternatives": [{"transcript": "Sprawdź dysk."}]}]}]
        self.assertEqual(self.klient.rozpoznaj(b"nagranie-webm"), ("Sprawdź dysk.", 1.0))
        polecenie = self.polecenia[0]
        self.assertEqual(polecenie[:7], ["setpriv", "--reuid", KONTO_SSH, "--regid", KONTO_SSH, "--init-groups", "ssh"])
        self.assertEqual(polecenie[-2], "danaco-nexus")
        self.assertEqual(polecenie[-1], "ffmpeg -nostdin -loglevel error -i pipe:0 -ac 1 -ar 16000 -f s16le pipe:1")
        self.assertEqual(self.opcje[0]["input"], b"nagranie-webm")
        self.assertEqual(self.opcje[0]["timeout"], 60.0)
        self.assertTrue(self.opcje[0]["capture_output"])
        self.assertNotIn("stdin", self.opcje[0])

    def test_nagranie_nie_trafia_do_wiersza_polecenia_ani_do_pliku_lokalnego(self) -> None:
        self.odpowiedzi = [{}]
        with mock.patch.object(tempfile, "NamedTemporaryFile", side_effect=AssertionError("plik lokalny")):
            self.klient.rozpoznaj(b"TAJNA-TRESC-NAGRANIA")
        self.assertNotIn("TAJNA-TRESC-NAGRANIA", " ".join(self.polecenia[0]))

    def test_nazwa_programu_z_ustawien_jest_cytowana_w_poleceniu_zdalnym(self) -> None:
        self.assertEqual(polecenie_ffmpeg_zdalne("/opt/moj ffmpeg;x").split(" -nostdin")[0], "'/opt/moj ffmpeg;x'")

    def test_brak_polaczenia_ssh_daje_czytelny_komunikat_bez_tresci_bledu_ssh(self) -> None:
        self.kod = 255
        with self.assertRaises(BladGoogle) as blad:
            self.klient.rozpoznaj(b"x")
        self.assertIn("Brak połączenia SSH z serwerem danaco-nexus", str(blad.exception))
        self.assertNotIn("komunikat ssh", str(blad.exception))
        self.assertEqual(self.zadania, [])

    def test_brak_ffmpeg_na_sasiedzie_i_nieczytelne_nagranie(self) -> None:
        self.kod = 127
        with self.assertRaisesRegex(BladGoogle, "Na serwerze danaco-nexus nie ma programu ffmpeg"):
            self.klient.rozpoznaj(b"x")
        self.kod = 183
        with self.assertRaisesRegex(BladGoogle, "odczytać nagrania"):
            self.klient.rozpoznaj(b"smieci")

    def test_przekroczenie_czasu_i_brak_programu_ssh(self) -> None:
        self.kod = subprocess.TimeoutExpired("ssh", 60.0)
        with self.assertRaisesRegex(BladGoogle, "nie odpowiedział na czas"):
            self.klient.rozpoznaj(b"x")
        self.kod = FileNotFoundError(2, "brak")
        with self.assertRaisesRegex(BladGoogle, "przez SSH"):
            self.klient.rozpoznaj(b"x")

    def test_bez_serwera_ffmpeg_dziala_lokalnie_jak_dotad(self) -> None:
        self.odpowiedzi = [{}]
        KlientGoogle(self.klucz, "ffmpeg", self.otworz, self.uruchom, lambda: self.czas[0]).rozpoznaj(b"nagranie")
        self.assertEqual(self.polecenia[0][0], "ffmpeg")
