# narzedzia/interfejs

## Cel
Narzędzia deweloperskie interfejsu (nieinstalowane na serwerach): utrzymują zgodność punktu montowania `app/szablon/index.html`
z manifestem `app/szablon/manifest.json` (jedyne źródło kolejności arkuszy i modułów, składu pakietów na żądanie i grup komponentów), części zmienne README komponentów oraz zmiany nazw komponentów.

## Kto korzysta
Wykonawcy zmieniający interfejs (po każdej zmianie `manifest.json`: `python3 -m narzedzia.interfejs.generuj_index` z korzenia repozytorium),
test kontraktowy `app/testy/kontraktowe/test_index_z_manifestu.py` (wczytuje generator po ścieżce pliku i porównuje `index.html` z jego wynikiem),
lista kontrolna orkiestratora po scaleniu (`python3 -m narzedzia.interfejs.generuj_index --sprawdz`), testy `testy/jednostkowe/interfejs/test_readme_komponentow.py`
i `test_przenies_komponent.py` oraz `testy/architektura/test_importy_interfejsu.py` (graf importów z `readme_komponentow.py`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `generuj_index.py` | wpisuje między `<!-- arkusze: generowane z manifest.json -->` … `<!-- /arkusze -->` wiersze `<link rel="stylesheet">`, a między `<!-- moduly: generowane z manifest.json -->` … `<!-- /moduly -->` wiersze `<script type="module">` w kolejności z manifestu (nazwy komponentów rozwiązane przez `danaco_diagnostic.interfejs.manifest`); `--sprawdz` tylko porównuje (kod wyjścia 1 przy różnicy), `--katalog` wskazuje inny katalog szablonu | administrator | tak |
| `przenies_komponent.py` | zmiana nazwy komponentu: `git mv` katalogu i plików, zamiana nazwy i przedrostka klas CSS oraz identyfikatorów w wybranym zakresie plików (`manifest.json`, `kaskada.json`, importy, README, selektory testów), przeniesienie pliku dodatkowego (`--plik-dodatkowy`), ostrzeżenia o zapisie w nazwach funkcji i modułów, o zbiegu identyfikatorów i o plikach poza zakresem; `--sucho` pokazuje zmiany bez zapisu; jeden komponent na jedno uruchomienie i jeden commit | administrator | tak |
| `readme_komponentow.py` | części zmienne README komponentów: bloki „Moduły importujące” (kto importuje komponent, pakiet na żądanie) i „Publiczny interfejs” (eksporty z sygnaturą i pierwszym zdaniem komentarza) w README każdego komponentu z modułem JavaScript oraz wykaz po grupach w `app/szablon/komponenty/README.md`; `--sprawdz` tylko porównuje, `--bloki` i `--wykaz` ograniczają zapis, `--wprowadz` jednorazowo zamienia ręczne punkty na bloki ze znacznikami, `--importy` wypisuje zamrożone importy interfejsu (`app/testy/architektura/importy-interfejsu.json`) | administrator | tak |

## Manifest (`app/szablon/manifest.json`)
| Pole | Treść |
|---|---|
| `wersja` | `1` |
| `arkusze` | kolejność kaskady CSS: najpierw warstwy ogólne jako ścieżki (`style/motyw.css`, `style/podstawa.css`, `style/uklad.css`), potem `komponent:<nazwa>` (rozwiązywane na `komponenty/<…>/<nazwa>.css`; komponent bez arkusza jest pomijany) |
| `moduly` | kolejność wczytywania modułów ES programu głównego: `komponent:<nazwa>` (`<nazwa>.js`) albo ścieżka modułu spoza komponentów (`komponenty/odwiedziny/odwiedziny-adresy.js`, ostatni zawsze `wspolne/uruchomienie.js`) |
| `kontenery` | nazwy kontenerów `data-komponent` z treści `index.html` (bez powtórzeń, w kolejności); kontener bez katalogu komponentu tylko z listy `KONTENERY_BEZ_KOMPONENTU` |
| `pakiety_na_zadanie` | nazwa pakietu (`narzedzia`, `hooki`, `obszary`, `config`) → nazwy komponentów, których moduły strona pobiera przez `GET /api/pakiet` po wejściu na ich trasę |
| `zaleznosci_kaskady` | pary `[rozszerzający, rozszerzany]`: arkusz komponentu rozszerzającego musi stać po arkuszu rozszerzanego (pilnuje `test_kolejnosc_kaskady.py`; pełna lista zamierzonych par w `app/szablon/README.md`) |
| `grupa` | komponent → grupa (każdy komponent ma dokładnie jedną; dozwolone: `podstawa`, `szkielet`, `wlasciciel`, `serwery`, `obszary`, `pliki`, `terminal`, `asystent`, `poczta`, `strony`, `odwiedziny`, `repozytorium-konfiguracji`, `konfiguracja-code-cli`, `narzedzia` — lista `GRUPY` w `interfejs/manifest.py`); nazwa grupy to nazwa przyszłego katalogu `komponenty/<grupa>/<nazwa>/` (dziś katalogi leżą płasko, a grupy widać w manifeście i w `app/szablon/komponenty/README.md`) |

Kopia pól `arkusze` i `moduly` leży w `app/testy/kontraktowe/kontrakt/kaskada.json`: zmiana kolejności wymaga zmiany obu plików w jednym commicie.

## Sprzątanie
Nic nie przyrasta. `generuj_index.py` zapisuje wyłącznie `app/szablon/index.html` (po świadomym uruchomieniu bez `--sprawdz`), `readme_komponentow.py` — tylko bloki między znacznikami w README komponentów
i wykaz grup w `app/szablon/komponenty/README.md`, a `przenies_komponent.py` — pliki z wybranego zakresu (`--zakres`), po sprawdzeniu zakresu przed pierwszym przeniesieniem.
