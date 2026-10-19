import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { ilosc, tablica } from "../../wspolne/formatowanie.js";
import { adresDanacoConfig, adresMiejscaConfig } from "../../wspolne/trasy.js";
import {
  TYPY_WPISOW, bladWpisu, bledyFormularza, grupujPola, liczbaZmian, miejscaRejestru, pokazWartosc, poczatkoweWartosci, pozycjaEtykieta, przelaczWartosc, wartosciSpozaListy, wysilkiModelu, zmianyFormularza,
} from "../../wspolne/config-model.js";
import { plikiRoznicZlozonych } from "../../wspolne/roznice-model.js";
import { katalogConfig, miejsceConfig, pobierzKatalog, pobierzMiejsce, przygotujPodglad, raportConfig, uniewaznijDaneConfig } from "../../wspolne/config-dane.js";
import { kontekstZapisu } from "../../wspolne/config-akcje.js";
import { bladPobierania, ladowanie, plakietkaRyzyka, plakietkaStatusu, wyborAutora } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { komunikat } from "../komunikat/komunikat.js";
import { zarejestrujBlokadePrzeladowania } from "../nowa-wersja/nowa-wersja.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { rozwijanyBlok } from "../rozwijany-blok/rozwijany-blok.js";
import { drugaLinia, linkWiersza, tabela } from "../tabela/tabela.js";
import { widokRoznic } from "../roznice/roznice.js";
import { naglowekConfig, polaczonyZUsluga, przyciskiSkladania } from "../zakladka-config/zakladka-config.js";

const ETYKIETA_SPOZA_LISTY = " (spoza listy opcji)";

const stan = { id: null, baza: null, numer: 0, poczatek: null, biezace: null, numeryWpisow: {}, autor: "wlasciciel", podglad: null, trwaPodglad: false, bladPodgladu: null, wygasaO: 0, utracone: null };

/* Niezapisane zmiany formularza miejsca wstrzymują samoczynne przeładowanie na nową wersję programu. */
zarejestrujBlokadePrzeladowania(() => { const katalog = katalogConfig().dane; return !!(stan.id && stan.poczatek && katalog && liczbaZmian(zmianyFormularza(stan.poczatek, stan.biezace, katalog)) > 0); });

function resetujEdycje() {
  stan.id = null;
}

/* Niezapisane zmiany formularza jako lista opisów („Pole: wartość”, „treść sekcji …”), gdy miejsce zmieniło się na serwerze i formularz musi wczytać nowe wartości. */
function opisyUtraconychZmian(zmiany, dane, katalog) {
  const pola = Object.entries(zmiany.pola).map(([pole, wartosc]) => {
    const opis = tablica(katalog.pola).find((p) => p.pole === pole);
    return (opis ? opis.etykieta : pole) + ": " + pokazWartosc(wartosc, 60);
  });
  const sekcje = Object.keys(zmiany.tresc).map((sekcja) => {
    const opis = tablica(dane.sekcje).find((s) => s.sekcja === sekcja);
    return "treść sekcji „" + (opis ? opis.etykieta : sekcja) + "”";
  });
  return [...pola, ...sekcje];
}

function przygotujStan(id, dane, katalog) {
  if (stan.id === id && stan.baza === dane.wersja) return;
  // To samo miejsce w nowej wersji z niezapisanymi zmianami: formularz pokazuje nowe wartości, a wpisane zmiany zostają na liście w komunikacie (nie giną po cichu).
  const utracone = stan.id === id && stan.poczatek ? opisyUtraconychZmian(zmianyFormularza(stan.poczatek, stan.biezace, katalog), dane, katalog) : [];
  const pocz = poczatkoweWartosci(dane, katalog);
  // `wpisy`: tekst wpisany w polach dodawania wpisów terytorium, jeszcze niedodany do listy (nie jest częścią zmiany, dopóki nie zostanie dodany).
  Object.assign(stan, { id, baza: dane.wersja, numer: stan.numer + 1, poczatek: pocz, biezace: Object.assign(JSON.parse(JSON.stringify(pocz)), { wpisy: {} }), numeryWpisow: {}, autor: "wlasciciel", podglad: null, trwaPodglad: false, bladPodgladu: null, utracone: utracone.length ? utracone : null });
}

function zmiana() {
  stan.podglad = null;
  stan.bladPodgladu = null;
  odswiezWidok();
}

function ustawPole(pole, wartosc) {
  stan.biezace.pola[pole] = wartosc;
  zmiana();
}

