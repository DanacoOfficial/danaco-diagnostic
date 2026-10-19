# pamiec

## Cel
Obszar „Pamięć”: wykorzystanie pamięci i wymiany, procesy zajmujące pamięć.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rejestr-obszarow.js`, `komponenty/pulpit`, `komponenty/strona-obszaru`, `komponenty/strona-serwera`,
  `komponenty/szczegoly`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `ocenaPamieci(m)`
  - `ruchWymiany(m)` — Ruch wymiany to suma stron wczytywanych i zapisywanych na sekundę — tak samo liczy ją alarm „wymiana” w zapleczu (`alarmy.py`), więc ocena kafelka, zdanie o pamięci zapasowej i statystyka mówią to samo (A08-04).
  - `ocenaSwapu(st)`
  - `grupyPamieci(st)`
  - `ocenaObszaruPamiec(ctx)`
  - `doOdzyskania(m)` — Trzy odcinki paska sumują się do całej pamięci: zajęta przez programy (`uzyte_b` = razem − dostępna), do odzyskania (dostępna − wolna, czyli pamięć podręczna, którą system odda programom) i wolna.
  - `PODWIDOKI_PAMIECI_NAZWY`
  - `trescPamiec(ctx, podwidok)`
<!-- koniec -->
- Definicje: `ruchWymiany` to suma stron przeniesionych do pamięci zapasowej (swap) i z niej na sekundę (ta sama definicja co alarm „wymiana” w zapleczu); `doOdzyskania` to pamięć, którą system odda programom: razem − zajęta − wolna.
- Punkty styku: klasy z przedrostkiem `pamiec-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `pamiec.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `pamiec.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
