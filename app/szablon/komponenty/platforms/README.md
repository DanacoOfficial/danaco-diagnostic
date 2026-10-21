# platformy

## Cel
Widoki „Platformy” (`#/platformy`, `#/platformy/:id`) i „Usługi firmy” (`#/uslugi-firmy`): platformy firmy jako całość. Lista platform z oceną stanu (najgorszy stan składników), filtrami (stan, serwer, szukanie) i sortowaniem w adresie (`?stan=`, `?serwer=`, `?sortuj=`, `?q=`); widok platformy z kartami `?karta=` (przegląd, dostępność i certyfikaty, usługi i kontenery, bazy danych, wydania, alarmy) i odnośnikami do projektu, przeglądarki i odwiedzin; usługi publiczne firmy (MCP, API, poczta, worker Cloudflare) z dostępnością i certyfikatem. Wyłącznie odczyt: dane liczy zaplecze (`/api/platforms/list`, `/api/platforms/detail`, `/api/platforms/services`).

## Kto korzysta
- Rejestr tras (`wspolne/route-registry.js`: trasy `platforms`, `platform`, `company-services`) i router widoków (`wspolne/widoki.js`) ładują pakiet na żądanie `platformy` (`danaco_diagnostic/skladanie_interfejsu.py`); wejściem są funkcje `platformsView`, `platformView` i `companyServicesView` z `platformy.js`.
- Punkty styku: klasy z przedrostkiem `platformy-` należą do tego komponentu; tabele, bloki, plakietki, szkielet strony i okno błędu bierze z istniejących komponentów.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-agent | tak |
| `platformy.js` | widoki listy platform i usług firmy (wejście pakietu), filtry w adresie, opisy kolumn | danaco-agent | tak |
| `platforms-details.js` | widok jednej platformy: karty, tabele składników, bazy, wydania, alarmy | danaco-agent | tak |
| `platforms-model.js` | czysta logika bez DOM: stany, filtry, sortowanie, adresy powiązanych widoków, ocena składników (testy w node) | danaco-agent | tak |
| `platforms-data.js` | pobieranie danych z API (wpisy z czasem pobrania, odświeżanie co 30 s, błędy) | danaco-agent | tak |
| `platforms-elements.js` | drobne elementy wspólne: certyfikat, plakietka oceny, lista faktów | danaco-agent | tak |
| `platformy.css` | arkusz stylów komponentu | danaco-agent | tak |

## Sprzątanie
Nic nie przyrasta; pamięć widoku to kilka wpisów odpowiedzi API na czas sesji strony.
