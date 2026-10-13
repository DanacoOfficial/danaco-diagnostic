import { h } from "../../wspolne/drzewo-dom.js";
import { ilosc, tablica } from "../../wspolne/formatowanie.js";
import { pokazWartosc } from "../../wspolne/config-model.js";
import { plikiRoznicZlozonych } from "../../wspolne/roznice-model.js";
import { przygotujPodglad, uniewaznijDaneConfig } from "../../wspolne/config-dane.js";
import { kontekstZapisu } from "../../wspolne/config-akcje.js";
import { ETYKIETY_RYZYKA } from "../../wspolne/dla-obszarow.js";
import { ladowanie } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { filtrListy, filtry, pasujeDoTekstu } from "../filtry/filtry.js";
import { komunikat } from "../komunikat/komunikat.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { rozwijanyBlok } from "../rozwijany-blok/rozwijany-blok.js";
import { widokRoznic } from "../roznice/roznice.js";

/* ---------- Sekcja „Code CLI” na stronie miejsca: pozycje katalogu Code CLI z prostym opisem, kontrolką i zapisem drogą podglądu ---------- */
const KLUCZ_FILTRA = "config-code-cli";
const PRZEDROSTEK_POLA = "code-cli:";
const UKRYTE_DECYZJE = new Set(["nie_dotyczy", "ustawia_silnik"]);
const ETYKIETY_DECYZJI = {
  ustawic: ["info", "Do ustawienia"], domyslna: ["neutralna", "Domyślna"], nie_dotyczy: ["neutralna", "Nie dotyczy"], zabronione: ["krytyczne", "Zabronione"],
  ustawia_silnik: ["neutralna", "Ustawia Code CLI"], do_decyzji: ["uwaga", "Do decyzji"],
};
const OCENY_RYZYKA = { niskie: "ok", srednie: "uwaga", wysokie: "krytyczne" };
const PRAWDA_TEKSTEM = new Set(["1", "true", "tak", "yes", "on"]);

const POZIOM_MIEJSCA = "miejsce";
const POZIOM_POLITYKI = "polityka";
const ETYKIETY_POZIOMOW = { miejsce: "ustawienia miejsca", polityka: "zasada nadrzędna miejsca", oba: "w obu (do poprawy)" };
/* Pozycje, których treść ma docelowo własne okno edycji (MCP, instrukcje): przy nich stoi podpowiedź, gdzie je zmieniać; pole zostaje edytowalne. Klucz: plik|ścieżka. */
const EDYTORY_ZASOBOW = {
  "narzedzia.json|mcp": "serwerów MCP", "narzedzia.json|programy": "serwerów MCP i programów", "instrukcja.json|podstawa": "instrukcji miejsca", "instrukcja.json|bloki": "instrukcji miejsca",
};

const stanCodeCli = { miejsce: null, baza: null, zmiany: new Map(), poziomy: new Map(), surowe: new Map(), numery: new Map(), zwiniete: new Set(), ukryte: true, podglad: null, trwaPodglad: false, bladPodgladu: null, wygasaO: 0 };

function wyczyscZmiany() {
  stanCodeCli.zmiany.clear();
  stanCodeCli.poziomy.clear();
  stanCodeCli.surowe.clear();
  for (const id of stanCodeCli.numery.keys()) stanCodeCli.numery.set(id, stanCodeCli.numery.get(id) + 1);
  Object.assign(stanCodeCli, { podglad: null, trwaPodglad: false, bladPodgladu: null });
}

function przygotujStanCodeCli(dane) {
  if (stanCodeCli.miejsce === dane.id && stanCodeCli.baza === dane.wersja) return;
  if (stanCodeCli.miejsce !== dane.id) stanCodeCli.zwiniete.clear();
  wyczyscZmiany();
  Object.assign(stanCodeCli, { miejsce: dane.id, baza: dane.wersja });
}

function rowne(a, b) {
  return JSON.stringify(a ?? null) === JSON.stringify(b ?? null);
}

/* Katalog Code CLI z zaplecza (`config_katalog.opis_code_cli`): `{dostepny, powod, grupy: [{grupa, tytul, liczba}], pola: [...]}`; przyjmuje też listę pozycji
   albo `{pozycje}`. Pozycje z odpowiedzi miejsca (`dane.code_cli`, lista z `wartosc` i `start` dla rodzaju miejsca) mają pierwszeństwo. */
function katalogCodeCli(katalog, dane) {
  const s = katalog && katalog.code_cli;
  const zMiejsca = Array.isArray(dane.code_cli);
  const pozycje = zMiejsca ? dane.code_cli : Array.isArray(s) ? s : tablica(s && (s.pola || s.pozycje));
  const tytuly = {};
  const grupy = s && !Array.isArray(s) ? s.grupy : null;
  // Tytuł tylko tam, gdzie zaplecze go podało; grupa bez tytułu dostaje czytelną nazwę z identyfikatora (`tytulGrupy`).
  if (Array.isArray(grupy)) for (const g of grupy) if (g && (g.id || g.grupa) && (g.tytul || g.etykieta)) tytuly[g.id || g.grupa] = g.tytul || g.etykieta;
  if (grupy && !Array.isArray(grupy) && typeof grupy === "object") Object.assign(tytuly, grupy);
  const niedostepny = s && !Array.isArray(s) && s.dostepny === false ? s.powod || "Katalog Code CLI jest niedostępny." : null;
  return { jest: !!s || zMiejsca, niedostepny, zMiejsca, pozycje: pozycje.filter((p) => p && typeof p.id === "string"), tytuly };
}

