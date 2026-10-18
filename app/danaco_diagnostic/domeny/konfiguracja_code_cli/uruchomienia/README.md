# app/danaco_diagnostic/domeny/konfiguracja_code_cli/uruchomienia

## Cel
Podpakiet domeny Danaco Config (warstwa 4): wszystko, co panel wie o faktycznych uruchomieniach Claude na serwerze — niezależne wychwytywanie
każdego procesu (także kilkusekundowego), rozpoznanie binarki, wersji, flag, konta, projektu i miejsca, dziennik uruchomień prowadzony poza
rejestrem miejsc, porównanie uruchomienia z konfiguracją miejsca, okresowe przeszukiwanie kodu projektów, raport miejsc jednego serwera
(sekcja stanu i kontrole alarmów) oraz wersje Code CLI z akcjami wersji.

## Kto korzysta
`config_usluga.py` (W07: raport, przechwytywanie, dziennik uruchomień, skan kodu), `stan.py` (W02: `sekcja_stanu`), `alarmy.py` (W02) i
`odczyty_zarzadzania.py` (W04) przez `config_raport`, `akcje_zarzadzania.py` (W04: akcje wersji z `config_wersje`). Do fali 3 także przez aliasy
w korzeniu pakietu (`danaco_diagnostic/config_przechwytywanie.py`, `config_rozpoznanie.py`, `config_uruchomienia.py`, `config_zgodnosc.py`,
`config_kod.py`, `config_raport.py`, `config_wersje.py`); testy łatają moduły po dawnych ścieżkach (`mock.patch("danaco_diagnostic.config_uruchomienia…")`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | docstring podpakietu i `__all__`; kody odmów tej części domeny leżą w `konfiguracja_code_cli/serwis.py` (W07) (warstwa 4) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `przechwytywanie.py` | wychwytywanie uruchomień Claude z tabeli procesów (przodkowie, zmienne środowiska, konto), zapis do dziennika uruchomień (warstwa 4) | administrator | tak |
| `rozpoznanie.py` | rozpoznanie uruchomienia z danych procesu: binarka i jej rodzaj, wersja, flagi, konto, projekt, model, wysiłek, miejsce z rejestru (warstwa 4) | administrator | tak |
| `dziennik_uruchomien.py` | `RejestrUruchomien`: dzienne pliki `.jsonl` uruchomień i ich zakończeń, uruchomienia pomocnicze w pamięci, odczyt z limitem, sprzątanie po retencji (warstwa 4) | administrator | tak |
| `zgodnosc.py` | porównanie uruchomienia z konfiguracją miejsca: elementy profilu, binarka, wyjątki; statusy alarmowe (warstwa 4) | administrator | tak |
| `kod.py` | `SkanerKodu`: okresowe przeszukiwanie kodu projektów (wywołania Claude przez CLI, Agent SDK, API; treść zaszyta w kodzie), wynik `kod.json`, alarmy naruszeń (warstwa 4) | administrator | tak |
| `raport.py` | raport miejsc jednego serwera: rejestr, stan faktyczny z dziennika, zgodność z rozbiciem na elementy, wersje i kod; `sekcja_stanu`, kontrole alarmów, zapis statystyk (warstwa 4) | administrator | tak |
| `wersje.py` | wersje Code CLI na serwerze: dane aktualizacji ze stanu automatu, akcje „Wróć do poprzedniej” i przypięcia wersji (warstwa 4) | administrator | tak |

## Sprzątanie
Dziennik uruchomień to pliki dzienne `<data>.jsonl` w katalogu, który wskazuje usługa Danaco Config (`katalog` i `retencja_dni` z ustawień);
`RejestrUruchomien.sprzatnij()` usuwa pliki starsze niż retencja, a dzień ma limit `MAKS_ROZMIAR_DOBY_B` (256 MB). Wynik skanu kodu (`kod.json`)
i statystyki raportu są nadpisywane atomowo w katalogu danych Danaco Config. Nic innego nie przyrasta na dysku.
