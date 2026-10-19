# dostepy

## Cel
Ekran „Dostępy” (`#/dostepy`): konta i konsole terminala, dostęp asystenta oraz konta techniczne automatów między serwerami. Zakres: terminal panelu (ten serwer i pozostałe, konto terminala, konsole bash/PowerShell/node i inne z modelu, konsola domyślna), asystent panelu (konto, pełne uprawnienia bez `/haslo`, dostęp do pozostałych serwerów i do komputera właściciela) oraz konto techniczne każdego automatu (połączenia serwer↔serwer kontami z grupy `danaco-runtime`). Wszystko polami wyboru; nazwy kont, kluczy i konsol pochodzą z modelu dostępów w danaco-config (`danaco-server-config/diagnostic/dostepy.json`, moduł `domeny/dostepy/model.py`), a bez modelu z wartości startowych programu (`diagnostic-config/dostepy.json`). Podgląd (rodzaj `dostepy` w `podglad-zasobu`) liczy się sam chwilę po każdej zmianie pola i pokazuje skutki w plikach konfiguracji w pasku zmian przypiętym na dole (plakietka „Ryzyko: niskie/średnie/wysokie” z `ETYKIETY_RYZYKA` modułu `wspolne/dla-obszarow.js`). Teksty bez żargonu: „sieć prywatna (vRack)”, „uprawnienia pliku klucza” zamiast ACL, „numer konta” zamiast UID, „polecenie wymuszone przy logowaniu” zamiast ForceCommand, „uprawnienia sudo konta” zamiast sudoers, „plik kluczy administratorów Windows” przy nazwie pliku. Jeden przycisk „Zastosuj…” (akcja `zastosuj-dostepy`, jedno hasło Danaco Official) zapisuje zmianę i wdraża ją po kolei na serwerach; postęp (etapy i kroki) ekran pokazuje na żywo, odpytując odczyt, i sam wraca do nowego stanu po zakończeniu. Rozwinięte sekcje zostają rozwinięte po przerysowaniu.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: żaden.
- Pakiet na żądanie: `narzedzia` (`GET /api/pakiet?nazwa=narzedzia`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `pobierzDostepy(t)`
  - `widokDostepow()`
<!-- koniec -->
- Wywołanie: `wspolne/widoki.js` woła widok przez `wspolne/pakiet-na-zadanie.js` po wejściu na trasę `#/dostepy`; arkusz stylów jest w stronie głównej. Wejście: panel nawigacji (pozycja „Dostępy”) i wyszukiwarka.
- Dane: `GET /api/dostepy` (bez kluczy prywatnych; polecenia kont technicznych, stan pc-access.tsv, wiersze do dopisania na komputerze), `POST /api/danaco-config/podglad-zasobu` (rodzaj `dostepy`, pola `zmiany` i `polecenia`), akcja `zastosuj-dostepy` (pole `zadanie` odczytu to jej postęp).
- Punkty styku: klasy z przedrostkiem `dostepy-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `dostepy.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `dostepy.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Propozycja zmiany (podgląd) wygasa po 30 minutach w katalogu danych Danaco Config usługi.