function tytulGrupy(id, tytuly) {
  if (tytuly[id]) return tytuly[id];
  const t = String(id || "inne").replace(/[-_]+/g, " ").trim();
  return t.charAt(0).toUpperCase() + t.slice(1);
}

/* Odczyt ścieżki z kropkami; klucz z kropką w nazwie (np. nazwa zmiennej) jest dopasowywany najdłuższym pasującym fragmentem. */
function odczytajSciezke(obiekt, sciezka) {
  const czesci = String(sciezka || "").split(".").filter((c) => c !== "");
  let biezacy = obiekt;
  let i = 0;
  while (i < czesci.length) {
    if (biezacy === null || typeof biezacy !== "object" || Array.isArray(biezacy)) return undefined;
    let znaleziony = false;
    for (let j = czesci.length; j > i; j -= 1) {
      const klucz = czesci.slice(i, j).join(".");
      if (Object.prototype.hasOwnProperty.call(biezacy, klucz)) {
        biezacy = biezacy[klucz];
        i = j;
        znaleziony = true;
        break;
      }
    }
    if (!znaleziony) return undefined;
  }
  return biezacy;
}

/* Ścieżka pozycji w `polityka.json`: `env.<NAZWA>` to zmienna (nazwa jest jednym kluczem), reszta to klucz ustawienia z kropkami. */
function wartoscWPolityce(p, dane) {
  const polityka = dane.pliki && dane.pliki["polityka.json"];
  if (!p.sciezka_polityki || !polityka || typeof polityka !== "object") return undefined;
  if (p.sciezka_polityki.startsWith("env.")) {
    const env = polityka.env;
    return env && typeof env === "object" && Object.prototype.hasOwnProperty.call(env, p.sciezka_polityki.slice(4)) ? env[p.sciezka_polityki.slice(4)] : undefined;
  }
  return odczytajSciezke(polityka, p.sciezka_polityki);
}

function wartoscPodstawowa(p, dane) {
  const tresc = dane.pliki[p.plik] || {};
  if (p.rodzaj === "narzedzie" && p.plik === "narzedzia.json") {
    const lista = odczytajSciezke(tresc, p.sciezka || "wbudowane");
    return Array.isArray(lista) ? lista.includes(p.nazwa) : null;
  }
  const w = odczytajSciezke(tresc, p.sciezka);
  return w === undefined ? null : w;
}

function wartoscBiezaca(p, dane) {
  const pliki = dane.pliki;
  if (pliki && typeof pliki === "object" && p.plik && p.plik !== "-") {
    const podstawowa = wartoscPodstawowa(p, dane);
    if (podstawowa !== null) return podstawowa;
    const zPolityki = wartoscWPolityce(p, dane);
    return zPolityki === undefined ? null : zPolityki;
  }
  return p.wartosc === undefined ? null : p.wartosc;
}

/* Poziom, na którym pozycja jest dziś ustawiona: z odpowiedzi zaplecza (`poziom`) albo z plików miejsca; pozycja bez poziomu polityki nie ma poziomu. */
function poziomBiezacy(p, dane, zMiejsca) {
  if (!p.sciezka_polityki) return null;
  if (zMiejsca && p.poziom) return p.poziom;
  if (!dane.pliki || typeof dane.pliki !== "object") return POZIOM_MIEJSCA;
  const wPolityce = wartoscWPolityce(p, dane) !== undefined;
  if (!wPolityce) return POZIOM_MIEJSCA;
  return wartoscPodstawowa(p, dane) !== null ? "oba" : POZIOM_POLITYKI;
}

/* Poziom po zapisie: wybrany przełącznikiem albo bieżący (pozycja „oba” zostaje na poziomie miejsca, bo zapis zostawia ją w jednym pliku). */
function poziomDocelowy(p, biezacy) {
  return stanCodeCli.poziomy.get(p.id) || (biezacy === POZIOM_POLITYKI ? POZIOM_POLITYKI : POZIOM_MIEJSCA);
}

function wartoscStartowa(p, dane) {
  const s = p.starty && typeof p.starty === "object" ? p.starty : p.start;
  if (s && typeof s === "object" && !Array.isArray(s) && ("wlasciciel" in s || "aplikacje" in s)) {
    const projekt = String(dane.id || "").split("/")[0];
    // Klucze wartości startowej w katalogu to „wlasciciel” i „aplikacje”; projekt sesji Danaco Official nazywa się „danaco-official”
    // (dawniej „wlasciciel”), reszta to projekty aplikacji.
    const w = s[projekt === "danaco-official" || projekt === "wlasciciel" ? "wlasciciel" : "aplikacje"];
    return w === undefined ? null : w;
  }
  return s === undefined ? null : s;
}

