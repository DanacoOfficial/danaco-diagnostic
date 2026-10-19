# wydania

## Cel
Ekran „Wydania” (`#/wydania`): wydanie programu ze strony w pięciu krokach, od kontroli po sprawdzenie produkcji. Zakres: wydanie programu ze strony w pięciu krokach — Kontrola, Przygotowanie, Podgląd (zatwierdzenia od produkcji, różnice, ryzyko, zrzuty ekranu i wynik staging), Wydanie (z postępem zadania) i Po wydaniu (kontrola produkcji i pamięci obu usług, powrót automatyczny). „Cofnij” przywraca poprzednią wersję jednym przyciskiem, a „Wyślij main” wysyła zatwierdzenia do GitHuba osobno i tylko po potwierdzeniu. Historia wydań ma przycisk „Cofnij tu”. Wydania działają tylko na danaco-server (projekt leży tylko tam); na nexusie widok jest informacją.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: żaden.
- Pakiet na żądanie: `narzedzia` (`GET /api/pakiet?nazwa=narzedzia`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `pobierzWydania(t)`
  - `widokWydania()`
<!-- koniec -->
- Wywołanie: `wspolne/widoki.js` woła widok przez `wspolne/pakiet-na-zadanie.js` po wejściu na trasę `#/wydania`; arkusz stylów jest w stronie głównej. Wejście: panel nawigacji (pozycja „Wydania”) i wyszukiwarka.
- Nazwy najwyższego poziomu muszą być unikalne w całej stronie i w pakiecie (pilnuje `testy/test_pakiety_na_zadanie.py`).
- Dane: `GET /api/releases/state`, `/preview?version=`, `/screenshot?version=&name=`, `/progress?id=`, `POST /api/releases/check`; akcje `release-prepare`, `release-run`, `release-rollback`, `push-main` przez okno potwierdzenia komponentu `okno-naprawy`.
- Punkty styku: klasy z przedrostkiem `wydania-` należą wyłącznie do tego komponentu. Instalacja uruchamia usługę diagnostyki ponownie, więc widok odpytuje postęp co 2 s i znosi chwilowy brak odpowiedzi (zadanie działa poza usługą).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `wydania.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `wydania.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
