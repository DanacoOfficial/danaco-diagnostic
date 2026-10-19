# procesy

## Cel
Obszar „Procesy”: procesy wymagające uwagi, porządek procesów i sesji, pełna lista na żądanie.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rejestr-obszarow.js`, `wspolne/rysowanie-widoku.js`, `komponenty/alarm`, `komponenty/asystent`,
  `komponenty/centrum-napraw`, `komponenty/okno-naprawy`, `komponenty/pamiec`, `komponenty/procesor`, `komponenty/sesje-claude`,
  `komponenty/szczegoly`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `ryzykoProcesu(p)`
  - `mozeZakonczyc(p)`
  - `przyciskProcesu(p, ctx, nadrzedny, klucz, opcje)`
  - `wierszProcesu(p, ctx, prefiks, opcje)`
  - `wszystkieProcesy(st)` — Wszystkie procesy znane ze stanu serwera, scalone po kluczu pid-start (strona szczegółów procesu).
  - `znajdzProcesPoPid(st, pid)`
  - `ocenaObszaruProcesy(ctx)`
  - `STANY_GRUP`
  - `podsumowaniePorzadku(st)`
  - `odswiezZywotnoscProcesow(t, wymus)`
  - `pobierzPorzadekGdyPotrzebny(t)`
  - `trescProcesy(ctx)`
  - `procesZListy(serwer, idProcesu)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `procesy-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `procesy.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `procesy.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
