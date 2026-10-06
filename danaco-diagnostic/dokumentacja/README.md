# dokumentacja — raporty budowy i wdrożenia danaco-diagnostic

## Cel
Raporty z budowy, weryfikacji i wdrożenia programu (04–06.10.2026) oraz zrzuty ekranu jako dowody. Przeniesione
06.10.2026 z katalogów sesji `b938a2ed` (`robocze/diagnostyka`) i `d5969700` (`robocze/interfejs`), które znikają
po 48 h bez aktywności.

## Kto korzysta
Właściciel i kolejni agenci pracujący nad danaco-diagnostic.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `.gitignore` | wyłącza zrzuty ekranu (`dowody/`, `interfejs/zrzuty/`) z gita | admin | tak |
| `rozbudowa.md` | plan i stan rozbudowy (adres w internecie, profil, serwery, pliki, kopie); punkt wznowienia przerwanej sesji | agent sesji | tak |
| `raport-koncowy.md` | raport końcowy: wynik, weryfikacja, rejestr decyzji, bariery, zmiany po raporcie | agent sesji | tak |
| `budowa/` | raporty wykonawców czterech części programu | agenci orkiestracji | tak |
| `weryfikacja/` | raporty weryfikatorów tych części | agenci orkiestracji | tak |
| `dowody/` | zrzuty ekranu: `interfejs/` (scenariusze i weryfikacja pierwszej strony), `koncowe/` (strona po wdrożeniu); tylko na dysku | agenci, agent sesji | tak |
| `interfejs/` | nowy interfejs strony: projekt, teksty, raporty, zasoby, zrzuty (opis: `interfejs/README.md`) | agenci orkiestracji, agent sesji | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Zrzuty nie są w gicie — usunięcie katalogu z dysku usuwa je bezpowrotnie
(poza koszem).