function powodBlokady(p, dane) {
  if (p.zabronione) return p.powod || "Tej pozycji nie wolno ustawiać.";
  if (p.wyliczana) return p.powod || "Tę wartość Code CLI tworzy z innego pola, więc ustawia się ją tam.";
  if (p.edytowalne === false || p.edytowalna === false) return p.powod || "Tej pozycji nie ustawia się w panelu.";
  if (!p.plik || p.plik === "-") return p.powod || "Ta pozycja nie ma miejsca w plikach tego miejsca.";
  if (dane.uklad === "dawny") return "To miejsce czeka na przeniesienie do nowego układu, więc na razie można je tylko oglądać.";
  if (!dane.pliki || typeof dane.pliki !== "object") return "Nie udało się odczytać plików tego miejsca, więc nie da się tu niczego zmienić.";
  return null;
}

function jakoLogiczna(w) {
  if (typeof w === "boolean") return w;
  if (w === null || w === undefined) return null;
  return PRAWDA_TEKSTEM.has(String(w).trim().toLowerCase());
}

function tekstWartosci(p, w) {
  if (w === null || w === undefined) return "";
  if (p.typ === "json" && typeof w !== "string") return JSON.stringify(w, null, 2);
  return typeof w === "string" ? w : JSON.stringify(w);
}

function pokazPozycje(p, w) {
  if (w === null || w === undefined) return "(nie ustawiono)";
  if (p.typ === "logiczny") return jakoLogiczna(w) ? "włączone" : "wyłączone";
  if (typeof w === "object") return JSON.stringify(w);
  return pokazWartosc(w);
}

function opcjeWyboru(p) {
  const opcje = tablica(p.opcje).length ? p.opcje : tablica(p.wartosci);
  return opcje.map((o) => (o && typeof o === "object" ? { wartosc: String(o.wartosc), etykieta: o.etykieta || String(o.wartosc) } : { wartosc: String(o), etykieta: String(o) }));
}

function bladWartosci(p, w) {
  if (w === null || w === undefined) return null;
  if (p.typ === "liczba") {
    const n = typeof w === "number" ? w : Number(String(w).trim());
    if (String(w).trim() === "" || !Number.isFinite(n)) return "Wpisz liczbę.";
    if (p.min !== undefined && p.min !== null && n < p.min) return "Najmniejsza dozwolona wartość to " + p.min + ".";
    if (p.max !== undefined && p.max !== null && n > p.max) return "Największa dozwolona wartość to " + p.max + ".";
  }
  let json = typeof w === "object" ? w : undefined;
  if (typeof w === "string") {
    try {
      json = JSON.parse(w);
    } catch (e) {
      if (p.typ === "json") return "Wpisana wartość ma błąd składni i nie da się jej odczytać (" + e.message + ").";
    }
  }
  for (const z of tablica(p.zakazane_wartosci)) {
    if (!z || typeof z !== "object") continue;
    if ("rowna" in z && String(w) === String(z.rowna)) return "Wartość zakazana: " + (z.opis || "katalog Code CLI jej nie dopuszcza.");
    if ("wzorzec_json_klucz" in z && json && typeof json === "object" && !Array.isArray(json) && z.wzorzec_json_klucz in json) return "Wartość zakazana: " + (z.opis || "niedozwolony klucz " + z.wzorzec_json_klucz + ".");
  }
  return null;
}

/* Wartość wysyłana do zaplecza: liczba jako liczba, JSON jako tekst (zaplecze go parsuje i sprawdza), reszta bez zmian. */
function wartoscDoWyslania(p, w) {
  if (w === null || w === undefined) return null;
  if (p.typ === "liczba") return typeof w === "number" ? w : Number(String(w).trim());
  if (p.typ === "logiczny") return jakoLogiczna(w);
  if (p.typ === "json") return typeof w === "string" ? w : JSON.stringify(w);
  return w;
}

function numer(id) {
  return stanCodeCli.numery.get(id) || 0;
}

function ustaw(p, biezaca, wartosc, surowa) {
  if (surowa === undefined) {
    stanCodeCli.surowe.delete(p.id);
    stanCodeCli.numery.set(p.id, numer(p.id) + 1);
  } else {
    stanCodeCli.surowe.set(p.id, surowa);
  }
  const bezZmiany = surowa === undefined ? rowne(wartoscDoWyslania(p, wartosc), wartoscDoWyslania(p, biezaca)) : surowa === tekstWartosci(p, biezaca);
  if (bezZmiany) stanCodeCli.zmiany.delete(p.id);
  else stanCodeCli.zmiany.set(p.id, wartosc);
  stanCodeCli.podglad = null;
  stanCodeCli.bladPodgladu = null;
  odswiezWidok();
}

function maZmiane(id) {
  return stanCodeCli.zmiany.has(id) || stanCodeCli.poziomy.has(id);
}

/* Przełącznik poziomu: wybór równy bieżącemu poziomowi nie jest zmianą (pozycja „oba” zawsze wymaga wyboru, bo zapis zostawia ją w jednym pliku). */
function ustawPoziom(p, biezacy, docelowy) {
  if (docelowy === biezacy) stanCodeCli.poziomy.delete(p.id);
  else stanCodeCli.poziomy.set(p.id, docelowy);
  stanCodeCli.podglad = null;
  stanCodeCli.bladPodgladu = null;
  odswiezWidok();
}

function idPozycji(p) {
  return "config-code-cli-" + p.id.replace(/[^a-z0-9]+/gi, "-");
}