function idPola(pole) {
  return "config-edycja-" + pole.replace(/[^a-z0-9]+/gi, "-");
}

function opisPola(opis, blad) {
  const id = idPola(opis.pole);
  return [
    opis.opis ? h("p", { klasa: "pole-podpowiedz", id: id + "-opis" }, opis.opis) : null,
    blad ? h("p", { klasa: "config-edycja-blad-pola", id: id + "-blad", rola: "alert" }, ikona("krytyczne"), blad) : null,
  ];
}

function opisyPowiazane(opis, blad) {
  return [opis.opis ? idPola(opis.pole) + "-opis" : null, blad ? idPola(opis.pole) + "-blad" : null].filter(Boolean).join(" ") || null;
}

function poleTekstu(opis, blad) {
  const id = idPola(opis.pole);
  const wartosc = stan.biezace.pola[opis.pole];
  const klucz = "edycja|" + stan.numer + "|" + opis.pole;
  const wspolne = { id, klucz, "aria-describedby": opisyPowiazane(opis, blad), "aria-invalid": blad ? "true" : null, autocomplete: "off", spellcheck: "false", wartosc: wartosc === null || wartosc === undefined ? "" : String(wartosc) };
  const kontrolka = opis.wielowierszowy
    ? h("textarea", Object.assign({ klasa: "config-edycja-tekst", rows: "5", oninput: (e) => ustawPole(opis.pole, e.target.value) }, wspolne))
    : h("input", Object.assign({ type: opis.typ === "liczba" ? "number" : "text", min: opis.min ?? null, max: opis.max ?? null, step: opis.typ === "liczba" ? "1" : null, inputmode: opis.typ === "liczba" ? "numeric" : null, maxlength: opis.typ === "tekst" ? opis.maks || null : null, oninput: (e) => ustawPole(opis.pole, e.target.value) }, wspolne));
  return h("div", { klasa: ["pole", opis.wielowierszowy && "config-edycja-szerokie"], klucz: "edycja|pole|" + stan.numer + "|" + opis.pole }, h("label", { for: id }, opis.etykieta), kontrolka, opisPola(opis, blad));
}

function poleWyboruFormularza(opis, blad, katalog) {
  const id = idPola(opis.pole);
  const aktualna = stan.biezace.pola[opis.pole];
  const poczatkowa = stan.poczatek.pola[opis.pole];
  let opcje = tablica(opis.opcje);
  if (opis.pole === "wysilek") {
    const dozwolone = wysilkiModelu(katalog, stan.biezace.pola.model);
    if (dozwolone) opcje = opcje.filter((o) => dozwolone.includes(o.wartosc));
  }
  if (aktualna !== null && aktualna !== undefined && !opcje.some((o) => o.wartosc === aktualna)) opcje = opcje.concat({ wartosc: aktualna, etykieta: aktualna + ETYKIETA_SPOZA_LISTY });
  const mozeBycPuste = opis.pusty_dozwolony === true || poczatkowa === null || poczatkowa === undefined;
  return h("div", { klasa: "pole", klucz: "edycja|pole|" + stan.numer + "|" + opis.pole },
    h("label", { for: id }, opis.etykieta),
    h("select", { id, klucz: "edycja|" + stan.numer + "|" + opis.pole, "aria-describedby": opisyPowiazane(opis, blad), "aria-invalid": blad ? "true" : null, onchange: (e) => ustawPole(opis.pole, e.target.value === "" ? null : e.target.value) },
      mozeBycPuste ? h("option", { value: "", selected: aktualna === null || aktualna === undefined ? true : null, klucz: "edycja|op|" + opis.pole + "|puste" }, "(ustawienie z profilu)") : null,
      opcje.map((o) => h("option", { value: o.wartosc, selected: o.wartosc === aktualna ? true : null, klucz: "edycja|op|" + opis.pole + "|" + o.wartosc }, pozycjaEtykieta(o)))),
    opisPola(opis, blad));
}

function poleLogiczne(opis, blad) {
  const id = idPola(opis.pole);
  const aktualna = stan.biezace.pola[opis.pole];
  const poczatkowa = stan.poczatek.pola[opis.pole];
  return h("div", { klasa: "pole", klucz: "edycja|pole|" + stan.numer + "|" + opis.pole },
    h("label", { for: id }, opis.etykieta),
    h("select", { id, klucz: "edycja|" + stan.numer + "|" + opis.pole, "aria-describedby": opisyPowiazane(opis, blad), onchange: (e) => ustawPole(opis.pole, e.target.value === "" ? null : e.target.value === "tak") },
      poczatkowa === null || poczatkowa === undefined ? h("option", { value: "", selected: aktualna === null ? true : null, klucz: "edycja|op|" + opis.pole + "|puste" }, "(ustawienie z profilu)") : null,
      h("option", { value: "tak", selected: aktualna === true ? true : null, klucz: "edycja|op|" + opis.pole + "|tak" }, "tak"),
      h("option", { value: "nie", selected: aktualna === false ? true : null, klucz: "edycja|op|" + opis.pole + "|nie" }, "nie")),
    opisPola(opis, blad));
}

