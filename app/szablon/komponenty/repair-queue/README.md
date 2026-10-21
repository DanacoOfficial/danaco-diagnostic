# repair-queue

## Cel
Kolejka przygotowanych napraw w obszarze serwera „Centrum napraw”. System sam wykrywa problem i przygotowuje realną naprawę (polecenie, kontrole skutku,
cofnięcie, ryzyko), ale żadnej nie wykonuje sam: właściciel zatwierdza ją przyciskiem „Zatwierdź” (okno skutków z poleceniem, kontrolami, cofnięciem i ryzykiem)
albo zbiorczo „Zatwierdź zaznaczone” (jedno okno dla wielu napraw). Po wykonaniu usługa sprawdza skutek; wynik, „Cofnij” i historia są w tym samym widoku.
Dane: sekcja `repair_queue` stanu każdego serwera (`GET /api/stan`); czynności: zwykła droga akcji (`/api/akcje/przygotuj` z polem `queue_id`, potem
`/api/akcje/wykonaj`), więc działają uprawnienia sesji, ponowna walidacja celu i dziennik akcji.

## Kto korzysta
- Moduły importujące: `centrum-napraw/centrum-napraw.js` (pakiet na żądanie `obszary`) woła `trescKolejkiNapraw(ctx)`, gdy którykolwiek serwer ma włączoną kolejkę
  (`repair_queue.enabled`); na serwerze bez kolejki zostaje dawna lista propozycji.
- Publiczny interfejs (eksport): `trescKolejkiNapraw(ctx)` → `{ statystyki, bloki }`. Model bez DOM: `repair-queue-model.js` (filtry, sortowanie, opisy, `powodBrakuCofniecia`).
- W programie głównym (`centrum-napraw/centrum-napraw-ladowanie.js`) są tylko: `sekcjaKolejki`, `kontekstPozycjiKolejki`, `liczbaDoZatwierdzenia` (Pulpit: „Do zatwierdzenia”),
  `przyciskiNaprawyKolejki` (karta alarmu: „Zatwierdź naprawę: <nazwa>” i plakietka „Naprawa w toku”) i ocena kafla; okno naprawy przyjmuje pole `kontekst.kolejka`.
- Punkty styku: klasy z przedrostkiem `repair-queue-`; kolory tylko ze zmiennych motywu; arkusz jest w pakiecie `obszary` (nie w stronie głównej).

## Widok
- „Do zatwierdzenia”: filtry (stan, serwer, ryzyko, rodzaj, szukanie), sortowanie (najnowsze, ryzyko, serwer, naprawa), zaznaczanie grupowe, „Zatwierdź”, „Odrzuć”,
  szczegóły pozycji (polecenie, warunki, kontrole skutku, cofnięcie, ryzyko, ostatni przebieg). Wysokie ryzyko zatwierdza się tylko osobno.
- „W toku i ostatnie”: naprawy zatwierdzone, zweryfikowane, nieudane, cofnięte i wycofane z kolumną „Weryfikacja” i przyciskiem „Cofnij” (gdzie jest cofnięcie).
- „Co jest przygotowywane”: przełączniki przygotowawców serwera (akcja `repair-preparer-toggle`; wyłączenie niczego nie wykonuje).
- „Wymaga decyzji” (blok w Centrum napraw, nie w tabeli do zatwierdzenia): problemy, dla których nie ma bezpiecznej naprawy, z powodem — brak uprawnień (polkit, `drop_caches`),
  brak procesu, który wolno zakończyć, ta sama przyczyna po nieudanej naprawie, wdrożenie dotyczące innego serwera albo odmowa przy zatwierdzaniu (pozycja wycofana z powodem).
  Dane: pole `decisions` sekcji `repair_queue` (`{id, name, problem, reason, area, since}`); model: `decyzjeSekcji` w `repair-queue-model.js`; bez przycisków (to nie naprawa).
  Nieudana naprawa daje też alarm krytyczny `naprawa-nieudana` (obszar alarmu `naprawa`; karta prowadzi do Centrum napraw).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `repair-queue.js` | widok kolejki, czynności zatwierdzenia, odrzucenia, cofnięcia i przełączników (pakiet `obszary`) | administrator | tak |
| `repair-queue-model.js` | czyste funkcje: spłaszczanie sekcji, filtry, sortowanie, opisy (testy w `testy/modele_js`) | administrator | tak |
| `repair-queue.css` | arkusz stylów widoku (w `index.html`, ładowany z pakietem) | administrator | tak |

## Sprzątanie
Nic nie przyrasta po stronie strony; wygasanie i retencja pozycji (24 godziny, 30 dni albo 500 pozycji) są w usłudze (`repair_queue.py`).