/* Nazwy wybrane w pozycji z listą wyboru skilli: wartość z pliku to lista nazw; tekst JSON z listą też się liczy, reszta to brak wyboru. */
function nazwyWybrane(w) {
  if (Array.isArray(w)) return w.filter((n) => typeof n === "string");
  if (typeof w !== "string") return [];
  try {
    return nazwyWybrane(JSON.parse(w));
  } catch (e) {
    return [];
  }
}

/* Pozycje `skille` i `polecenia` (pole `lista_wyboru` z zaplecza): pola zaznaczenia z katalogu skilli zamiast surowego JSON; wybory spoza katalogu zostają widoczne do świadomego odznaczenia. */
function listaWyboru(p, w, biezaca, blokada, idOpisu) {
  const wybrane = nazwyWybrane(w);
  const opcje = tablica(p.opcje).concat(wybrane.filter((n) => !tablica(p.opcje).some((o) => o.wartosc === n)).map((n) => ({ wartosc: n, etykieta: n + " (spoza katalogu)" })));
  const przelacz = (nazwa, zaznaczona) => {
    const nowa = zaznaczona ? wybrane.concat(nazwa) : wybrane.filter((n) => n !== nazwa);
    ustaw(p, biezaca, !nowa.length && (biezaca === null || biezaca === undefined) ? null : nowa);
  };
  return h("fieldset", { klasa: "config-code-cli-wybor-skilli", id: idPozycji(p) + "-wartosc", klucz: "code-cli|wybor-skilli|" + p.id + "|" + numer(p.id), "aria-describedby": idOpisu },
    h("legend", { klasa: "tylko-czytnik" }, "Wartość: " + p.nazwa),
    h("div", { klasa: "config-code-cli-opcje-skilli" }, opcje.map((o) => h("label", { klasa: "config-code-cli-opcja-skilla", klucz: "code-cli|skill|" + p.id + "|" + o.wartosc, opis: o.opis || null },
      h("input", { type: "checkbox", checked: wybrane.includes(o.wartosc) ? true : null, disabled: blokada ? true : null, onchange: (e) => przelacz(o.wartosc, e.target.checked) }),
      h("span", null, o.etykieta || o.wartosc)))),
    h("p", { klasa: "przyciszone", klucz: "code-cli|wybrano|" + p.id }, "Wybrano: " + wybrane.length + " z " + opcje.length + "."));
}

function kontrolka(p, w, biezaca, blokada, idOpisu) {
  const id = idPozycji(p) + "-wartosc";
  const klucz = "code-cli|kontrolka|" + p.id + "|" + numer(p.id);
  const wspolne = { id, klucz, disabled: blokada ? true : null, "aria-describedby": idOpisu };
  if (p.lista_wyboru && tablica(p.opcje).length) return listaWyboru(p, w, biezaca, blokada, idOpisu);
  const etykieta = h("label", { klasa: "tylko-czytnik", for: id }, "Wartość: " + p.nazwa);
  if (p.typ === "logiczny") {
    const wl = jakoLogiczna(w);
    return h("label", { klasa: "config-code-cli-przelacznik", klucz: "code-cli|przelacznik|" + p.id, for: id },
      h("input", Object.assign({ type: "checkbox", rola: "switch", checked: wl ? true : null, onchange: (e) => ustaw(p, biezaca, e.target.checked) }, wspolne)),
      h("span", null, w === null || w === undefined ? "Nie ustawiono" : wl ? "Włączone" : "Wyłączone"));
  }
  if (p.typ === "wybor") {
    let opcje = opcjeWyboru(p);
    const tekst = w === null || w === undefined ? "" : String(w);
    if (tekst && !opcje.some((o) => o.wartosc === tekst)) opcje = opcje.concat({ wartosc: tekst, etykieta: tekst + " (spoza listy)" });
    return [etykieta, h("select", Object.assign({ klasa: "config-code-cli-lista", onchange: (e) => ustaw(p, biezaca, e.target.value === "" ? null : e.target.value) }, wspolne),
      h("option", { value: "", selected: tekst === "" ? true : null, klucz: "code-cli|op|" + p.id + "|" }, "(nie ustawiono)"),
      opcje.map((o) => h("option", { value: o.wartosc, selected: o.wartosc === tekst ? true : null, klucz: "code-cli|op|" + p.id + "|" + o.wartosc }, o.etykieta)))];
  }
  const surowa = stanCodeCli.surowe.has(p.id) ? stanCodeCli.surowe.get(p.id) : tekstWartosci(p, w);
  const zmiana = (e) => ustaw(p, biezaca, e.target.value, e.target.value);
  if (p.typ === "json" || p.wielowierszowy === true) {
    return [etykieta, h("textarea", Object.assign({ klasa: "config-code-cli-tekst-wielowierszowy", rows: p.typ === "json" ? "4" : "8", spellcheck: "false", wartosc: surowa, oninput: zmiana }, wspolne))];
  }
  return [etykieta, h("input", Object.assign({
    type: p.typ === "liczba" ? "number" : "text", klasa: "config-code-cli-pole", autocomplete: "off", spellcheck: "false", wartosc: surowa, oninput: zmiana,
    min: p.typ === "liczba" ? p.min ?? null : null, max: p.typ === "liczba" ? p.max ?? null : null, inputmode: p.typ === "liczba" ? "numeric" : null,
  }, wspolne))];
}

