# config-dostepy

## Cel
Strona „Dostępy” (`#/dostepy`): terminal panelu (ten serwer i pozostałe, konto terminala, konsole bash/PowerShell/node i inne z modelu, konsola domyślna),
asystent panelu (konto, pełne uprawnienia bez `/haslo`, dostęp do pozostałych serwerów i do komputera właściciela) oraz konto techniczne każdego automatu
(połączenia serwer↔serwer kontami z grupy `danaco-runtime`). Wszystko polami wyboru; nazwy kont, kluczy i konsol pochodzą z modelu dostępów w danaco-config
(`danaco-server-config/diagnostic/dostepy.json`, moduł `domeny/dostepy/model.py`), a bez modelu z wartości startowych programu (`diagnostic-config/dostepy.json`).
Podgląd (rodzaj `dostepy` w `podglad-zasobu`) liczy się sam chwilę po każdej zmianie pola i pokazuje skutki w plikach konfiguracji w pasku zmian
przypiętym na dole (plakietka „Ryzyko: niskie/średnie/wysokie” z `ETYKIETY_RYZYKA` modułu `wspolne/dla-obszarow.js`). Teksty bez żargonu: „sieć prywatna
(vRack)”, „uprawnienia pliku klucza” zamiast ACL, „numer konta” zamiast UID, „polecenie wymuszone przy logowaniu” zamiast ForceCommand, „uprawnienia sudo
konta” zamiast sudoers, „plik kluczy administratorów Windows” przy nazwie pliku. Jeden przycisk „Zastosuj…” (akcja `zastosuj-dostepy`, jedno hasło Danaco Official) zapisuje zmianę i wdraża ją po kolei na serwerach;
postęp (etapy i kroki) ekran pokazuje na żywo, odpytując odczyt, i sam wraca do nowego stanu po zakończeniu. Rozwinięte sekcje zostają rozwinięte po przerysowaniu.

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `narzedzia` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`); `wspolne/widoki.js` i `wspolne/pakiet-na-zadanie.js`
  wołają go po wejściu na trasę. Arkusz stylów jest w stronie głównej. Wejście: menu Narzędzia („Dostępy”) i wyszukiwarka.
- Publiczny interfejs (eksporty): `widokDostepow(t)`, `pobierzDostepy(t)`.
- Dane: `GET /api/dostepy` (bez kluczy prywatnych; polecenia kont technicznych, stan pc-access.tsv, wiersze do dopisania na komputerze), `POST /api/danaco-config/podglad-zasobu` (rodzaj `dostepy`, pola `zmiany` i `polecenia`), akcja `zastosuj-dostepy` (pole `zadanie` odczytu to jej postęp).
- Punkty styku: klasy z przedrostkiem `config-dostepy-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-dostepy.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-dostepy.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Propozycja zmiany (podgląd) wygasa po 30 minutach w katalogu danych Danaco Config usługi.
