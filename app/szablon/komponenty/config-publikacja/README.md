# config-publikacja

## Cel
Stan wysyłania zmian konfiguracji na drugi serwer w zakładce Danaco Config (łatka publikacji panelu z okna C audytu oraz decyzje Danaco Official: podział katalogu konfiguracji i wszystko ustawialne z interfejsu): czy publikacja jest włączona w ustawieniach usługi, czy skonfigurowano poświadczenia
do wysyłania, ile zatwierdzeń klon ma przed i za repozytorium zdalnym oraz czy czekają niewysłane zatwierdzenia spoza panelu. Powody blokady są zapisane zwykłym językiem, bez poleceń
do terminala. Na serwerze zapisu jest przycisk wysłania zmian (okno potwierdzenia z jednym przyciskiem, decyzja Danaco Official o braku wpisywania potwierdzeń).

## Kto korzysta
- Moduły importujące: `komponenty/config-zasoby`.
- Publiczny interfejs (eksporty): `trescPublikacji()`.
- Dane: `GET /api/danaco-config/publikacja` (stan obu serwerów), akcja `opublikuj-konfiguracje` (`kontekstPublikacji`).
- Punkty styku: klasy z przedrostkiem `config-publikacja-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-publikacja.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-publikacja.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
