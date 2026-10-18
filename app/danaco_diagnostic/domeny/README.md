# `danaco_diagnostic/domeny/` — warstwa 4: domeny programu

## Cel
Logika jednej dziedziny w jednym podpakiecie: odczyty na żądanie, akcje, wątki domeny i pliki danych domeny. Podpakiet zna warstwy 0–3 i siebie;
inną domenę importuje wyłącznie przez jej `__init__.py` (publiczne API z listą `__all__` i tabelą `KODY_BLEDOW`). Plików w `data/<domena>/`
i w katalogu sekretów dotyka tylko moduł własnej domeny. Podpakiety zakładają w fali 1 właściciele wymienieni niżej (każdy opisuje swoją domenę
we własnym `README.md`).

## Kto korzysta
Akcje, HTTP, usługa i polecenia (warstwy 5–7) oraz sąsiednie domeny przez ich `__init__.py`. Granice domen i kontrakt zewnętrzny każdej z nich
opisuje projekt architektury (rozdz. B.2); nazwy ścieżek API, akcji i pól JSON zostają angielskie tam, gdzie są dziś.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | opis warstwy 4 | administrator | tak |
| `wlasciciel/` | warstwa 4: hasło, sesje strony, podpisy między serwerami, logowanie dwuetapowe, klucze dostępu, profil, powiadomienia push (pakiet W05) | administrator | tak |
| `serwery/` | warstwa 4: sąsiedzi, polecenia podpisane, SSH, dodawanie serwerów, wspólny wykonawca lokalnie i przez SSH (W04, wykonawca zdalny W17) | administrator | tak |
| `pliki/` | warstwa 4: eksplorator, kosz, kopiowanie, pakowanie, właściwości, uprawnienia, punkty kopii, historia ścieżki (W05) | administrator | tak |
| `terminal/` | warstwa 4: terminal w przeglądarce, konsole z modelu dostępów (W05) | administrator | tak |
| `zarzadzanie/` | warstwa 4: konta serwera, zapora, Fail2ban, kontenery, witryny Caddy, procesy, usługi, zadania, sesje Code CLI (W06) | administrator | tak |
| `aktualizacje/` | warstwa 4: zadanie instalacji aktualizacji i wstrzymanie pakietów (W02) | administrator | tak |
| `alarmy/` | warstwa 4: wyciszenia alarmów, powiadomienia e-mail i push (W02) | administrator | tak |
| `strony/` | warstwa 4: sprawdzanie stron i usług firmy, cele, sondy, historia dostępności (W09) | administrator | tak |
| `odwiedziny/` | warstwa 4: zbieranie z dzienników Caddy, baza SQLite, klasyfikacja ruchu, Search Console (W09) | administrator | tak |
| `poczta/` | warstwa 4: klient Stalwart, operacje na poczcie, przekazywanie Cloudflare (W10) | administrator | tak |
| `asystent/` | warstwa 4: proces asystenta na koncie Code CLI, rozmowy, załączniki, ustawienia, mowa (W10) | administrator | tak |
| `repozytorium_konfiguracji/` | warstwa 4: podgląd, historia, edycja, cofanie i wdrożenie plików `/<serwer>/danaco-config` (W10) | administrator | tak |
| `konfiguracja_code_cli/` | warstwa 4: zaplecze zakładki Danaco Config — miejsca, zasoby, uruchomienia, zgodność, hooki, synchronizacja (W07, hooki W08) | administrator | tak |
| `konta_modelu/` | warstwa 4: konta modelu Danaco Official, klucze, reguły przełączania, logowanie do subskrypcji (W08) | administrator | tak |
| `koszty/` | warstwa 4: agregacja kosztów, cennik, limity, alarmy 80 % i 100 % (W08) | administrator | tak |
| `zlecenia/` | warstwa 4: Centrum zleceń — odczyt stanu agentów, akcje, nadzór (W08) | administrator | tak |
| `wydania/` | warstwa 4: wydania ze strony — stan, kontrola, podgląd, postęp (W08) | administrator | tak |
| `dostepy/` | warstwa 4: model dostępów, klucze, skutki w danaco-config (W04) | administrator | tak |
| `danaco_too/` | warstwa 4: stan rdzenia Too, akcje, rozmowa (W08) | administrator | tak |

W chwili tworzenia tego pliku istnieją tylko te podpakiety, które pakiety prac już założyły; reszta pojawia się wraz z przeniesieniami modułów.

## Sprzątanie
Nic nie jest czyszczone automatycznie. Nowa domena to nowy podpakiet z `__init__.py` (publiczne API, `KODY_BLEDOW`, `__all__` bez importów modułów domeny),
`README.md` i wpisem w tabeli wyżej; pliki danych domeny wpisuje się do kontraktu. Wzajemne importy domen są zamrożone w
`testy/architektura/test_warstwy.py` i mają tylko znikać.
