import { h } from "../../wspolne/drzewo-dom.js";
import { ilosc, liczba, tablica } from "../../wspolne/formatowanie.js";
import { serweryRaportu, poziomOcenyWersji, wynikTestuStaging } from "../../wspolne/config-model.js";
import { uniewaznijDaneConfig } from "../../wspolne/config-dane.js";
import { czasZWiekiem } from "../../wspolne/elementy-config.js";
import { blok } from "../blok/blok.js";
import { komunikat } from "../komunikat/komunikat.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { faktySzczegolow } from "../szczegoly/szczegoly.js";

function wersjaZCzasem(wpis) {
  if (!wpis || !wpis.wersja) return null;
  return wpis.wersja + (wpis.od || wpis.sprawdzono ? " · " + czasZWiekiem(wpis.od || wpis.sprawdzono) : "");
}

function kontekstCofnieciaWersji(serwer, w) {
  const poprzednia = w.akcje.wroc.wersja;
  const obecna = (w.produkcja || {}).wersja;
  return {
    serwer, akcja: "wroc-wersje-code-cli", tytulSukcesu: "Wersja przywrócona", tytulBledu: "Nie zmieniono wersji", cel: {}, kicker: "Wersje Code CLI", tytul: "Wrócić do poprzedniej wersji?", przycisk: "Wróć do poprzedniej",
    fakty: [["Serwer", serwer], ["Obecna produkcja", obecna], ["Poprzednia wersja", poprzednia]],
    coSieStanie: ["Produkcja wróci do wersji " + poprzednia + ", a wersja " + obecna + " zostanie oznaczona jako wycofana."],
    ryzyko: { poziom: "srednie", powod: "Cofnięcie pomija wymóg testu staging." }, cofniecie: "Wersję można przypiąć ponownie po zaliczonym teście staging.", ostrzezenia: [],
    poSukcesie: uniewaznijDaneConfig,
  };
}

function kontekstPrzypiecia(serwer, w) {
  const wersja = w.akcje.przypnij.wersja;
  const dodatkowe = w.aktualizacja.wycofana_wczesniej
    ? ["Ta wersja była już wycofana awaryjnie (" + czasZWiekiem(w.aktualizacja.wycofana_wczesniej) + "). Przypnij ją tylko, jeśli przyczyna cofnięcia została usunięta."] : [];
  return {
    serwer, akcja: "przypnij-wersje-code-cli", tytulSukcesu: "Wersja przypięta", tytulBledu: "Nie zmieniono wersji", cel: { wersja }, kicker: "Wersje Code CLI", tytul: "Przypiąć wersję do produkcji?", przycisk: "Przypnij wersję",
    fakty: [["Serwer", serwer], ["Obecna produkcja", (w.produkcja || {}).wersja], ["Przypinana wersja", wersja]],
    coSieStanie: ["Produkcja przejdzie na wersję " + wersja + ", przetestowaną w staging."],
    ryzyko: { poziom: "niskie", powod: "Wersja przeszła test staging, a poprzednia zostaje do cofnięcia." }, cofniecie: "Przycisk „Wróć do poprzedniej” przywraca poprzednią wersję.", ostrzezenia: [], dodatkowe,
    poSukcesie: uniewaznijDaneConfig,
  };
}

function przyciskiWersji(serwer, w) {
  const wroc = w.akcje.wroc;
  const przypnij = w.akcje.przypnij;
  return h("div", { klasa: "config-wersje-przyciski", klucz: "config-wersje|przyciski|" + serwer },
    przypnij.dostepna ? przyciskAkcji({
      klucz: "config-wersje|przypnij|" + serwer, tekst: "Przypnij " + przypnij.wersja, dostepna: true, maly: true, wariant: "przycisk",
      opis: "Ręcznie przypina do produkcji wersję przetestowaną w staging, gdy automat tego nie zrobił. Wymaga potwierdzenia w oknie.", dziala: () => otworzOknoAkcji(kontekstPrzypiecia(serwer, w)),
    }) : null,
    przyciskAkcji({
      klucz: "config-wersje|wroc|" + serwer, tekst: wroc.dostepna ? "Wróć do " + wroc.wersja : "Wróć do poprzedniej", dostepna: wroc.dostepna, maly: true, powodBlokady: wroc.powod,
      opis: "Przywraca poprzednią wersję produkcji. Wymaga potwierdzenia w oknie.", dziala: () => otworzOknoAkcji(kontekstCofnieciaWersji(serwer, w)),
    }),
    przypnij.dostepna ? null : h("p", { klasa: "k-maly" }, "Nie ma wersji do ręcznego przypięcia: automat przypina przetestowane wersje sam, więc przycisku „Zainstaluj” nie ma."));
}

