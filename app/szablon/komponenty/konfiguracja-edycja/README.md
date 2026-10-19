# konfiguracja-edycja

## Cel
Edytor pliku repozytorium konfiguracji: kontrola składni i ryzyk, zapis z zatwierdzeniem w historii i usuwanie pliku przez okno skutków. Zakres: pole treści, opis zatwierdzenia (wymagany), sprawdzenie zmiany (kontrola składni, ocena ryzyka, różnice), opcjonalne testy katalogu i wdrożenie po zapisie, potwierdzenie ryzyka samym przyciskiem zapisu (lista ryzyk w oknie, bez pola do zaznaczenia i bez blokady; „Zapisz mimo błędu składni” to osobny przycisk) oraz przycisk „Usuń plik” z oknem skutków (trasa `POST /api/konfiguracja/usun`) (plik dowiązany do systemu, plik krytyczny, wzorzec sekretu, niezatwierdzone zmiany). Zapis zatwierdza tylko edytowany plik, a przy niezaliczonych testach plik wraca do poprzedniej treści.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/konfiguracja-plik`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `edytorPliku(serwer, sciezka, plik)`
<!-- koniec -->
- Dane: `POST /api/konfiguracja/sprawdz` i `zapisz` przez `wspolne/konfiguracja-dane.js`; różnice rysuje `roznice`, wyniki testów i wdrożenia — `konfiguracja-wdrozenie`.
- Punkty styku: klasy z przedrostkiem `konfiguracja-edycja-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `konfiguracja-edycja.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `konfiguracja-edycja.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