/* Wiersz poziomu pozycji, która ma odpowiednik w polityce zarządzanej miejsca: bieżący poziom, przełącznik „Na poziomie polityki” i podpowiedź. */
function poziomWidok(p, poziom, blokada) {
  const docelowy = poziomDocelowy(p, poziom);
  const idPrzelacznika = idPozycji(p) + "-poziom";
  return [
    h("span", { klasa: "config-code-cli-poziom" }, "Gdzie zapisane: ", h("strong", null, ETYKIETY_POZIOMOW[poziom] || poziom),
      docelowy !== (poziom === POZIOM_POLITYKI ? POZIOM_POLITYKI : POZIOM_MIEJSCA) || poziom === "oba" ? [" → ", h("strong", null, ETYKIETY_POZIOMOW[docelowy])] : null),
    h("label", { klasa: "config-code-cli-przelacznik", klucz: "code-cli|poziom|" + p.id, for: idPrzelacznika,
      opis: "Zasada nadrzędna miejsca obowiązuje przed ustawieniami użytkownika i aplikacji, więc nie da się jej tam przesłonić. Przełączenie przenosi pozycję między ustawieniami miejsca a zasadami nadrzędnymi w jednej zmianie." },
    h("input", { type: "checkbox", rola: "switch", id: idPrzelacznika, checked: docelowy === POZIOM_POLITYKI ? true : null, disabled: blokada ? true : null, "aria-label": "Jako zasada nadrzędna miejsca: " + p.nazwa,
      onchange: (e) => ustawPoziom(p, poziom === POZIOM_POLITYKI ? POZIOM_POLITYKI : poziom === "oba" ? null : POZIOM_MIEJSCA, e.target.checked ? POZIOM_POLITYKI : POZIOM_MIEJSCA) }),
    h("span", null, "Jako zasada nadrzędna miejsca")),
  ];
}

/* Pozycje bieżącej sekcji: identyfikator → grupa i ukrycie (do przejścia od pozycji wyliczanej do pola, przy którym się ją ustawia). */
const indeksPozycji = new Map();

function przejdzDoPozycji(id) {
  const cel = indeksPozycji.get(id);
  if (!cel) return;
  stanCodeCli.zwiniete.delete(cel.grupa);
  if (cel.ukryta) stanCodeCli.ukryte = true;
  odswiezWidok();
  setTimeout(() => {
    const el = document.getElementById(idPozycji({ id }));
    if (!el) return;
    el.scrollIntoView({ block: "center" });
    const kontrolka = el.querySelector("input, select, textarea");
    if (kontrolka) kontrolka.focus();
  }, 0);
}

function pozycjaWidok(x) {
  const { p, biezaca, start, blokada, poziom } = x;
  const idOpisu = idPozycji(p) + "-opis";
  const w = stanCodeCli.zmiany.has(p.id) ? stanCodeCli.zmiany.get(p.id) : biezaca;
  const zmieniona = maZmiane(p.id);
  const blad = stanCodeCli.zmiany.has(p.id) ? bladWartosci(p, w) : null;
  const decyzja = ETYKIETY_DECYZJI[p.decyzja];
  return h("li", { klasa: ["config-code-cli-pozycja", zmieniona && "config-code-cli-pozycja-zmieniona"], klucz: "code-cli|pozycja|" + p.id, id: idPozycji(p) },
    h("div", { klasa: "config-code-cli-naglowek-pozycji" },
      h("span", { klasa: "config-code-cli-nazwa" }, p.nazwa),
      decyzja ? plakietka(decyzja[0], decyzja[1], null) : null,
      zmieniona ? plakietka("info", "Zmieniona", "Zmiana czeka na podgląd i zapis.") : null,
      blokada ? plakietka("neutralna", "Zablokowana", null) : null),
    h("dl", { klasa: "config-code-cli-opis", id: idOpisu },
      h("div", null, h("dt", null, "Co to robi"), h("dd", null, p.co_robi || "Brak opisu.")),
      h("div", null, h("dt", null, "Co polecam"), h("dd", null, p.polecam || "Brak zalecenia.")),
      h("div", null, h("dt", null, "Dlaczego"), h("dd", null, p.dlaczego || "Brak uzasadnienia."))),
    h("p", { klasa: "config-code-cli-wartosci" },
      h("span", null, "Bieżąca: ", h("strong", null, pokazPozycje(p, biezaca))),
      h("span", null, "Startowa: ", h("strong", null, pokazPozycje(p, start))),
      h("span", { klasa: "config-code-cli-techniczna" }, p.id)),
    poziom ? h("p", { klasa: "config-code-cli-poziomy", klucz: "code-cli|poziomy|" + p.id }, poziomWidok(p, poziom, blokada)) : null,
    blokada ? h("p", { klasa: "config-code-cli-powod" }, blokada) : null,
    blokada && p.zrodlo_id && indeksPozycji.has(p.zrodlo_id) ? h("p", { klasa: "config-code-cli-zrodlo", klucz: "code-cli|zrodlo|" + p.id }, h("button", {
      type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "code-cli|zrodlo-przycisk|" + p.id, etykieta: "Przejdź do pola: " + p.zrodlo_nazwa,
      opis: "Przewija do pola, przy którym ustawia się tę wartość.", onclick: () => przejdzDoPozycji(p.zrodlo_id),
    }, "Przejdź do pola „" + p.zrodlo_nazwa + "”")) : null,
    EDYTORY_ZASOBOW[p.plik + "|" + p.sciezka] ? h("p", { klasa: "config-code-cli-podpowiedz", klucz: "code-cli|edytor|" + p.id },
      "Tę wartość można też zmienić w oknie edycji " + EDYTORY_ZASOBOW[p.plik + "|" + p.sciezka] + " w zakładce Danaco Config.") : null,
    p.start_uwaga ? h("p", { klasa: "config-code-cli-powod" }, p.start_uwaga) : null,
    h("div", { klasa: "config-code-cli-sterowanie" },
      kontrolka(p, w, biezaca, blokada, idOpisu),
      h("button", {
        type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "code-cli|start|" + p.id, disabled: blokada || rowne(wartoscDoWyslania(p, w), wartoscDoWyslania(p, start)) ? true : null,
        etykieta: "Wartość startowa: " + p.nazwa, opis: "Ustawia wartość startową z katalogu Code CLI dla tego rodzaju miejsca (brak wartości oznacza usunięcie klucza).", onclick: () => ustaw(p, biezaca, start),
      }, "Wartość startowa"),
      h("button", {
        type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "code-cli|usun|" + p.id, disabled: blokada || w === null || w === undefined ? true : null,
        etykieta: "Usuń: " + p.nazwa, opis: "Usuwa klucz z pliku miejsca; Code CLI użyje wtedy swojej wartości domyślnej.", onclick: () => ustaw(p, biezaca, null),
      }, "Usuń")),
    blad ? h("p", { klasa: "config-code-cli-blad", rola: "alert" }, blad) : null);
}

