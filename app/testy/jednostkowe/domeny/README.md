# `testy/jednostkowe/domeny/` — testy warstwy 4, `danaco_diagnostic/domeny/`

## Cel
Miejsce na testy domen (`danaco_diagnostic/domeny/<domena>/`): jeden podkatalog na domenę z własnym `__init__.py` i `README.md`. Podkatalogi założyły pakiety prac fali 1 i 2; do relokacji w fali 3 testy domen leżą w płaskich plikach `testy/test_*.py`, a README podkatalogu mówi, które z nich tam trafią.

## Kto korzysta
Pełny zestaw testów (`testy/rownolegle.py` odkrywa podkatalogi samodzielnie) oraz wykonawcy zmieniający moduły tej warstwy.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | oznacza katalog jako pakiet testów | administrator | tak |
| `aktualizacje/` | testy domeny: zadanie instalacji uruchamiane poza usługą i wstrzymywanie pakietów (opis w `aktualizacje/README.md`) | administrator | tak |
| `alarmy/` | testy domeny: akcje wyciszania alarmów i powiadomienia o alarmach (opis w `alarmy/README.md`) | administrator | tak |
| `asystent/` | testy domeny: usługa asystenta, miejsce Code CLI, rozmowy, załączniki, ustawienia, klasyfikacja poleceń, proces na koncie miejsca i mowa (opis w `asystent/README.md`) | administrator | tak |
| `danaco_too/` | testy domeny: klient rdzenia Danaco Too, odczyty, akcje i trasy (opis w `danaco_too/README.md`) | administrator | tak |
| `dostepy/` | testy domeny: model dostępów kont i kluczy, akcje i skutki w danaco-config (opis w `dostepy/README.md`) | administrator | tak |
| `konfiguracja_code_cli/` | testy domeny: Danaco Config: miejsca Code CLI, zasoby, uruchomienia, hooki; wykaz testów do przeniesienia (opis w `konfiguracja_code_cli/README.md`) | administrator | tak |
| `konta_modelu/` | testy domeny: konta modelu, akcje, logowanie OAuth i interfejs (opis w `konta_modelu/README.md`) | administrator | tak |
| `koszty/` | testy domeny: cennik, agregacja kosztów, limity, alarmy i edytor limitów (opis w `koszty/README.md`) | administrator | tak |
| `odwiedziny/` | testy domeny: statystyki odwiedzin witryn: zbieranie, klasyfikacja ruchu, baza i zapytania (opis w `odwiedziny/README.md`) | administrator | tak |
| `pliki/` | testy domeny: eksplorator, kosz, kopiowanie, pakowanie, właściwości, uprawnienia, punkty kopii, katalog terminala i historia ścieżki (opis w `pliki/README.md`) | administrator | tak |
| `poczta/` | testy domeny: klient Stalwart, operacje zarządzania pocztą i przekazywanie w Cloudflare (opis w `poczta/README.md`) | administrator | tak |
| `repozytorium_konfiguracji/` | testy domeny: operacje `konfig-*` na repozytorium konfiguracji serwera, wdrożenie i testy katalogów (opis w `repozytorium_konfiguracji/README.md`) | administrator | tak |
| `serwery/` | testy domeny: sąsiedzi, wykonawca zdalny, dodawanie serwerów, test i naprawa połączeń, tunel WireGuard (opis w `serwery/README.md`) | administrator | tak |
| `strony/` | testy domeny: monitor stron i usług firmy, cele, historia dostępności, sondy (opis w `strony/README.md`) | administrator | tak |
| `terminal/` | testy domeny: terminal w przeglądarce: PTY, konsole z modelu dostępów, wznawianie (opis w `terminal/README.md`) | administrator | tak |
| `wlasciciel/` | testy domeny: hasło, sesje, klucze dostępu, logowanie dwuetapowe, profil, powiadomienia push i adresy logowań (opis w `wlasciciel/README.md`) | administrator | tak |
| `wydania/` | testy domeny: stan wydań, kontrola, zadania, akcje i narzędzie wydań (opis w `wydania/README.md`) | administrator | tak |
| `zarzadzanie/` | testy domeny: zarządzanie serwerem: konta, zapora, kontenery, witryny Caddy, dyski, procesy, usługi, zadania, dostęp; wykaz testów do przeniesienia (opis w `zarzadzanie/README.md`) | administrator | tak |
| `zlecenia/` | testy domeny: Centrum zleceń: odczyty, akcje i nadzór (opis w `zlecenia/README.md`) | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Nowy plik testów dopisz do tabeli wyżej razem z jednozdaniowym opisem tego, co sprawdza.