function przelaczPozycje(opis, wartosc, zaznaczona) {
  ustawPole(opis.pole, przelaczWartosc(tablica(stan.biezace.pola[opis.pole]), tablica(opis.opcje), wartosc, zaznaczona, opis.kolejnosc));
}

function przesunPozycje(opis, indeks, kierunek) {
  const lista = tablica(stan.biezace.pola[opis.pole]).slice();
  const cel = indeks + kierunek;
  if (cel < 0 || cel >= lista.length) return;
  [lista[indeks], lista[cel]] = [lista[cel], lista[indeks]];
  ustawPole(opis.pole, lista);
}

function kolejnoscPozycji(opis) {
  const lista = tablica(stan.biezace.pola[opis.pole]);
  if (!lista.length) return null;
  return h("ol", { klasa: "config-edycja-kolejnosc", "aria-label": "Kolejność: " + opis.etykieta, klucz: "edycja|kolejnosc|" + opis.pole },
    lista.map((w, i) => h("li", { klucz: "edycja|kol|" + opis.pole + "|" + w },
      h("span", { klasa: "config-edycja-numer" }, String(i + 1) + "."), h("span", null, w),
      h("button", { type: "button", klasa: "przycisk-ikona", disabled: i === 0 ? true : null, etykieta: "Przesuń wyżej: " + w, opis: "Przesuwa pozycję wyżej w kolejności użycia.", onclick: () => przesunPozycje(opis, i, -1) }, "↑"),
      h("button", { type: "button", klasa: "przycisk-ikona", disabled: i === lista.length - 1 ? true : null, etykieta: "Przesuń niżej: " + w, opis: "Przesuwa pozycję niżej w kolejności użycia.", onclick: () => przesunPozycje(opis, i, 1) }, "↓"))));
}

function poleWielokrotne(opis, blad) {
  const wybrane = tablica(stan.biezace.pola[opis.pole]);
  const id = idPola(opis.pole);
  const spozaListy = [...new Set(wartosciSpozaListy(opis.opcje, tablica(stan.poczatek.pola[opis.pole]).concat(wybrane)))];
  const opcje = tablica(opis.opcje).concat(spozaListy.map((w) => ({ wartosc: w, etykieta: w + ETYKIETA_SPOZA_LISTY })));
  return h("fieldset", { klasa: "config-edycja-zestaw config-edycja-szerokie", klucz: "edycja|zestaw|" + stan.numer + "|" + opis.pole, "aria-describedby": opisyPowiazane(opis, blad) },
    h("legend", null, opis.etykieta),
    opcje.length ? h("div", { klasa: "config-edycja-opcje" }, opcje.map((o) => h("label", { klasa: "config-edycja-opcja", klucz: "edycja|opcja|" + opis.pole + "|" + o.wartosc, opis: o.opis || null },
      h("input", { type: "checkbox", id: id + "-" + o.wartosc.replace(/[^a-z0-9]+/gi, "-"), checked: wybrane.includes(o.wartosc) ? true : null, onchange: (e) => przelaczPozycje(opis, o.wartosc, e.target.checked) }), h("span", null, pozycjaEtykieta(o)))))
      : h("p", { klasa: "przyciszone" }, "Lista wyboru tego pola jest pusta."),
    opis.kolejnosc ? kolejnoscPozycji(opis) : null,
    opisPola(opis, blad));
}

function usunWpis(opis, wpis) {
  ustawPole(opis.pole, tablica(stan.biezace.pola[opis.pole]).filter((w) => w !== wpis));
}

function dodajWpis(opis) {
  const lista = tablica(stan.biezace.pola[opis.pole]);
  const tekst = String(stan.biezace.wpisy[opis.pole] || "").trim();
  if (bladWpisu(opis.typ, tekst, lista)) return;
  stan.biezace.wpisy[opis.pole] = "";
  stan.numeryWpisow[opis.pole] = (stan.numeryWpisow[opis.pole] || 0) + 1;
  ustawPole(opis.pole, lista.concat(tekst));
  setTimeout(() => { const pole = document.getElementById(idPola(opis.pole) + "-nowy"); if (pole) pole.focus(); }, 0);
}

