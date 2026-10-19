# zlecenia

## Cel
Ekran „Centrum zleceń” (`#/zlecenia`): podgląd i sterowanie zespołem agentów w tle. Karty: Zlecenia (zespoły z eksportu `work-orders`, a bez eksportu agenci jednej sesji; warunki stopu, role, przebieg na żywo), Agenci (wszyscy agenci w tle trzech kont, wiadomość i zatrzymanie), Decyzje (sprawy z `work-decisions`: tylko pokaz i „Pokaż w sesji”) i Nowe zlecenie (zapis do kolejki zleceń). Przycisk „Zatrzymaj wszystko” to wyłącznik awaryjny. Widok odświeża się co 5 s, dopóki jest otwarty. Na nexusie ten sam widok czyta stan nexusa (akcje tylko tam, gdzie działa zespół agentów w tle).

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: żaden.
- Pakiet na żądanie: `narzedzia` (`GET /api/pakiet?nazwa=narzedzia`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `pobierzZlecenia(t)`
  - `widokZlecen()`
<!-- koniec -->
- Wywołanie: `wspolne/widoki.js` woła widok przez `wspolne/pakiet-na-zadanie.js` po wejściu na trasę `#/zlecenia`; arkusz stylów jest w stronie głównej. Wejście: panel nawigacji i wyszukiwarka.
- Nazwy najwyższego poziomu muszą być unikalne w całej stronie i w pakiecie (pilnuje `testy/test_pakiety_na_zadanie.py`).
- Dane: `GET /api/orders/list`, `/details?id=`, `/agents`, `/decisions`, `/trace?id=<konto:sesja>&nr=&since=`; akcje `run-order`, `pause-order`, `resume-order`, `stop-order`, `takeover-order`, `message-agent`, `stop-all-agents` przez okno potwierdzenia komponentu `okno-naprawy`.
- Punkty styku: klasy z przedrostkiem `zlecenia-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `zlecenia.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `zlecenia.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