function testStaging(w) {
  const t = w.test_staging;
  if (!t) return h("p", { klasa: "przyciszone" }, "Automat nie zapisał jeszcze wyniku testu staging.");
  const wynik = wynikTestuStaging(t);
  const uwagi = tablica(t.pozycje_do_uwagi);
  return [
    faktySzczegolow([
      ["Wynik", plakietka(wynik.poziom, wynik.tekst, null), null],
      ["Wersja", t.wersja], ["Czas testu", czasZWiekiem(t.czas)], ["Czas trwania", Number.isFinite(t.czas_trwania_s) ? liczba(t.czas_trwania_s, 1) + " s" : null],
      ["Sprawdzone pozycje", Number.isFinite(t.liczba_pozycji) ? String(t.liczba_pozycji) : null], ["Przyczyny", tablica(t.przyczyny).join("; ") || null],
    ]),
    uwagi.length ? h("ul", { klasa: "config-wersje-uwagi", "aria-label": "Pozycje testu do uwagi" }, uwagi.map((p, i) => h("li", { klucz: "uwaga|" + i },
      plakietka(p.wynik === "blad" ? "krytyczne" : "uwaga", p.wynik === "blad" ? "Błąd" : "Uwaga", null), " ", h("strong", null, p.nazwa), p.opis ? " — " + p.opis : ""))) : null,
  ];
}

function blokSerwera(serwer, raport) {
  const w = (raport.wersje || {})[serwer];
  const klucz = "config-wersje-" + serwer;
  if (!w) return blok({ klucz, tytul: serwer, klasaTytulu: "k-tytul-karty" }, komunikat("uwaga", "Serwer nie przekazał raportu, więc nie znamy jego wersji Code CLI.", null));
  if (w.dostepne === false) return blok({ klucz, tytul: serwer, klasaTytulu: "k-tytul-karty" }, komunikat("info", w.powod || "Automat wersji nie zapisał jeszcze stanu.", null));
  const a = w.aktualizacja || {};
  const poziom = poziomOcenyWersji(a);
  const automat = w.automat || {};
  return blok({ klucz, tytul: serwer, klasaTytulu: "k-tytul-karty", podtytul: a.tekst || null },
    w.nieswiezy ? komunikat("uwaga", "Automat nie zapisał stanu od ponad dwóch dób, więc nowe wersje nie są pobierane ani testowane.", null) : null,
    w.wymagana_kontrola_produkcji ? komunikat("uwaga", "Po awaryjnym cofnięciu produkcja czeka na kontrolę: " + (w.wymagana_kontrola_produkcji.powod || "brak opisu") + ".", null) : null,
    a.wycofana_wczesniej ? komunikat("uwaga", "Dostępna wersja " + a.wersja + " była już wycofana awaryjnie (" + czasZWiekiem(a.wycofana_wczesniej) + "). Po poprawce wymaga nowego testu w staging.", null) : null,
    faktySzczegolow([
      ["Produkcja", wersjaZCzasem(w.produkcja)], ["Staging", wersjaZCzasem(w.staging)], ["Dostępna u producenta", wersjaZCzasem(w.dostepna)], ["Poprzednia produkcja", wersjaZCzasem(w.poprzednia_produkcja)],
      ["Ocena aktualizacji", plakietka(poziom, a.przetestowana ? "Przetestowana, można wdrożyć" : (a.tekst || "Brak oceny"), null), null],
      ["Wersja do oceny", a.wersja], ["Przetestowana od", a.przetestowana_od ? czasZWiekiem(a.przetestowana_od) : null],
      ["Ostatni przebieg automatu", automat.czas ? czasZWiekiem(automat.czas) + (automat.wynik ? " · " + automat.wynik : "") : null], ["Przyczyny", tablica(automat.przyczyny).join("; ") || null],
      ["Wersje wycofane", Object.keys(w.wycofane || {}).length ? ilosc(Object.keys(w.wycofane).length, "wersja", "wersje", "wersji") + ": " + Object.keys(w.wycofane).join(", ") : null],
    ]),
    h("h3", { klasa: "k-etykieta" }, "Test w staging"), testStaging(w),
    przyciskiWersji(serwer, w));
}