function ukrytaDomyslnie(p) {
  return p.ukryta_domyslnie === true || UKRYTE_DECYZJE.has(p.decyzja);
}

function pasuje(x, wzorzec, f) {
  const { p } = x;
  if (!stanCodeCli.ukryte && ukrytaDomyslnie(p) && !maZmiane(p.id)) return false;
  if (f.grupa === "do-decyzji" && p.decyzja !== "do_decyzji") return false;
  if (f.grupa === "zmienione" && !maZmiane(p.id) && rowne(wartoscDoWyslania(p, x.biezaca), wartoscDoWyslania(p, x.start))) return false;
  if (!wzorzec) return true;
  return [p.nazwa, p.id, p.co_robi, p.polecam, p.dlaczego].some((t) => pasujeDoTekstu(t, wzorzec));
}

function grupaWidok(g, tytuly, rozwiniete) {
  const klucz = "config-code-cli-grupa|" + g.id;
  // Grupy są domyślnie rozwinięte: właściciel widzi od razu wszystkie pozycje miejsca; zwinięcie grupy zapamiętuje stan.
  const otwarta = rozwiniete || !stanCodeCli.zwiniete.has(g.id);
  const zmienione = g.pozycje.filter((x) => maZmiane(x.p.id)).length;
  return h("details", {
    klasa: "config-code-cli-grupa", klucz, open: otwarta ? true : null,
    ontoggle: (e) => {
      if (rozwiniete) return;
      const teraz = e.currentTarget.open;
      if (teraz === !stanCodeCli.zwiniete.has(g.id)) return;
      if (teraz) stanCodeCli.zwiniete.delete(g.id); else stanCodeCli.zwiniete.add(g.id);
      odswiezWidok();
    },
  },
  h("summary", { klasa: "config-code-cli-tytul-grupy" }, h("span", null, tytulGrupy(g.id, tytuly)), h("span", { klasa: "config-code-cli-licznik" }, ilosc(g.pozycje.length, "pozycja", "pozycje", "pozycji")),
    zmienione ? plakietka("info", ilosc(zmienione, "zmiana", "zmiany", "zmian"), null) : null),
  otwarta ? h("ul", { klasa: "config-code-cli-lista-pozycji" }, g.pozycje.map(pozycjaWidok)) : null);
}

function zmianyDoWyslania(pozycje) {
  const wynik = {};
  for (const x of pozycje) if (stanCodeCli.zmiany.has(x.p.id)) wynik[PRZEDROSTEK_POLA + x.p.id] = wartoscDoWyslania(x.p, stanCodeCli.zmiany.get(x.p.id));
  return wynik;
}

/* Poziomy wysyłane do zaplecza: tylko pozycje, którym przełącznik zmienił poziom; pozycja bez nowej wartości jest przenoszona z bieżącą. */
function poziomyDoWyslania(pozycje) {
  const wynik = {};
  for (const x of pozycje) if (stanCodeCli.poziomy.has(x.p.id)) wynik[PRZEDROSTEK_POLA + x.p.id] = stanCodeCli.poziomy.get(x.p.id);
  return wynik;
}

async function podgladZmianCodeCli(dane, pola, poziomy) {
  Object.assign(stanCodeCli, { trwaPodglad: true, bladPodgladu: null, podglad: null });
  odswiezWidok();
  const odp = await przygotujPodglad(Object.assign({ miejsce: dane.id, pola, tresc: {}, autor: "wlasciciel", baza: dane.wersja }, Object.keys(poziomy).length ? { poziomy } : {}));
  stanCodeCli.trwaPodglad = false;
  if (odp.ok) {
    stanCodeCli.podglad = odp.dane;
    stanCodeCli.wygasaO = Date.now() + (odp.dane.wygasa_s || 1800) * 1000;
  } else {
    stanCodeCli.bladPodgladu = odp;
  }
  odswiezWidok();
}