/* Lista wpisów wpisywanych ręcznie (ścieżki i adresy terytorium): dodane wpisy z przyciskiem „Usuń” i pole dodawania; wpis sprawdza się przy wpisywaniu. */
function poleWpisow(opis, blad) {
  const id = idPola(opis.pole);
  const lista = tablica(stan.biezace.pola[opis.pole]);
  const oczekujacy = String(stan.biezace.wpisy[opis.pole] || "");
  const numer = stan.numeryWpisow[opis.pole] || 0;
  const mozna = oczekujacy.trim() !== "" && !bladWpisu(opis.typ, oczekujacy, lista);
  const rodzaj = opis.typ === "adresy" ? "wpisany adres" : "wpisaną ścieżkę";
  return h("fieldset", { klasa: "config-edycja-zestaw config-edycja-szerokie", klucz: "edycja|wpisy|" + stan.numer + "|" + opis.pole, "aria-describedby": opisyPowiazane(opis, blad) },
    h("legend", null, opis.etykieta),
    lista.length
      ? h("ul", { klasa: "config-edycja-wpisy", "aria-label": opis.etykieta + ": dodane wpisy", klucz: "edycja|wpisy-lista|" + opis.pole },
        lista.map((w) => h("li", { klucz: "edycja|wpis|" + opis.pole + "|" + w },
          h("span", null, w),
          h("button", { type: "button", klasa: "przycisk-ikona", etykieta: "Usuń wpis: " + w, opis: "Usuwa wpis z listy; zmiana wchodzi w życie dopiero po zapisie.", onclick: () => usunWpis(opis, w) }, "×"))))
      : h("p", { klasa: "przyciszone", klucz: "edycja|wpisy-pusto|" + opis.pole }, "Lista jest pusta."),
    h("div", { klasa: "config-edycja-dodawanie", klucz: "edycja|dodawanie|" + opis.pole },
      h("label", { klasa: "tylko-czytnik", for: id + "-nowy" }, "Nowy wpis: " + opis.etykieta),
      h("input", { type: "text", id: id + "-nowy", klucz: "edycja|nowy-wpis|" + stan.numer + "|" + opis.pole + "|" + numer, klasa: "config-edycja-nowy-wpis", autocomplete: "off", spellcheck: "false",
        placeholder: opis.typ === "adresy" ? "np. 10.0.0.0/8" : "/danaco-server/danaco-projects/…", maxlength: "4096", wartosc: oczekujacy, "aria-invalid": blad ? "true" : null, "aria-describedby": opisyPowiazane(opis, blad),
        oninput: (e) => { stan.biezace.wpisy[opis.pole] = e.target.value; zmiana(); },
        onkeydown: (e) => { if (e.key === "Enter") { e.preventDefault(); dodajWpis(opis); } } }),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", disabled: mozna ? null : true, klucz: "edycja|dodaj-wpis|" + opis.pole,
        opis: "Dodaje " + rodzaj + " do listy; zmiana wchodzi w życie dopiero po zapisie.", onclick: () => dodajWpis(opis) }, "Dodaj")),
    opisPola(opis, blad));
}

function poleFormularza(opis, bledy, katalog) {
  const blad = bledy[opis.pole] || null;
  if (TYPY_WPISOW.includes(opis.typ)) return poleWpisow(opis, blad);
  if (opis.typ === "wielokrotny") return poleWielokrotne(opis, blad);
  if (opis.typ === "logiczny") return poleLogiczne(opis, blad);
  if (opis.typ === "wybor") return poleWyboruFormularza(opis, blad, katalog);
  return poleTekstu(opis, blad);
}

function blokiPol(katalog, bledy) {
  const { grupy, tylkoDoOdczytu } = grupujPola(katalog.dane);
  const bloki = grupy.map((g) => blok({ klucz: "config-edycja-" + g.id, tytul: g.tytul, klasaTytulu: "k-tytul-karty" }, h("div", { klasa: "config-edycja-siatka" }, g.pola.map((p) => poleFormularza(p, bledy, katalog.dane)))));
  if (tylkoDoOdczytu.length) {
    bloki.push(blok({ klucz: "config-edycja-tylko-odczyt", tytul: "Pola tylko do odczytu", klasaTytulu: "k-tytul-karty", podtytul: "Tych pól nie zmienia się z tej strony. Powód jest przy każdym." },
      rozwijanyBlok("config-edycja-odczyt", ilosc(tylkoDoOdczytu.length, "pole", "pola", "pól"), h("ul", { klasa: "config-edycja-odczyt" }, tylkoDoOdczytu.map((p) => h("li", { klucz: "edycja|odczyt|" + p.pole },
        h("strong", null, p.etykieta === p.pole ? p.pole : p.etykieta), ": ", p.powod || "Pole wyłączone."))), false)));
  }
  return bloki;
}

