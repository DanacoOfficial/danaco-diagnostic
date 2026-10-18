# config-releases

## Cel
Widok „Wydania” (`#/wydania`): wydanie programu ze strony w pięciu krokach — Kontrola, Przygotowanie, Podgląd (zatwierdzenia od produkcji, różnice, ryzyko, zrzuty ekranu i wynik staging), Wydanie (z postępem zadania) i Po wydaniu (kontrola produkcji i pamięci obu usług, powrót automatyczny). „Cofnij” przywraca poprzednią wersję jednym przyciskiem, a „Wyślij main” wysyła zatwierdzenia do GitHuba osobno i tylko po potwierdzeniu. Historia wydań ma przycisk „Cofnij tu”. Wydania działają tylko na danaco-server (projekt leży tylko tam); na nexusie widok jest informacją.

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `narzedzia` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`), poza stroną główną (budżet bajtów); `wspolne/widoki.js` i `wspolne/rysowanie-widoku.js` wołają go przez `wspolne/pakiet-na-zadanie.js`. Arkusz stylów jest w stronie głównej. Nazwy najwyższego poziomu muszą być unikalne w całej stronie i w pakiecie (stąd przyrostki „Wydan”).
- Publiczny interfejs (eksporty): `widokWydania()`, `pobierzWydania(t)`.
- Dane: `GET /api/releases/state`, `/preview?version=`, `/screenshot?version=&name=`, `/progress?id=`, `POST /api/releases/check`; akcje `release-prepare`, `release-run`, `release-rollback`, `push-main` przez okno potwierdzenia komponentu `okno-naprawy`.
- Punkty styku: klasy z przedrostkiem `config-releases-` należą wyłącznie do tego komponentu. Instalacja uruchamia usługę diagnostyki ponownie, więc widok odpytuje postęp co 2 s i znosi chwilowy brak odpowiedzi (zadanie działa poza usługą).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-releases.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-releases.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