function blokPodgladuCodeCli(podglad, serwerZapisu) {
  const pliki = plikiRoznicZlozonych(podglad.roznice_zlozone);
  const doUzupelnienia = tablica(podglad.do_uzupelnienia);
  const wygaslo = stanCodeCli.wygasaO && Date.now() > stanCodeCli.wygasaO;
  const ryzyko = podglad.ryzyko || {};
  return h("div", { klasa: "config-code-cli-podglad", klucz: "code-cli|podglad", id: "config-code-cli-podglad" },
    h("h3", { klasa: "k-etykieta" }, "Podgląd zmiany"),
    h("p", { klasa: "config-code-cli-ryzyko" }, plakietka(OCENY_RYZYKA[ryzyko.poziom] || "uwaga", "Ryzyko: " + (ETYKIETY_RYZYKA[ryzyko.poziom] || "nieznane"), null), " ", ryzyko.powod || ""),
    h("ul", { klasa: "config-code-cli-roznice" }, tablica(podglad.roznice_pol).map((r) => h("li", { klucz: "code-cli|roznica|" + r.pole },
      h("strong", null, r.etykieta || r.pole), ": ", pokazWartosc(r.bylo), r.poziom_bylo && r.poziom_bylo !== r.poziom_jest ? " (poziom: " + (ETYKIETY_POZIOMOW[r.poziom_bylo] || r.poziom_bylo) + ")" : "",
      " → ", pokazWartosc(r.jest), r.poziom_jest && r.poziom_bylo !== r.poziom_jest ? " (poziom: " + (ETYKIETY_POZIOMOW[r.poziom_jest] || r.poziom_jest) + ")" : ""))),
    doUzupelnienia.length ? komunikat("uwaga", "Do uzupełnienia przed uruchomieniem miejsca: " + doUzupelnienia.join(", ") + ".", null) : null,
    pliki.map((pl, i) => rozwijanyBlok("config-code-cli-roznica|" + pl.plik, [pl.plik, plakietka(pl.rodzaj === "zmieniony" ? "info" : "neutralna", pl.rodzaj, null)],
      widokRoznic({ klucz: "code-cli-" + pl.plik, etykieta: "Różnice w pliku " + pl.plik, wiersze: pl.wiersze }), i === 0)),
    wygaslo ? komunikat("uwaga", "Podgląd wygasł po 30 minutach. Przygotuj go jeszcze raz.", null) : h("p", { klasa: "k-maly" }, "Podgląd jest ważny 30 minut. Zapis wymaga potwierdzenia w oknie."),
    h("div", { klasa: "config-code-cli-przyciski" }, h("button", {
      type: "button", klasa: "przycisk okno-przycisk", klucz: "code-cli|zapisz", disabled: wygaslo || !serwerZapisu ? true : null,
      opis: "Otwiera okno potwierdzenia zapisu. Zmiana zostanie zatwierdzona w historii konfiguracji i złożona z próbą Code CLI.",
      onclick: () => otworzOknoAkcji(Object.assign(kontekstZapisu(serwerZapisu, podglad), { poSukcesie: () => { wyczyscZmiany(); uniewaznijDaneConfig(); } })),
    }, "Zapisz zmianę…")));
}

