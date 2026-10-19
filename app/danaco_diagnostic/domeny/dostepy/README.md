# app/danaco_diagnostic/domeny/dostepy

## Cel
Domena dostępów (warstwa 4) — ekran „Dostępy”: model kont, kluczy, konsol i plików z repozytorium danaco-config (`danaco-server-config/diagnostic/dostepy.json`,
bez modelu wartości startowe programu z `diagnostic-config/dostepy.json`), skutki zmiany modelu w plikach konfiguracji (generator czystych treści),
klucze SSH zakładane na serwerach źródłowych, akcje `zapisz-dostepy`, `wdroz-dostepy`, `zastosuj-dostepy`, `dostepy-klucze` oraz kontrola dostępu
do komputera właściciela przed każdym połączeniem (`danaco-diagnostic dostep-komputera`).

## Kto korzysta
`akcje_zarzadzania.py` (rejestr `MODULY`, `TYLKO_LOKALNIE`), `serwer.py` (`GET /api/dostepy`), `config_zasoby.py` (rodzaj `dostepy` podglądu zmian),
`terminal.py` (`WZOR_ID_KONSOLI`, konto terminala z modelu), `polecenia/dostep_komputera.py` (`dostep-komputera`), `testy/podstawa.py` (model próbny). Do fali 3 także
przez aliasy w korzeniu pakietu (`danaco_diagnostic/dostepy.py`, `dostepy_akcje.py`, `dostepy_klucze.py`, `dostepy_skutki.py`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | docstring domeny, `KODY_BLEDOW` (kody odmów tej domeny → status HTTP), `__all__` (warstwa 4) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `model.py` | schemat i odczyt modelu dostępów (`Model`, `z_tekstu`, `wczytaj`), klucze wynikające z modelu, pola wyboru ekranu, polecenia kont technicznych (warstwa 4) | administrator | tak |
| `akcje.py` | odczyt ekranu, podgląd zmiany (`zbuduj_zmiane`), akcje zapisu, wdrożenia i zastosowania, kontrola programów kroków (`sprawdz_programy`), dostęp do komputera (warstwa 4) | administrator | tak |
| `klucze.py` | założenie brakujących par kluczy SSH poza sandboxem usługi i odczyt kluczy publicznych z odciskiem (warstwa 4) | administrator | tak |
| `skutki.py` | treści plików danaco-config po zastosowaniu modelu: konta, rejestr kluczy, autoryzacje, sudoers, manifest, AllowUsers, ssh_config, pc-access.tsv, wpisy automatów i asystenta (warstwa 4) | administrator | tak |

## Sprzątanie
Nic nie przyrasta na dysku: klucze prywatne powstają w katalogu sekretów serwera źródłowego i nie są nadpisywane; stan ostatniego zastosowania
(`_ZADANIE`) żyje w pamięci usługi do jej restartu.
