# polaczenia

## Cel
Obszar serwera „Połączenia”: test na żywo połączeń serwera (SSH, sieć prywatna, tunel, usługi sieciowe, Danaco Too) i naprawa jednym kliknięciem. Zakres: test na żywo wszystkich połączeń serwera (SSH i sieć prywatna do pozostałych serwerów, tunel WireGuard, komputer właściciela, serwer SSH, DNS, GitHub, Caddy, Danaco Too: API, WebSocket lokalny i publiczny) z wynikiem i czasem, „Napraw wszystkie” jednym kliknięciem i naprawa pojedyncza. Naprawa idzie akcją `napraw-polaczenia` (przygotuj → okno skutków → wykonaj): usługa testuje, naprawia z zamkniętej listy (`danaco_diagnostic/polaczenia.py`, `NAPRAWY`), testuje ponownie i oddaje dziennik kroków, który widok pokazuje w bloku „Ostatnia naprawa”.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rejestr-obszarow.js`, `komponenty/szukaj`.
- Pakiet na żądanie: `obszary` (`GET /api/pakiet?nazwa=obszary`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `polaczenia-ladowanie.js`:
    - `wynikTestuPolaczen(serwer)`
    - `async testujPolaczenia(serwer, wymus)`
    - `ocenaObszaruPolaczenia(ctx)`
    - `trescPolaczeniaLadowanie(ctx)`
  - `polaczenia.js`:
    - `trescPolaczenia(ctx)`
<!-- koniec -->
- Punkty styku: `POST /api/polaczenia/testuj` (`{serwer}`), akcja `napraw-polaczenia` (`cel` `{}` albo `{polaczenie}`); klasy z przedrostkiem `polaczenia-`; kolory tylko ze zmiennych motywu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `polaczenia-ladowanie.js` | wynik testu w pamięci strony, ocena kafla, ładowanie widoku z pakietu `obszary` (program główny) | administrator | tak |
| `polaczenia.js` | widok obszaru (pakiet `obszary`) | administrator | tak |
| `polaczenia.css` | arkusz stylów obszaru (w `index.html`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta; wynik testu i dziennik ostatniej naprawy żyją tylko w pamięci otwartej strony.
