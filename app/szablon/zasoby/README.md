# app/szablon/zasoby

## Cel
Kroje pisma i obrazy strony `index.html` jako osobne pliki. Generator (`danaco_diagnostic/strona.py`) zamienia
w szablonie każde odwołanie `zasob:<plik>` na adres `data:` z treścią pliku, więc gotowa strona nadal jest jednym
plikiem bez zasobów zewnętrznych. Wygląd i kroje pochodzą ze strony firmowej danaco-group.pl.

## Kto korzysta
`danaco_diagnostic/strona.py` przy każdym zapisie strony i przy `GET /`; testy strony.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `plus-jakarta-sans-variable-latin.woff2`, `plus-jakarta-sans-variable-latin-ext.woff2` | krój Plus Jakarta Sans (nagłówki, duże liczby), podzbiory łaciński i łaciński rozszerzony (polskie znaki) | danaco-official (kopia z witryny danaco-group.pl) | tak |
| `manrope-variable-latin.woff2`, `manrope-variable-latin-ext.woff2` | krój Manrope (treść, tabele, przyciski, liczby) | danaco-official (kopia z witryny) | tak |
| `dm-sans-variable-latin.woff2`, `dm-sans-variable-latin-ext.woff2` | krój DM Sans (etykiety wersalikami, nawigacja) | danaco-official (kopia z witryny) | tak |
| `licencja-plus-jakarta-sans.txt`, `licencja-manrope.txt`, `licencja-dm-sans.txt` | licencje SIL Open Font License 1.1 krojów (wymagane przy redystrybucji) | danaco-official | tak |
| `logo-jasny-motyw.png`, `logo-ciemny-motyw.png` | logo Danaco Group w nagłówku i stopce (480 × 80), wersja na jasne i na ciemne tło | danaco-official (zmniejszone z logo witryny) | tak |
| `znak-64.png` | znak Danaco Group jako ikona karty przeglądarki | danaco-official | tak |
| `motyw-szewron.png` | szewron z witryny, znak wodny w paśmie nagłówka pulpitu | danaco-official (kopia `assets/img/motif/deco.png`) | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Plik, do którego szablon przestał się odwoływać, usuwa się przez `rm` (kosz).
