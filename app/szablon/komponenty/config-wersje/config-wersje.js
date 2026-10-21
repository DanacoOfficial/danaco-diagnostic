import { h } from "../../wspolne/drzewo-dom.js";
import { ilosc, liczba, tablica } from "../../wspolne/formatowanie.js";
import { serweryRaportu, poziomOcenyWersji, wynikTestuStaging } from "../../wspolne/config-model.js";
import { uniewaznijDaneConfig } from "../../wspolne/config-dane.js";
import { czasZWiekiem } from "../../wspolne/elementy-config.js";
import { factList } from "../fact-list/fact-list.js";
import { potwierdzAkcje } from "../config-podglad-zasobu/config-podglad-zasobu.js";
import { komunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";
import { section } from "../section/section.js";

/* ---------- Karta „Wersje Code CLI”: sekcja na serwer, fakty (fact-list), wynik testu staging, przypięcie i powrót przez okno potwierdzenia (confirm) ---------- */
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
    ryzyko: { poziom: "srednie", powod: "Cofnięcie pomija wymóg testu staging." }, cofniecie: "Tak: wersję można przypiąć ponownie po zaliczonym teście staging.", odwracalne: "yes", ostrzezenia: [],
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
    ryzyko: { poziom: "niskie", powod: "Wersja przeszła test staging, a poprzednia zostaje do cofnięcia." }, cofniecie: "Tak: przycisk „Wróć do poprzedniej” przywraca poprzednią wersję.", odwracalne: "yes", ostrzezenia: [], dodatkowe,
    poSukcesie: uniewaznijDaneConfig,
  };
}

function przyciskiWersji(serwer, w) {
  const wroc = w.akcje.wroc;
  const przypnij = w.akcje.przypnij;
  const przycisk = (id, tekst, dostepna, powod, opis, wariant, dziala) => h("button", {
    type: "button", klasa: ["przycisk przycisk-maly", wariant], "data-akcja": id, klucz: "config-wersje|" + id + "|" + serwer, "aria-disabled": dostepna ? null : "true", opis,
    onclick: () => { if (dostepna) dziala(); else powiadom(powod || "Ta czynność jest teraz niedostępna.", "info"); },
  }, tekst);
  return h("div", { klasa: "config-wersje-przyciski", klucz: "config-wersje|przyciski|" + serwer },
    przypnij.dostepna ? przycisk("pin", "Przypnij " + przypnij.wersja, true, null, "Ręcznie przypina do produkcji wersję przetestowaną w staging, gdy automat tego nie zrobił. Wymaga potwierdzenia w oknie.", null, () => potwierdzAkcje(kontekstPrzypiecia(serwer, w))) : null,
    przycisk("rollback", wroc.dostepna ? "Wróć do " + wroc.wersja : "Wróć do poprzedniej", wroc.dostepna, wroc.powod, "Przywraca poprzednią wersję produkcji. Wymaga potwierdzenia w oknie.", "przycisk-obrys", () => potwierdzAkcje(kontekstCofnieciaWersji(serwer, w))),
    przypnij.dostepna ? null : h("p", { klasa: "k-maly" }, "Nie ma wersji do ręcznego przypięcia: automat przypina przetestowane wersje sam, więc przycisku „Zainstaluj” nie ma."));
}

function testStaging(w) {
  const t = w.test_staging;
  if (!t) return h("p", { klasa: "przyciszone" }, "Automat nie zapisał jeszcze wyniku testu staging.");
  const wynik = wynikTestuStaging(t);
  const uwagi = tablica(t.pozycje_do_uwagi);
  return [
    factList({ key: "staging-" + (t.wersja || "x"), label: "Wynik testu staging", items: [
      { id: "wynik", label: "Wynik", value: wynik.tekst, state: { level: wynik.poziom, text: wynik.tekst } }, { id: "wersja", label: "Wersja", value: t.wersja }, { id: "czas", label: "Czas testu", value: czasZWiekiem(t.czas) },
      { id: "trwanie", label: "Czas trwania", value: Number.isFinite(t.czas_trwania_s) ? liczba(t.czas_trwania_s, 1) + " s" : null }, { id: "pozycje", label: "Sprawdzone pozycje", value: Number.isFinite(t.liczba_pozycji) ? String(t.liczba_pozycji) : null },
      { id: "przyczyny", label: "Przyczyny", value: tablica(t.przyczyny).join("; ") || null },
    ] }),
    uwagi.length ? h("ul", { klasa: "config-wersje-uwagi", "aria-label": "Pozycje testu do uwagi" }, uwagi.map((p, i) => h("li", { klucz: "uwaga|" + i },
      plakietka(p.wynik === "blad" ? "krytyczne" : "uwaga", p.wynik === "blad" ? "Błąd" : "Uwaga", null), " ", h("strong", null, p.nazwa), p.opis ? " — " + p.opis : ""))) : null,
  ];
}