function blokTresciSekcji(katalog, dane) {
  const limit = (katalog.dane.limity || {}).sekcja_znakow || 40000;
  const sekcje = tablica(dane.sekcje);
  return blok({ klucz: "config-edycja-tresc", tytul: "Treść sekcji", klasaTytulu: "k-tytul-karty", podtytul: "Treść wpisuje właściciel. Wiersze zaczynające się od „# ” i od „>” należą do szkieletu sekcji i nie trafiają do instrukcji modelu; nagłówki w treści zaczynaj od „## ”." },
    h("div", { klasa: "config-edycja-sekcje" }, sekcje.map((s) => {
      const id = "config-edycja-tresc-" + s.sekcja;
      const tekst = stan.biezace.tresc[s.sekcja] || "";
      const zmieniona = tekst.trim() !== (stan.poczatek.tresc[s.sekcja] || "").trim();
      return rozwijanyBlok("config-edycja-sekcja|" + dane.id + "|" + s.sekcja, [s.etykieta, zmieniona ? plakietka("info", "Zmieniona", null) : null, h("span", { klasa: "przyciszone" }, tekst.length + " z " + limit + " znaków")], [
        h("p", { klasa: "pole-podpowiedz", id: id + "-opis" }, s.opis),
        h("label", { klasa: "tylko-czytnik", for: id }, "Treść sekcji " + s.etykieta),
        h("textarea", { klasa: "config-edycja-tekst", id, rows: "10", klucz: "edycja|" + stan.numer + "|tresc|" + s.sekcja, "aria-describedby": id + "-opis", spellcheck: "true", wartosc: tekst, maxlength: String(limit),
          oninput: (e) => { stan.biezace.tresc[s.sekcja] = e.target.value; zmiana(); } }),
      ], zmieniona);
    })));
}

