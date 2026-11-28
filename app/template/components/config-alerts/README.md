<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# config-alarmy

## Cel
Zakładka „Alarmy” w Danaco Config: naruszenia zasady Code CLI (miejsce działa inaczej, wywołanie spoza rejestru, binarka spoza Code CLI, błędy wersji), wynik przeszukania kodu projektów (treść zapisana w kodzie, wywołania bez `danaco-code-cli`) i wyjątki zatwierdzone przez właściciela.

Klocki: `data-table` (treść w kodzie, wywołania, wyjątki), `section` (zwijane).

## Kto korzysta
- Moduły importujące: `components/config-tab`.
- Publiczny interfejs (eksporty): `trescAlarmow(raport)`.
- Punkty styku: klasy z przedrostkiem `config-alarmy-` należą wyłącznie do tego komponentu; karty alarmów rysuje komponent `alarm` (alarm obszaru `config` prowadzi do tej zakładki).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-alerts.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-alerts.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
