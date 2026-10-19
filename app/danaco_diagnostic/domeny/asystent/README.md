# app/danaco_diagnostic/domeny/asystent

## Cel
Domena asystenta AI (warstwa 4): rozmowa właściciela z Code CLI uruchamianym na koncie asystenta w osobnej jednostce systemd według miejsca
`danaco-official/asystent` z repozytorium konfiguracji, kontekst ekranu i skrót stanu serwerów w treści dla modelu, konta modelu z odpoczynkiem
po limicie, zapamiętane rozmowy z sesjami Code CLI, załączniki, instrukcja i ustawienia właściciela z okna „Ustawienia asystenta”, diagnoza toru
rozmowy oraz mowa: rozpoznawanie i czytanie na głos przez Google Cloud, a zapasowo lokalnie (faster-whisper, Piper) w jednostkach systemd na koncie
bez uprawnień albo na sąsiedzie przez SSH. Każde polecenie zmieniające wykonane przez asystenta trafia do dziennika akcji usługi.

## Kto korzysta
- `danaco_diagnostic/usluga/kompozycja.py` — tworzy `usluga.Asystent` przy starcie usługi.
- `danaco_diagnostic/serwer.py` — trasy `/api/asystent/*` (`usluga.przygotuj_zapytanie`, `zalaczniki.MAKS_ZALACZNIKA_B`, `ustawienia`); pole `engine`
  odpowiedzi `/api/asystent/rozpoznaj` to kontrakt pól JSON (wewnątrz: `rozpoznawanie`).
- `danaco_diagnostic/polecenia/asystent.py` — podpolecenie `asystent -` (`proces.main`, uruchamiane przez `systemd-run` na koncie miejsca).
- `danaco_diagnostic/polecenia/sprawdzenie.py` — kontrola miejsca (`miejsce.wczytaj`) i plików mowy na sąsiedzie (`mowa_zdalna.brakujace_pliki`).
- Komponenty `szablon/komponenty/asystent/`, `ustawienia-asystenta/`, `pasek-wierzch/` czytają zdarzenia strumienia i odpowiedzi tras.
- Zasoby: `app/asystent/instrukcja.txt` (domyślna instrukcja; ścieżka liczona od `usluga.py` jako `parents[3] / "asystent"`).
- Dawne ścieżki `danaco_diagnostic/asystent*.py` i `mowa_*.py` to aliasy zgodności (etap 1 migracji), usuwane w fali 3.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | docstring domeny, `KODY_BLEDOW`, `__all__` — bez importów modułów (warstwa 4) | program (repozytorium) | tak |
| `usluga.py` | klasa `Asystent` (dostępność, diagnoza, konta, rozmowy, załączniki, pliki robocze, jednostka `systemd-run`), `Przebieg` (jedna odpowiedź), `Tlumacz` (strumień Code CLI → zdarzenia), `przygotuj_zapytanie`, instrukcja i propozycje napraw (warstwa 4; podział na `konta.py`/`strumien.py` odłożony) | program (repozytorium) | tak |
| `miejsce.py` | wiersz polecenia miejsca Code CLI (`danaco-code-cli command`), walidacja i `RuntimeMaxSec` w składni systemd (warstwa 4) | program (repozytorium) | tak |
| `mowa.py` | `MowaAsystenta`: rozpoznawanie i synteza (Google, jednostki lokalne, sąsiad), głosy, dziennik błędów jednostek (warstwa 4) | program (repozytorium) | tak |
| `mowa_google.py` | klient Google Cloud Text-to-Speech i Speech-to-Text, ffmpeg lokalnie albo na sąsiedzie (warstwa 4) | program (repozytorium) | tak |
| `mowa_zdalna.py` | `SasiadMowy`, stałe polecenia dla programów mowy na sąsiedzie (polecenie SSH i uruchomienie jednorazowe z wykonawcy zdalnego `serwery/zdalne.py`), wspólne polecenie Pipera, kody błędów SSH, sprawdzenie plików na sąsiedzie (warstwa 4) | program (repozytorium) | tak |
| `mowa_rozpoznawanie.py` | skrypt rozpoznawania (faster-whisper) uruchamiany w obcym środowisku Pythona; bez importów pakietu, treść wysyłana przez SSH (warstwa 4) | program (repozytorium) | tak |
| `polecenia.py` | klasyfikacja poleceń asystenta (odczyt / zmiana), opisy kroków dla panelu (warstwa 4) | program (repozytorium) | tak |
| `proces.py` | proces na koncie miejsca: Code CLI z kluczem konta w potoku i treścią na wejściu; bez importów reszty programu (warstwa 4) | program (repozytorium) | tak |
| `rozmowy.py` | plik `rozmowy.json`, historia wiadomości, sesje Code CLI (usuwanie do kosza), `WZOR_ROZMOWY`, `WZOR_SESJI` (warstwa 4) | program (repozytorium) | tak |
| `ustawienia.py` | ustawienia właściciela (`ustawienia-asystenta.json`), instrukcja z historią wersji, `WZOR_GLOSU`, zapis atomowy (warstwa 4) | program (repozytorium) | tak |
| `zalaczniki.py` | załączniki rozmowy: walidacja typu, rozmiaru i nazwy, zapis w katalogu roboczym przez deskryptory (warstwa 4) | program (repozytorium) | tak |
| `README.md` | ten opis | administrator | tak |

## Sprzątanie
Dane asystenta leżą w `ustawienia.katalog_danych_asystenta` (`rozmowy.json`, `ustawienia-asystenta.json`, `instrukcja.txt`, `instrukcja-wersje/`,
`konfiguracja/` z sesjami Code CLI); rozmowy ponad limit i starsze niż okres przechowywania znikają przy zapisie razem z sesjami (do kosza serwera)
i załącznikami. Katalog roboczy (`asystent.katalog_roboczy`, tmpfs) z `stan.json`, `instrukcja.txt`, `zalaczniki/` znika przy restarcie serwera;
załączniki rozmowy są kasowane z rozmową. Jednostki mowy lokalnej i jednostka asystenta są przejściowe (`systemd-run --collect`).
