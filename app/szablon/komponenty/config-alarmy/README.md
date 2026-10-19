# config-alarmy

## Cel
Karta „Alarmy” na ekranie Danaco Config: naruszenia zasady Code CLI, wynik przeszukania kodu projektów i wyjątki zatwierdzone przez właściciela. Zakres: naruszenia zasady Code CLI (miejsce działa inaczej, wywołanie spoza rejestru, program spoza Code CLI, błędy wersji), wynik przeszukania kodu projektów (treść zapisana w kodzie, wywołania bez `danaco-code-cli`) i wyjątki zatwierdzone przez właściciela.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/zakladka-config`.
- Pakiet na żądanie: `config` (`GET /api/pakiet?nazwa=config`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `trescAlarmow(raport)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `config-alarmy-` należą wyłącznie do tego komponentu; karty alarmów rysuje komponent `alarm` (alarm obszaru `config` prowadzi do tej zakładki).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-alarmy.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-alarmy.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