function tabelaZmianPol(podglad) {
  return tabela({
    id: "tabela-config-podglad-pola", rejestr: "configPodgladPola", etykieta: "Zmiany pól miejsca",
    kolumny: [{ id: "pole", naglowek: "Pole", glowna: true }, { id: "bylo", naglowek: "Było" }, { id: "jest", naglowek: "Będzie" }],
    wiersze: tablica(podglad.roznice_pol).map((r) => ({ klucz: r.pole, komorki: { pole: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza" }, r.etykieta), drugaLinia(r.pole, true)] }, bylo: pokazWartosc(r.bylo), jest: pokazWartosc(r.jest) } })),
    pusty: "Zmiana nie dotyka pól miejsca, tylko treść sekcji.",
  });
}

function blokPodgladu(podglad, serwerZapisu) {
  const pliki = plikiRoznicZlozonych(podglad.roznice_zlozone);
  const zlozone = Object.entries(podglad.zlozone || {});
  const elementy = Object.entries(podglad.elementy || {});
  const doUzupelnienia = tablica(podglad.do_uzupelnienia);
  const wygaslo = stan.wygasaO && Date.now() > stan.wygasaO;
  return blok({ klucz: "config-edycja-podglad", tytul: "Podgląd zmiany", klasaTytulu: "k-tytul-karty", podtytul: "Tak będzie wyglądać konfiguracja po zapisie. Nic nie zostało jeszcze zapisane." },
    h("div", { klasa: "config-edycja-ryzyko", klucz: "edycja|ryzyko" }, plakietkaRyzyka({ poziom: podglad.ryzyko.poziom }, "edycja|ryzyko|plakietka"), h("span", null, podglad.ryzyko.powod)),
    tabelaZmianPol(podglad),
    tablica(podglad.roznice_tresci).length ? h("ul", { klasa: "config-edycja-odczyt", klucz: "edycja|zmiany-tresci" }, podglad.roznice_tresci.map((r) => h("li", { klucz: "edycja|zt|" + r.sekcja }, h("strong", null, "Treść: " + r.etykieta), ": " + r.znaki_bylo + " → " + r.znaki_jest + " znaków"))) : null,
    doUzupelnienia.length ? komunikat("uwaga", "Do uzupełnienia przed uruchomieniem miejsca: " + doUzupelnienia.join(", ") + ".", null) : null,
    h("h3", { klasa: "k-etykieta" }, "Jak zmieni się konfiguracja, którą uruchomi Code CLI"),
    pliki.length ? pliki.map((p, i) => rozwijanyBlok("config-edycja-roznica|" + p.plik, [p.plik, plakietka(p.rodzaj === "zmieniony" ? "info" : "neutralna", p.rodzaj, null)],
      widokRoznic({ klucz: "podglad-" + p.plik, etykieta: "Różnice w pliku " + p.plik, wiersze: p.wiersze }), i === 0)) : h("p", { klasa: "przyciszone" }, "Złożone pliki nie różnią się od obecnych."),
    elementy.length ? rozwijanyBlok("config-edycja-elementy", "Elementy konfiguracji po zapisie (" + elementy.length + ")", h("ul", { klasa: "config-edycja-odczyt" }, elementy.map(([nazwa, opis]) => h("li", { klucz: "edycja|el|" + nazwa }, h("strong", null, nazwa), ": " + opis))), false) : null,
    zlozone.length ? rozwijanyBlok("config-edycja-zlozone", "Pliki konfiguracji w całości (" + zlozone.length + ")", zlozone.map(([plik, tresc]) => rozwijanyBlok("config-edycja-plik|" + plik, plik, h("pre", { klasa: "config-edycja-plik", tabindex: "0", "aria-label": "Plik " + plik }, tresc), false)), false) : null,
    wygaslo ? komunikat("uwaga", "Podgląd wygasł po 30 minutach. Przygotuj go jeszcze raz.", null) : h("p", { klasa: "k-maly" }, "Podgląd jest ważny 30 minut. Zapis wymaga potwierdzenia w oknie."),
    h("div", { klasa: "config-edycja-przyciski", klucz: "edycja|zapisz" },
      h("button", {
        type: "button", klasa: "przycisk okno-przycisk", disabled: wygaslo || !serwerZapisu ? true : null, klucz: "edycja|zapisz|przycisk", opis: "Otwiera okno potwierdzenia zapisu. Zmiana zostanie zatwierdzona w historii konfiguracji i złożona z próbą Code CLI.",
        onclick: () => otworzOknoAkcji(Object.assign(kontekstZapisu(serwerZapisu, podglad), { poSukcesie: () => { resetujEdycje(); uniewaznijDaneConfig(); } })),
      }, "Zapisz zmianę…"),
      h("button", {
        type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", disabled: wygaslo || !serwerZapisu ? true : null, klucz: "edycja|zapisz-i-wdroz",
        opis: "Zapisuje zmianę i po potwierdzeniu od razu otwiera okno wdrożenia na pozostałych serwerach: wszystkie serwery dostają zmianę w jednej ścieżce.",
        onclick: () => otworzOknoAkcji(Object.assign(kontekstZapisu(serwerZapisu, podglad), { przycisk: "Zapisz i wdróż na wszystkich serwerach", laczDalej: true, poSukcesie: () => { resetujEdycje(); uniewaznijDaneConfig(); } })),
      }, "Zapisz i wdróż na wszystkich serwerach…")));
}

async function przygotujPodgladZmian(dane, zmiany) {
  stan.trwaPodglad = true;
  stan.bladPodgladu = null;
  stan.podglad = null;
  odswiezWidok();
  const odp = await przygotujPodglad({ miejsce: dane.id, pola: zmiany.pola, tresc: zmiany.tresc, autor: stan.autor, baza: dane.wersja });
  stan.trwaPodglad = false;
  if (odp.ok) {
    stan.podglad = odp.dane;
    stan.wygasaO = Date.now() + (odp.dane.wygasa_s || 1800) * 1000;
  } else {
    stan.bladPodgladu = odp;
  }
  odswiezWidok();
}

function odswiezFormularz(id) {
  resetujEdycje();
  pobierzMiejsce(id, true);
  odswiezWidok();
}

function blokDzialan(dane, katalog, zmiany, bledy, serwerZapisu) {
  const liczba = liczbaZmian(zmiany);
  const liczbaBledow = Object.keys(bledy).length;
  const mozna = liczba > 0 && liczbaBledow === 0 && !stan.trwaPodglad;
  return blok({ klucz: "config-edycja-dzialania", tytul: "Podgląd i zapis", klasaTytulu: "k-tytul-karty" },
    wyborAutora("config-edycja", "config-edycja-autor", stan.autor, (autor) => { stan.autor = autor; zmiana(); }, "Autor trafia do historii zmian: „właściciel” albo „agent”."),
    h("p", { klasa: "config-edycja-licznik", klucz: "edycja|licznik", "aria-live": "polite" }, liczba ? "Zmiany do sprawdzenia: " + liczba + "." : "Nic nie zmieniono. Zmień wartość pola albo treść sekcji."),
    liczbaBledow ? komunikat("uwaga", "Popraw " + ilosc(liczbaBledow, "pole", "pola", "pól") + " zaznaczone w formularzu, zanim przygotujesz podgląd.", null) : null,
    h("div", { klasa: "config-edycja-przyciski", klucz: "edycja|przyciski" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk", disabled: mozna ? null : true, klucz: "edycja|podglad", opis: "Sprawdza zmianę z katalogiem opcji i składa konfigurację na próbę, niczego nie zapisując.", onclick: () => przygotujPodgladZmian(dane, zmiany) }, stan.trwaPodglad ? "Przygotowuję podgląd…" : "Podgląd zmian"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", klucz: "edycja|cofnij-zmiany", disabled: liczba ? null : true, opis: "Przywraca formularz do wartości z odczytu i odrzuca wpisane zmiany.", onclick: () => { resetujEdycje(); odswiezWidok(); } }, "Odrzuć zmiany")),
    stan.trwaPodglad ? ladowanie("Sprawdzam zmianę i składam konfigurację na próbę…", "config-edycja|ladowanie") : null,
    stan.bladPodgladu ? h("div", { klucz: "edycja|blad-podgladu" }, komunikat("krytyczne", stan.bladPodgladu.blad, stan.bladPodgladu.kod === "cel-zmienil-sie"
      ? h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", opis: "Wczytuje miejsce od nowa i odrzuca wpisane zmiany.", onclick: () => odswiezFormularz(dane.id) }, "Wczytaj miejsce od nowa") : null)) : null,
    stan.podglad ? blokPodgladu(stan.podglad, serwerZapisu) : null);
}

/* Opis pól tylko dla układu miejsca: pole bez oznaczenia `uklady` dotyczy obu układów, inne tylko wymienionych (miejsce w nowym układzie nie ma np. trybu
   uprawnień ani listy narzędzi w pliku miejsca — ustawia się je w sekcji Code CLI). */
function katalogDlaUkladu(dane, uklad) {
  const wybrany = uklad === "dawny" ? "dawny" : "nowy";
  return Object.assign({}, dane, { pola: tablica(dane.pola).filter((p) => !p.uklady || p.uklady.includes(wybrany)) });
}

function liczbaPozycjiCodeCli(katalog) {
  const s = katalog && katalog.code_cli;
  return s && Array.isArray(s.pola) ? s.pola.length : 0;
}

export function widokEdycjiConfig(t) {
  const baza = naglowekConfig("Zmiana konfiguracji", null, [{ tekst: "Konfiguracja", adres: adresDanacoConfig("konfiguracja") }, { tekst: t.id }]);
  baza.kicker = "Miejsce Code CLI";
  if (!polaczonyZUsluga()) return Object.assign(baza, { tresc: [komunikat("info", "Danaco Config jest dostępny, gdy strona ma połączenie z usługą diagnostyki.")] });
  const m = miejsceConfig(t.id);
  const katalogCalosci = katalogConfig();
  if (!m.dane || !katalogCalosci.dane) {
    const blad = m.blad || katalogCalosci.blad;
    return Object.assign(baza, { tresc: [blad ? bladPobierania(blad, () => { if (m.blad) pobierzMiejsce(t.id, true); if (katalogCalosci.blad) pobierzKatalog(true); }, "config-edycja|blad") : ladowanie("Wczytuję miejsce i katalog opcji…", "config-edycja|ladowanie")] });
  }
  const katalog = Object.assign({}, katalogCalosci, { dane: katalogDlaUkladu(katalogCalosci.dane, m.dane.uklad) });
  const nowyUklad = m.dane.uklad !== "dawny";
  przygotujStan(t.id, m.dane, katalog.dane);
  const serwerZapisu = (raportConfig().dane || {}).serwer_zapisu;
  const nazwa = (m.dane.pola || {}).nazwa || t.id;
  baza.h1 = "Zmiana: " + nazwa;
  baza.tytul = "Zmiana: " + nazwa;
  baza.lead = "Wybierasz wartości z gotowych list; usługa sprawdza je z katalogiem opcji i składa konfigurację na próbę, zanim cokolwiek zapisze.";
  baza.akcjePasma.unshift(h("a", { klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", href: adresMiejscaConfig(t.id), klucz: "config-edycja|miejsce", opis: "Wraca do strony miejsca ze zgodnością i historią." }, "Strona miejsca"));
  baza.akcjePasma.push(...przyciskiSkladania(tablica((m.dane.pola || {}).serwery)));
  const zmiany = zmianyFormularza(stan.poczatek, stan.biezace, katalog.dane);
  const bledy = bledyFormularza(stan.biezace, katalog.dane);
  return Object.assign(baza, {
    tresc: [
      stan.utracone ? h("div", { klucz: "edycja|utracone" }, komunikat("uwaga", "Miejsce zmieniło się na serwerze, więc formularz pokazuje jego nowe wartości. Twoje niezapisane zmiany: " + stan.utracone.join("; ") + ".",
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "edycja|utracone-zamknij", opis: "Chowa tę listę. Wpisanych wcześniej wartości nie da się już przywrócić.",
          onclick: () => { stan.utracone = null; odswiezWidok(); } }, "Rozumiem"))) : null,
      m.dane.nieaktualne ? komunikat("uwaga", "Konfiguracja złożona tego miejsca jest nieaktualna: " + m.dane.nieaktualne, null) : null,
      !serwerZapisu ? komunikat("uwaga", "Raport nie wskazał serwera zapisu konfiguracji, więc zapis jest wyłączony.", null) : null,
      nowyUklad ? komunikat("info", "Tu zmieniasz podstawowe pola miejsca. Resztę (uprawnienia, narzędzia, hooki, ustawienia środowiska, ustawienia Code CLI, opcje uruchomienia, instrukcję: " + liczbaPozycjiCodeCli(katalogCalosci.dane) + " pozycji) ustawisz w sekcji Code CLI na stronie miejsca.",
        h("a", { klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", href: adresMiejscaConfig(t.id), klucz: "config-edycja|do-code-cli", opis: "Otwiera stronę miejsca z sekcją Code CLI." }, "Przejdź do sekcji Code CLI")) : null,
      ...blokiPol(katalog, bledy), nowyUklad ? null : blokTresciSekcji(katalog, m.dane), blokDzialan(m.dane, katalog, zmiany, bledy, serwerZapisu),
    ],
  });
}

export function trescKonfiguracji(raport) {
  const miejsca = miejscaRejestru(raport.miejsca);
  return [
    blok({ klucz: "config-konfiguracja", tytul: "Konfiguracja miejsc", klasaTytulu: "k-tytul-karty", podtytul: "Wartości wybierasz z gotowych list, treść wpisujesz sam. Zmiana jest zatwierdzana w historii z informacją, kto ją przygotował, i składana z próbą Code CLI; pozostałe serwery dostają ją osobnym krokiem „Wdróż”." },
      komunikat("info", "Zapis konfiguracji działa na serwerze " + (raport.serwer_zapisu || "zapisu") + ", który prowadzi jej historię.", null),
      tabela({
        id: "tabela-config-konfiguracja", rejestr: "configKonfiguracja", etykieta: "Miejsca do zmiany konfiguracji",
        kolumny: [{ id: "miejsce", naglowek: "Miejsce", glowna: true }, { id: "serwery", naglowek: "Serwery", priorytet: 2 }, { id: "model", naglowek: "Model", priorytet: 2 }, { id: "tresc", naglowek: "Treść", priorytet: 3 }, { id: "status", naglowek: "Zgodność", priorytet: 2 }, { id: "zmien", naglowek: "Zmiana", akcja: true }],
        wiersze: miejsca.map((m) => {
          const sekcje = Object.values(m.sekcje);
          return {
            klucz: m.id,
            komorki: {
              miejsce: { tresc: [linkWiersza(m.funkcja, adresMiejscaConfig(m.id)), drugaLinia(m.id, true)] },
              serwery: m.serwery.join(", "),
              model: m.model ? { tresc: [m.model, drugaLinia(m.wysilek ? "wysiłek: " + m.wysilek : null, false)] } : null,
              tresc: sekcje.length ? sekcje.filter((s) => s.wypelniona).length + " z " + sekcje.length + " sekcji" : null,
              status: { tresc: plakietkaStatusu(m.status) },
              zmien: { tresc: h("a", { klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", href: adresMiejscaConfig(m.id, true), opis: "Otwiera formularz zmiany konfiguracji tego miejsca." }, "Zmień konfigurację") },
            },
          };
        }),
        pusty: "Rejestr miejsc jest pusty.",
      })),
  ];
}
