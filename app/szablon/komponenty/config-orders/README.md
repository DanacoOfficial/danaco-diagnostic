# config-orders

## Cel
Widok „Centrum zleceń” (`#/zlecenia`): podgląd i sterowanie silnikiem zespołu agentów z części A. Karty: Zlecenia (zespoły z eksportu `work-orders`, a bez eksportu agenci jednej sesji; warunki stopu, role, przebieg na żywo), Agenci (wszyscy agenci w tle trzech kont, wiadomość i zatrzymanie), Decyzje (sprawy z `work-decisions` — wersja 1: tylko pokaz i „Pokaż w sesji”) i Nowe zlecenie (zapis do kolejki silnika). Przycisk „Zatrzymaj wszystko” to wyłącznik awaryjny. Widok odświeża się co 5 s, dopóki jest otwarty. Na nexusie ten sam widok czyta stan nexusa (akcje tylko tam, gdzie leży silnik agentów).

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `narzedzia` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`), poza stroną główną (budżet bajtów); `wspolne/widoki.js` i `wspolne/rysowanie-widoku.js` wołają go przez `wspolne/pakiet-na-zadanie.js`. Arkusz stylów idzie z pakietem (`arkusz` w `GET /api/pakiet`), nie ze stroną główną. Nazwy najwyższego poziomu muszą być unikalne w całej stronie i w pakiecie (stąd przyrostki „Zlec”).
- Publiczny interfejs (eksporty): `widokZlecen()`, `pobierzZlecenia(t)`.
- Dane: `GET /api/orders/list`, `/details?id=`, `/agents`, `/decisions`, `/trace?id=<konto:sesja>&nr=&since=`; akcje `run-order`, `pause-order`, `resume-order`, `stop-order`, `takeover-order`, `message-agent`, `stop-all-agents` przez okno potwierdzenia komponentu `okno-naprawy`.
- Punkty styku: klasy z przedrostkiem `config-orders-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-orders.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-orders.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