function pasekDzialan(dane, pozycje, serwerZapisu) {
  const liczba = new Set([...stanCodeCli.zmiany.keys(), ...stanCodeCli.poziomy.keys()]).size;
  const bledne = pozycje.filter((x) => stanCodeCli.zmiany.has(x.p.id) && bladWartosci(x.p, stanCodeCli.zmiany.get(x.p.id))).length;
  const mozna = liczba > 0 && bledne === 0 && !stanCodeCli.trwaPodglad;
  return [h("div", { klasa: "config-code-cli-dzialania", klucz: "code-cli|dzialania" },
    h("p", { klasa: "config-code-cli-stan-zmian", "aria-live": "polite" }, liczba ? "Zmiany Code CLI do sprawdzenia: " + liczba + "." + (bledne ? " Popraw " + ilosc(bledne, "pozycję", "pozycje", "pozycji") + " z błędem." : "") : "Brak zmian w pozycjach Code CLI."),
    h("div", { klasa: "config-code-cli-przyciski" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk", klucz: "code-cli|podglad-przycisk", disabled: mozna ? null : true, opis: "Sprawdza zmiany z katalogiem i składa konfigurację na próbę, niczego nie zapisując.", onclick: () => podgladZmianCodeCli(dane, zmianyDoWyslania(pozycje), poziomyDoWyslania(pozycje)) },
        stanCodeCli.trwaPodglad ? "Przygotowuję podgląd…" : "Podgląd zmian"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", klucz: "code-cli|odrzuc", disabled: liczba ? null : true, opis: "Odrzuca wszystkie niezapisane zmiany pozycji Code CLI.", onclick: () => { wyczyscZmiany(); odswiezWidok(); } }, "Odrzuć zmiany")),
    stanCodeCli.trwaPodglad ? ladowanie("Sprawdzam zmianę i składam konfigurację na próbę…", "config-code-cli|ladowanie") : null,
    stanCodeCli.bladPodgladu ? komunikat("krytyczne", stanCodeCli.bladPodgladu.blad, null) : null),
  stanCodeCli.podglad ? blokPodgladuCodeCli(stanCodeCli.podglad, serwerZapisu) : null];
}

/* Sekcja „Code CLI” ekranu miejsca. `dane` — odpowiedź `GET /api/danaco-config/miejsce` (`id`, `wersja`, `pliki`, `uklad`), `katalog` — odpowiedź katalogu opcji (klucz `code_cli`). */
export function sekcjaCodeCli(dane, katalog, serwerZapisu) {
  const kat = katalogCodeCli(katalog, dane);
  const podstawa = { klucz: "config-code-cli", tytul: "Code CLI", klasaTytulu: "k-tytul-karty", podtytul: "Każda pozycja konfiguracji Code CLI dla tego miejsca: prosty opis, wartość bieżąca i startowa. Zmiany przechodzą przez podgląd i okno potwierdzenia." };
  if (!kat.jest) return blok(podstawa, komunikat("info", "Zaplecze nie podaje jeszcze katalogu Code CLI.", null));
  if (kat.niedostepny && !kat.pozycje.length) return blok(podstawa, komunikat("uwaga", kat.niedostepny, null));
  przygotujStanCodeCli(dane);
  const pozycje = kat.pozycje.map((p) => ({
    p, biezaca: kat.zMiejsca && "wartosc" in p ? p.wartosc : wartoscBiezaca(p, dane), start: kat.zMiejsca && "start" in p ? p.start : wartoscStartowa(p, dane), blokada: powodBlokady(p, dane),
    poziom: poziomBiezacy(p, dane, kat.zMiejsca),
  }));
  indeksPozycji.clear();
  for (const x of pozycje) indeksPozycji.set(x.p.id, { grupa: x.p.grupa || "inne", ukryta: ukrytaDomyslnie(x.p) });
  const f = filtrListy(KLUCZ_FILTRA);
  const wzorzec = (f.tekst || "").trim();
  const widoczne = pozycje.filter((x) => pasuje(x, wzorzec, f));
  const ukrytych = pozycje.filter((x) => ukrytaDomyslnie(x.p)).length;
  const rozwiniete = !!wzorzec || f.grupa !== "wszystkie";
  // Bez limitu wyników: pokazane są wszystkie pasujące pozycje (katalog ma ponad 1000 pozycji na miejsce).
  const pokazane = widoczne;
  const grupy = new Map();
  for (const x of pokazane) {
    const g = x.p.grupa || "inne";
    if (!grupy.has(g)) grupy.set(g, { id: g, pozycje: [] });
    grupy.get(g).pozycje.push(x);
  }
  const zmienionych = pozycje.filter((x) => maZmiane(x.p.id) || !rowne(wartoscDoWyslania(x.p, x.biezaca), wartoscDoWyslania(x.p, x.start))).length;
  const doDecyzji = pozycje.filter((x) => x.p.decyzja === "do_decyzji").length;
  const zablokowanych = pozycje.filter((x) => x.blokada).length;
  return blok(podstawa,
    dane.uklad === "dawny" ? komunikat("uwaga", "Miejsce czeka na przeniesienie do nowego układu; pozycje Code CLI są tylko do odczytu.", null) : null,
    h("div", { klasa: "config-code-cli-filtry", klucz: "code-cli|filtry" },
      filtry({
        klucz: KLUCZ_FILTRA, etykieta: "Pozycje Code CLI", listy: [], szukaj: "Szukaj pozycji Code CLI",
        grupy: [
          { wartosc: "wszystkie", tekst: "Wszystkie", liczba: pozycje.length, opis: "Wszystkie pozycje katalogu Code CLI." },
          { wartosc: "zmienione", tekst: "Zmienione", liczba: zmienionych, opis: "Pozycje z niezapisaną zmianą albo z wartością inną niż startowa." },
          { wartosc: "do-decyzji", tekst: "Do decyzji", liczba: doDecyzji, opis: "Pozycje, o których decyzję podejmuje właściciel." },
        ],
      }),
      h("label", { klasa: "config-code-cli-przelacznik", klucz: "code-cli|ukryte", for: "config-code-cli-ukryte" },
        h("input", { type: "checkbox", rola: "switch", id: "config-code-cli-ukryte", checked: stanCodeCli.ukryte ? true : null, onchange: (e) => { stanCodeCli.ukryte = e.target.checked; odswiezWidok(); } }),
        h("span", null, "Pokaż ukryte (" + ukrytych + ")"))),
    h("p", { klasa: "config-code-cli-podsumowanie", klucz: "code-cli|podsumowanie", "aria-live": "polite" },
      "Pozycji Code CLI w tym miejscu: " + pozycje.length + ((dane.pola || {}).konto ? " (konto " + dane.pola.konto + ")" : "") + ". "
        + (widoczne.length ? "Pasujące pozycje: " + widoczne.length + "." : "Żadna pozycja nie pasuje do filtra.")
        + " Można tu ustawić " + (pozycje.length - zablokowanych) + ", a " + zablokowanych + " ma blokadę z podanym powodem."),
    h("div", { klasa: "config-code-cli-grupy", klucz: "code-cli|grupy" }, [...grupy.values()].map((g) => grupaWidok(g, kat.tytuly, rozwiniete))),
    pasekDzialan(dane, pozycje, serwerZapisu));
}