function kontekstBramyApi(serwer, wlacz) {
  return {
    serwer, akcja: wlacz ? "api-direct-on" : "api-direct-off", tytulSukcesu: wlacz ? "Połączenie bezpośrednie włączone" : "Połączenie bezpośrednie wyłączone",
    tytulBledu: "Nie zmieniono przełącznika", cel: {}, kicker: "Brama API", tytul: wlacz ? "Włączyć połączenie bezpośrednie z silnikiem?" : "Wyłączyć połączenie bezpośrednie?",
    przycisk: wlacz ? "Włącz połączenie bezpośrednie" : "Wyłącz połączenie bezpośrednie", fakty: [["Serwer", serwer]],
    coSieStanie: wlacz ? ["Zapora przestanie odrzucać połączenia z API dostawcy, a nowe sesje przestaną być kierowane przez bramę API."]
      : ["Zapora znów odrzuci połączenia z API dostawcy poza bramą, a nowe sesje pójdą przez bramę API."],
    ryzyko: wlacz ? { poziom: "wysokie", powod: "Omija bramę API, czyli jedyną drogę do modelu pod kontrolą Danaco Official." } : { poziom: "srednie", powod: "Trwające sesje bezpośrednie stracą połączenie." },
    cofniecie: wlacz ? "Przycisk „Wyłącz połączenie bezpośrednie” przywraca zaporę i wymóg bramy." : "Przycisk „Włącz połączenie bezpośrednie” przywraca stan sprzed zmiany.", ostrzezenia: [],
    poSukcesie: uniewaznijDaneConfig,
  };
}

function blokBramy(serwer, raport) {
  const b = (raport.brama_api || {})[serwer];
  const klucz = "config-brama-" + serwer;
  if (!b) return blok({ klucz, tytul: "Brama API · " + serwer, klasaTytulu: "k-tytul-karty" }, komunikat("uwaga", "Serwer nie przekazał stanu przełącznika połączenia bezpośredniego.", null));
  if (b.dostepne === false) return blok({ klucz, tytul: "Brama API · " + serwer, klasaTytulu: "k-tytul-karty" }, komunikat("info", b.powod || "Brak stanu przełącznika.", null));
  const bezposrednio = b.direct_requested === true;
  return blok({ klucz, tytul: "Brama API · " + serwer, klasaTytulu: "k-tytul-karty",
    podtytul: bezposrednio ? "Połączenie bezpośrednie z silnikiem jest włączone" : "Wszystko idzie wyłącznie przez bramę API" },
    b.nieswiezy ? komunikat("uwaga", "Stan przełącznika nie był odświeżany od ponad trzech minut (sprawdź danaco-api-direct-enforce.timer).", null) : null,
    b.consistent === false ? komunikat("uwaga", "Zapora albo ustawienia sesji nie zgadzają się ze stanem przełącznika; timer naprawia to co minutę.", null) : null,
    faktySzczegolow([
      ["Połączenie z silnikiem", plakietka(bezposrednio ? "krytyczne" : "ok", bezposrednio ? "Bezpośrednie (poza bramą)" : "Tylko przez bramę API", null), null],
      ["Zapora bramy", plakietka(b.firewall_active ? "ok" : (bezposrednio ? "uwaga" : "krytyczne"), b.firewall_active ? "Aktywna" : "Zdjęta", null), null],
      ["Stan z", czasZWiekiem(b.checked_at ? new Date(b.checked_at * 1000).toISOString() : null)],
    ]),
    h("div", { klasa: "config-wersje-przyciski", klucz: "config-brama|przyciski|" + serwer },
      przyciskAkcji({
        klucz: "config-brama|przelacz|" + serwer, tekst: bezposrednio ? "Wyłącz połączenie bezpośrednie" : "Włącz połączenie bezpośrednie", dostepna: true, maly: true,
        wariant: bezposrednio ? "przycisk" : "przycisk-niebezpieczny",
        opis: "Jedyne miejsce, w którym można zmienić to ustawienie. Wymaga potwierdzenia w oknie i ponownego hasła Danaco Official; dotyczy tego serwera.",
        dziala: () => otworzOknoAkcji(kontekstBramyApi(serwer, !bezposrednio)),
      })));
}

export function trescWersji(raport) {
  return serweryRaportu(raport).flatMap((s) => [blokSerwera(s, raport), blokBramy(s, raport)]);
}
