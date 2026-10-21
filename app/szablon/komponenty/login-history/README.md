# login-history

## Cel
Obszar serwera „Historia logowań” (`#/serwer/<serwer>/logowania`, temat Serwery, grupa Bezpieczeństwo): kto i skąd łączył się z serwerem. Podsumowanie (udane i nieudane logowania w 24 godziny i 7 dni, nowe adresy), tabela usług, najczęstsze źródła nieudanych prób, nowe adresy i lista zdarzeń z filtrami (usługa, wynik, okres, konto, adres), sortowaniem po kolumnach, stronicowaniem i panelem szczegółów. Źródła: SSH, konsola (dziennik i pliki `wtmp`/`btmp`), sudo, su i zdarzenia logowania oraz profilu w dzienniku Diagnostic. Strona działa dla każdego serwera z listy (odczyt idzie przez SSH na drugi serwer).

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `login-history` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`), poza stroną główną; `wspolne/widoki.js` woła `loginHistoryView(t)` przez `wspolne/pakiet-na-zadanie.js` na podstawie wpisu trasy `login-history` w `wspolne/route-registry.js`. Arkusz stylów idzie z pakietem (`arkusz` w `GET /api/pakiet`), nie ze stroną główną.
- Publiczny interfejs (eksporty): `loginHistoryView(t)`.
- Dane: `POST /api/zarzadzanie/odczyt` z odczytem `logowania` (`danaco_diagnostic/login_history.py`, parametry: `okres`, `usluga`, `wynik`, `konto`, `adres`, `sortuj`, `kierunek`, `strona`, `na_stronie`). Odczyt niczego nie zmienia; polecenia sudo trafiają do odpowiedzi tylko jako nazwa programu.
- Stan w adresie po „?”: `usluga`, `wynik`, `okres`, `konto`, `adres`, `sort`, `strona`, `panel` (nazwy są na liście `PARAMETRY_ADRESU` w `wspolne/trasy.js`).
- Jedyna czynność: „Zablokuj adres”. Otwiera okno potwierdzenia istniejącej akcji zapory `zablokuj-adres-w-zaporze` (z ostrzeżeniami o adresie własnym, serwerach Danaco i sieci prywatnej); zbiorczo przez zaznaczanie w tabeli źródeł nieudanych prób. Adresy własne (ustawienie `odwiedziny.adresy_wewnetrzne`, sieci niepubliczne, adresy logowania właściciela) nie mają przycisku.
- Punkty styku: klasy z przedrostkiem `login-history-` należą wyłącznie do tego komponentu; z innych komponentów używa `blok`, `tabela`, `plakietka`, `komunikat`, `przyciskAkcji`, `otworzOknoAkcji` i klas filtrów listy (`filtry-*`). Lokalizacja adresów pochodzi z baz DB-IP Lite Odwiedzin (podpis „IP geolocation by DB-IP” pod listą).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `login-history.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `login-history.js` | moduł ES komponentu: pobranie odczytu, bloki, filtry, lista, panel szczegółów, przycisk blokady | administrator | tak |
| `login-history-model.js` | dane widoku bez DOM: filtry z adresu, parametry odczytu, etykiety, kafelki, powody blokady (testy w `testy/modele_js/login-history-model.test.mjs`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Odczyty są w pamięci karty przeglądarki (najwyżej 12 zestawów filtrów); na serwerze odczyt trzyma 45 sekund zdarzeń w pamięci procesu.
