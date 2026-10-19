# sesje-claude

## Cel
Sesje Claude: procesy ze stanu, sesje zapisane na dysku, opis i przebieg rozmowy oraz przejęcie.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rejestr-obszarow.js`, `wspolne/rysowanie-widoku.js`, `komponenty/dyski`, `komponenty/okno-naprawy`,
  `komponenty/szczegoly`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `AKCJA_ZAKONCZ_SESJE`
  - `RODZAJE_SESJI_CLAUDE`
  - `sesjeClaude(st)`
  - `nazwaSesji(x)`
  - `procesSesji(x)`
  - `adresSesjiZapisanej(n, klucz)`
  - `pobierzSesjeClaude(t)` — Lista sesji zapisanych jest pobierana na żądanie z każdego serwera (obszar Sesje Claude) albo z jednego (szczegóły sesji).
  - `tekstSesjiClaude(x)` — Znaczniki i podpowiedzi szablonu README („<!-- … -->”, „(cel sesji - uzupełnia agent)”) nigdy nie trafiają na stronę.
  - `wierszSesjiClaude(serwer, zapis, proces)`
  - `tekstRodzajuSesji(r)`
  - `sciezkaRodzica(sciezka)`
  - `przyciskiSesjiClaude(r, opcje)`
  - `ocenaObszaruSesje(ctx)`
  - `trescSesje(ctx)`
  - `widokSesjiZapisanej(t, ctx)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `sesje-claude-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `sesje-claude.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `sesje-claude.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
