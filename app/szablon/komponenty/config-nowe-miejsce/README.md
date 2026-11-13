# config-nowe-miejsce

## Cel
Okno „Nowe miejsce” w zakładce Danaco Config: założenie miejsca Code CLI z szablonu z katalogu `danaco-code-cli-config/szablony` (decyzje Danaco Official: instrukcje zakładane z panelu oraz osobny katalog konfiguracji dla każdego miejsca). Właściciel wybiera szablon, podaje projekt,
nazwę miejsca, konto, serwery, sposób uruchomienia, wersję, terytorium i pamięć; usługa buduje osiem plików miejsca (plus politykę i agentów szablonu), własny plik podstawy instrukcji
oraz README katalogów, składa kandydata na próbę i zapisuje całość jednym zatwierdzeniem. Cofania ani usuwania założonego miejsca okno nie oferuje (decyzje Danaco Official: nieprzywracanie usuniętych plików oraz usunięcie Claude Code dopiero po zgodzie na dokładną listę).

## Kto korzysta
- Moduły importujące: `komponenty/config-zasoby`.
- Publiczny interfejs (eksporty): `trescNowegoMiejsca(raport)`.
- Dane: `GET /api/danaco-config/szablony`, `POST /api/danaco-config/podglad-zasobu` (rodzaj `nowe-miejsce`), akcja `zapisz-zasob-konfiguracji`.
- Punkty styku: klasy z przedrostkiem `config-nowe-miejsce-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-nowe-miejsce.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-nowe-miejsce.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