function sekcjaSerwera(serwer, raport) {
  const w = (raport.wersje || {})[serwer];
  const klucz = "config-wersje-" + serwer;
  if (!w) return section({ key: klucz, title: serwer }, komunikat("uwaga", "Serwer nie przekazał raportu, więc nie znamy jego wersji Code CLI.", null));
  if (w.dostepne === false) return section({ key: klucz, title: serwer }, komunikat("info", w.powod || "Automat wersji nie zapisał jeszcze stanu.", null));
  const a = w.aktualizacja || {};
  const poziom = poziomOcenyWersji(a);
  const automat = w.automat || {};
  return section({ key: klucz, title: serwer, subtitle: a.tekst || null },
    w.nieswiezy ? komunikat("uwaga", "Automat nie zapisał stanu od ponad dwóch dób, więc nowe wersje nie są pobierane ani testowane.", null) : null,
    w.wymagana_kontrola_produkcji ? komunikat("uwaga", "Po awaryjnym cofnięciu produkcja czeka na kontrolę: " + (w.wymagana_kontrola_produkcji.powod || "brak opisu") + ".", null) : null,
    a.wycofana_wczesniej ? komunikat("uwaga", "Dostępna wersja " + a.wersja + " była już wycofana awaryjnie (" + czasZWiekiem(a.wycofana_wczesniej) + "). Po poprawce wymaga nowego testu w staging.", null) : null,
    factList({ key: "wersje-" + serwer, label: "Wersje Code CLI na serwerze " + serwer, items: [
      { id: "produkcja", label: "Produkcja", value: wersjaZCzasem(w.produkcja) }, { id: "staging", label: "Staging", value: wersjaZCzasem(w.staging) }, { id: "dostepna", label: "Dostępna u producenta", value: wersjaZCzasem(w.dostepna) },
      { id: "poprzednia", label: "Poprzednia produkcja", value: wersjaZCzasem(w.poprzednia_produkcja) },
      { id: "ocena", label: "Ocena aktualizacji", value: a.przetestowana ? "Przetestowana, można wdrożyć" : (a.tekst || "Brak oceny"), state: { level: poziom, text: a.przetestowana ? "Przetestowana, można wdrożyć" : (a.tekst || "Brak oceny") } },
      { id: "do-oceny", label: "Wersja do oceny", value: a.wersja }, { id: "od", label: "Przetestowana od", value: a.przetestowana_od ? czasZWiekiem(a.przetestowana_od) : null },
      { id: "przebieg", label: "Ostatni przebieg automatu", value: automat.czas ? czasZWiekiem(automat.czas) + (automat.wynik ? " · " + automat.wynik : "") : null }, { id: "przyczyny", label: "Przyczyny", value: tablica(automat.przyczyny).join("; ") || null },
      { id: "wycofane", label: "Wersje wycofane", value: Object.keys(w.wycofane || {}).length ? ilosc(Object.keys(w.wycofane).length, "wersja", "wersje", "wersji") + ": " + Object.keys(w.wycofane).join(", ") : null },
    ] }),
    h("h3", { klasa: "k-etykieta" }, "Test w staging"), testStaging(w),
    przyciskiWersji(serwer, w));
}

export function trescWersji(raport) {
  return serweryRaportu(raport).map((s) => sekcjaSerwera(s, raport));
}
