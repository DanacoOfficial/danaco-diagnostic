import { h } from "../../wspolne/drzewo-dom.js";
import { ilosc, tablica } from "../../wspolne/formatowanie.js";
import { pokazWartosc } from "../../wspolne/config-model.js";
import { plikiRoznicZlozonych } from "../../wspolne/roznice-model.js";
import { przygotujPodglad, uniewaznijDaneConfig } from "../../wspolne/config-dane.js";
import { kontekstZapisu } from "../../wspolne/config-akcje.js";
import { ladowanie, plakietkaRyzyka } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { filtrListy, filtry, pasujeDoTekstu } from "../filtry/filtry.js";
import { komunikat } from "../komunikat/komunikat.js";
import { zarejestrujBlokadePrzeladowania } from "../nowa-wersja/nowa-wersja.js";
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
const PRAWDA_TEKSTEM = new Set(["1", "true", "tak", "yes", "on"]);

const POZIOM_MIEJSCA = "miejsce";
const POZIOM_POLITYKI = "polityka";
const ETYKIETY_POZIOMOW = { miejsce: "ustawienia miejsca", polityka: "zasada nadrzędna miejsca", oba: "w obu (do poprawy)" };
/* Pozycje, których treść ma docelowo własne okno edycji (MCP, instrukcje): przy nich stoi podpowiedź, gdzie je zmieniać; pole zostaje edytowalne. Klucz: plik|ścieżka. */
const EDYTORY_ZASOBOW = {
  "narzedzia.json|mcp": "narzędzi Danaco", "narzedzia.json|programy": "narzędzi Danaco i programów", "instrukcja.json|podstawa": "instrukcji miejsca", "instrukcja.json|bloki": "instrukcji miejsca",
};

const stanCodeCli = {
  miejsce: null, baza: null, zmiany: new Map(), poziomy: new Map(), surowe: new Map(), numery: new Map(), menu: null, ukryte: false, podglad: null, trwaPodglad: false, bladPodgladu: null, wygasaO: 0,
  starySzkic: null, informacjaSzkicu: null,
};

/* Niezapisane zmiany pozycji Code CLI (szkic wraca po przeładowaniu, ale lepiej nie przerywać edycji) wstrzymują samoczynne przeładowanie. */
zarejestrujBlokadePrzeladowania(() => stanCodeCli.zmiany.size > 0 || stanCodeCli.poziomy.size > 0);

function wyczyscZmiany() {
  stanCodeCli.zmiany.clear();
  stanCodeCli.poziomy.clear();
  stanCodeCli.surowe.clear();
  for (const id of stanCodeCli.numery.keys()) stanCodeCli.numery.set(id, stanCodeCli.numery.get(id) + 1);
  Object.assign(stanCodeCli, { podglad: null, trwaPodglad: false, bladPodgladu: null });
  zapiszSzkicCodeCli();
}

/* Szkic niezapisanych zmian przeżywa odświeżenie strony i restart panelu (localStorage, osobno dla miejsca i wersji). Szkic zapisany dla innej wersji miejsca nie wraca
   do formularza sam (miejsce mogło się zmienić), ale też nie ginie po cichu: czeka pod kluczem z wersją, a właściciel wybiera „Pokaż szkic” albo „Odrzuć szkic”. */
const KLUCZ_SZKICU = "config-szkic|";
const KLUCZ_SZKICU_Z_WERSJA = "config-szkic-wersja|";
function kluczSzkicuCodeCli() { return KLUCZ_SZKICU + stanCodeCli.miejsce; }
function kluczSzkicuZWersja(baza) { return KLUCZ_SZKICU_Z_WERSJA + stanCodeCli.miejsce + "|" + baza; }
function zapiszSzkicCodeCli() {
  if (!stanCodeCli.miejsce) return;
  try {
    if (!stanCodeCli.zmiany.size && !stanCodeCli.poziomy.size) localStorage.removeItem(kluczSzkicuCodeCli());
    else localStorage.setItem(kluczSzkicuCodeCli(), JSON.stringify({ baza: stanCodeCli.baza, zmiany: [...stanCodeCli.zmiany], poziomy: [...stanCodeCli.poziomy] }));
  } catch (_) { /* brak miejsca lub zablokowany magazyn: szkic tylko w pamięci */ }
}

/* Szkic miejsca z poprzedniej wersji (klucze `config-szkic-wersja|<miejsce>|<wersja>`): najnowszy z zapisanych; uszkodzone wpisy są pomijane. */
function znajdzStarySzkic() {
  const prefiks = KLUCZ_SZKICU_Z_WERSJA + stanCodeCli.miejsce + "|";
  let najnowszy = null;
  try {
    for (let i = 0; i < localStorage.length; i += 1) {
      const klucz = localStorage.key(i);
      if (!klucz || !klucz.startsWith(prefiks)) continue;
      try {
        const s = JSON.parse(localStorage.getItem(klucz) || "null");
        if (s && (!najnowszy || (s.zapisano || 0) > najnowszy.zapisano)) najnowszy = { klucz, zapisano: s.zapisano || 0, zmiany: tablica(s.zmiany), poziomy: tablica(s.poziomy) };
      } catch (_) { /* uszkodzony wpis pomijamy */ }
    }
  } catch (_) { /* magazyn niedostępny */ }
  return najnowszy && (najnowszy.zmiany.length || najnowszy.poziomy.length) ? najnowszy : null;
}

function wczytajSzkicCodeCli() {
  stanCodeCli.starySzkic = null;
  try {
    const klucz = kluczSzkicuCodeCli();
    const s = JSON.parse(localStorage.getItem(klucz) || "null");
    if (s && s.baza === stanCodeCli.baza) {
      for (const [k, v] of s.zmiany || []) stanCodeCli.zmiany.set(k, v);
      for (const [k, v] of s.poziomy || []) stanCodeCli.poziomy.set(k, v);
    } else if (s && (tablica(s.zmiany).length || tablica(s.poziomy).length)) {
      localStorage.setItem(kluczSzkicuZWersja(s.baza), JSON.stringify(Object.assign({}, s, { zapisano: Date.now() })));
      localStorage.removeItem(klucz);
    }
  } catch (_) { /* uszkodzony szkic pomijamy */ }
  stanCodeCli.starySzkic = znajdzStarySzkic();
}

function odrzucStarySzkic() {
  const s = stanCodeCli.starySzkic;
  try { if (s) localStorage.removeItem(s.klucz); } catch (_) { /* magazyn niedostępny: szkic znika tylko z widoku */ }
  Object.assign(stanCodeCli, { starySzkic: null, informacjaSzkicu: null });
  odswiezWidok();
}

/* „Pokaż szkic”: do formularza wracają tylko zmiany, które nadal mają sens w obecnej wersji miejsca — pozycja istnieje, nie jest zablokowana, jej wartość jest dziś inna
   niż w szkicu i nie została zmieniona w formularzu od tamtej pory. Reszta jest pomijana, a komunikat podaje, ile zmian wróciło. */
function pokazStarySzkic(wszystkie) {
  const s = stanCodeCli.starySzkic;
  if (!s) return;
  const wedlugId = new Map(wszystkie.map((x) => [x.p.id, x]));
  let przeniesione = 0;
  for (const [id, wartosc] of s.zmiany) {
    const x = wedlugId.get(id);
    if (!x || x.blokada || stanCodeCli.zmiany.has(id) || rowne(wartoscDoWyslania(x.p, wartosc), wartoscDoWyslania(x.p, x.biezaca))) continue;
    stanCodeCli.zmiany.set(id, wartosc);
    stanCodeCli.numery.set(id, numer(id) + 1);
    przeniesione += 1;
  }
  for (const [id, poziom] of s.poziomy) {
    const x = wedlugId.get(id);
    if (!x || x.blokada || !x.poziom || stanCodeCli.poziomy.has(id) || poziom === poziomWyjsciowy(x.poziom)) continue;
    stanCodeCli.poziomy.set(id, poziom);
    przeniesione += 1;
  }
  const lacznie = s.zmiany.length + s.poziomy.length;
  try { localStorage.removeItem(s.klucz); } catch (_) { /* magazyn niedostępny: szkic znika tylko z widoku */ }
  Object.assign(stanCodeCli, {
    starySzkic: null, podglad: null, bladPodgladu: null,
    informacjaSzkicu: przeniesione ? "Do formularza wróciło " + przeniesione + " z " + ilosc(lacznie, "zmiany", "zmian", "zmian") + " ze szkicu. Pozostałe już nie pasują do miejsca."
      : "Żadna ze zmian szkicu nie pasuje już do miejsca: ich wartości są takie same albo pozycji już nie ma.",
  });
  zapiszSzkicCodeCli();
  odswiezWidok();
}

function starySzkicWidok(wszystkie) {
  const s = stanCodeCli.starySzkic;
  if (!s) return stanCodeCli.informacjaSzkicu ? h("div", { klucz: "code-cli|informacja-szkicu" }, komunikat("info", stanCodeCli.informacjaSzkicu, null)) : null;
  const liczba = s.zmiany.length + s.poziomy.length;
  return h("div", { klucz: "code-cli|stary-szkic" }, komunikat("uwaga", "Szkic z poprzedniej wersji miejsca (" + ilosc(liczba, "zmiana", "zmiany", "zmian") + ") nie wrócił do formularza, bo miejsce zmieniło się od chwili jego zapisania. Możesz go pokazać albo odrzucić.",
    h("div", { klasa: "config-code-cli-przyciski config-code-cli-stary-szkic" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-maly", klucz: "code-cli|stary-szkic-pokaz", opis: "Przenosi do formularza te zmiany ze szkicu, które nadal pasują do miejsca. Niczego nie zapisuje.", onclick: () => pokazStarySzkic(wszystkie) }, "Pokaż szkic"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "code-cli|stary-szkic-odrzuc", opis: "Usuwa szkic z poprzedniej wersji miejsca.", onclick: odrzucStarySzkic }, "Odrzuć szkic"))));
}

/* Rodzaj kontrolki pozycji JSON (logiczny, tekst, lista) ustala wartość z pliku danego miejsca (`prostyRodzaj`), więc po zmianie miejsca albo jego wersji pamięć rodzajów zaczyna od nowa. */
const PROSTE_JSON = new Map();

function przygotujStanCodeCli(dane) {
  if (stanCodeCli.miejsce === dane.id && stanCodeCli.baza === dane.wersja) return;
  if (stanCodeCli.miejsce !== dane.id) stanCodeCli.menu = null;
  PROSTE_JSON.clear();
  stanCodeCli.miejsce = null;
  stanCodeCli.informacjaSzkicu = null;
  wyczyscZmiany();
  Object.assign(stanCodeCli, { miejsce: dane.id, baza: dane.wersja });
  wczytajSzkicCodeCli();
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
  // Tematy katalogu (`tematy: [{id, tytul}]`): tytuł i miejsce w menu; pozycja z polem `temat` trafia do tematu, bez niego — do swojej grupy.
  const kolejnosc = new Map();
  for (const t of tablica(s && !Array.isArray(s) ? s.tematy : null)) {
    if (!t || typeof t.id !== "string" || kolejnosc.has(t.id)) continue;
    kolejnosc.set(t.id, kolejnosc.size);
    if (t.tytul) tytuly[t.id] = t.tytul;
  }
  const niedostepny = s && !Array.isArray(s) && s.dostepny === false ? "Katalog ustawień Code CLI jest niedostępny" + (s.powod ? ": " + s.powod : ".") : null;
  return { jest: !!s || zMiejsca, niedostepny, zMiejsca, pozycje: pozycje.filter((p) => p && typeof p.id === "string"), tytuly, kolejnosc };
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

/* Poziom, od którego liczy się zmiana przełącznika: pozycja „oba” nie ma poziomu wyjściowego, bo zapis zostawia ją w jednym pliku. */
function poziomWyjsciowy(poziom) {
  return poziom === POZIOM_POLITYKI ? POZIOM_POLITYKI : poziom === "oba" ? null : POZIOM_MIEJSCA;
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

const LISTY_UPRAWNIEN = ["allow", "deny", "ask"];

/* Reguły mcp__… wpisane w permissions (cały obiekt) albo w permissions.allow / .deny / .ask. */
function regulyMcpWUprawnieniach(p, json) {
  let listy = [];
  if (p.id === "ustawienie:permissions" && json && typeof json === "object" && !Array.isArray(json)) listy = LISTY_UPRAWNIEN.map((k) => json[k]);
  else if (LISTY_UPRAWNIEN.some((k) => p.id === "ustawienie:permissions." + k)) listy = [json];
  return listy.filter(Array.isArray).flat().filter((r) => typeof r === "string" && r.startsWith("mcp__"));
}

function bladWartosci(p, w) {
  if (w === null || w === undefined) return null;
  if (prostyRodzaj(p) === "tekst" || prostyRodzaj(p) === "logiczny") return null;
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
      if (p.typ === "json" && zwyklyTekst(w)) json = w.trim();
      else if (p.typ === "json") return "Wpisana wartość ma błąd składni i nie da się jej odczytać (" + e.message + "). Zwykły tekst wpisz bez nawiasów i cudzysłowów, listę jako [\"a\", \"b\"].";
    }
  }
  // Reguły serwerów MCP (mcp__…) składanie wylicza samo z listy narzędzi miejsca i odrzuca je w ustawieniach, więc błąd widać od razu, nie przy zapisie.
  const regulyMcp = regulyMcpWUprawnieniach(p, json);
  if (regulyMcp.length) return "Zgód na narzędzia Danaco (" + regulyMcp.slice(0, 3).join(", ") + (regulyMcp.length > 3 ? " i inne" : "") + ") nie wpisuje się tutaj: dopisują się same z listy w polu „Narzędzia Danaco” (narzedzia_mcp). Usuń reguły zaczynające się od mcp__.";
  for (const z of tablica(p.zakazane_wartosci)) {
    if (!z || typeof z !== "object") continue;
    if ("rowna" in z && String(w) === String(z.rowna)) return "Wartość zakazana: " + (z.opis || "katalog Code CLI jej nie dopuszcza.");
    if ("wzorzec_json_klucz" in z && json && typeof json === "object" && !Array.isArray(json) && z.wzorzec_json_klucz in json) return "Wartość zakazana: " + (z.opis || "niedozwolony klucz " + z.wzorzec_json_klucz + ".");
  }
  return null;
}

/* Zwykły tekst w polu JSON (np. nazwa miejsca bez cudzysłowów) przyjmujemy jako napis: bez nawiasów, cudzysłowów i przecinków. */
function zwyklyTekst(w) {
  const s = String(w).trim();
  return s !== "" && !/[\[\]{}",]/.test(s);
}

function jestJson(w) {
  try { JSON.parse(w); return true; } catch (e) { return false; }
}

/* Wartość wysyłana do zaplecza: liczba jako liczba, JSON jako tekst (zaplecze go parsuje i sprawdza), reszta bez zmian. */
function wartoscDoWyslania(p, w) {
  if (w === null || w === undefined) return null;
  if (p.typ === "liczba") return typeof w === "number" ? w : Number(String(w).trim());
  if (p.typ === "logiczny") return jakoLogiczna(w);
  if (p.typ === "json" && prostyRodzaj(p) && typeof w !== "string") return JSON.stringify(w);
  if (p.typ === "json" && prostyRodzaj(p) === "tekst") return JSON.stringify(w);
  if (p.typ === "json") return typeof w === "string" ? (zwyklyTekst(w) && !jestJson(w) ? JSON.stringify(w.trim()) : w) : JSON.stringify(w);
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
  zapiszSzkicCodeCli();
  if (stanCodeCli.bladPozycji && stanCodeCli.bladPozycji.id === p.id) stanCodeCli.bladPozycji = null;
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
  zapiszSzkicCodeCli();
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

/* Pola JSON z prostą wartością pokazujemy zwykłą kontrolką: tak/nie jako przełącznik, napis jako pole tekstowe, lista napisów jako
   „jedna pozycja w wierszu”. Rodzaj ustala bieżąca wartość z pliku; zapis zamienia ją z powrotem na JSON (wartoscDoWyslania). */
function prostyRodzaj(p, biezaca) {
  if (p.typ !== "json") return null;
  if (!PROSTE_JSON.has(p.id)) {
    if (arguments.length < 2) return null;
    const r = typeof biezaca === "boolean" ? "logiczny" : typeof biezaca === "string" ? "tekst"
      : Array.isArray(biezaca) && biezaca.every((x) => typeof x === "string") ? "lista" : null;
    PROSTE_JSON.set(p.id, r);
  }
  return PROSTE_JSON.get(p.id);
}

function kontrolka(p, w, biezaca, blokada, idOpisu) {
  const prosty = prostyRodzaj(p, biezaca);
  if (prosty === "logiczny" || prosty === "tekst") return kontrolka(Object.assign({}, p, { typ: prosty }), w, biezaca, blokada, idOpisu);
  if (prosty === "lista") {
    const idL = idPozycji(p) + "-wartosc";
    const tekst = stanCodeCli.surowe.has(p.id) ? stanCodeCli.surowe.get(p.id) : (Array.isArray(w) ? w.join("\n") : (w == null ? "" : String(w)));
    return [h("label", { klasa: "tylko-czytnik", for: idL }, "Wartość: " + p.nazwa),
      h("textarea", { id: idL, klucz: "code-cli|kontrolka|" + p.id + "|" + numer(p.id), klasa: "config-code-cli-tekst-wielowierszowy", rows: String(Math.min(12, Math.max(3, tekst.split("\n").length))),
        spellcheck: "false", wartosc: tekst, disabled: blokada ? true : null, "aria-describedby": idOpisu, oninput: (e) => ustaw(p, biezaca, e.target.value.split("\n").map((s) => s.trim()).filter(Boolean), e.target.value) }),
      h("span", { klasa: "k-maly" }, "Jedna pozycja w wierszu.")];
  }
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
      onchange: (e) => ustawPoziom(p, poziomWyjsciowy(poziom), e.target.checked ? POZIOM_POLITYKI : POZIOM_MIEJSCA) }),
    h("span", null, "Jako zasada nadrzędna miejsca")),
  ];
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

async function podgladZmianCodeCli(dane, pola, poziomy, pozycje = []) {
  Object.assign(stanCodeCli, { trwaPodglad: true, bladPodgladu: null, podglad: null, bladPozycji: null });
  odswiezWidok();
  const odp = await przygotujPodglad(Object.assign({ miejsce: dane.id, pola, tresc: {}, autor: "wlasciciel", baza: dane.wersja }, Object.keys(poziomy).length ? { poziomy } : {}));
  stanCodeCli.trwaPodglad = false;
  if (odp.ok) {
    stanCodeCli.podglad = odp.dane;
    stanCodeCli.wygasaO = Date.now() + (odp.dane.wygasa_s || 1800) * 1000;
  } else {
    stanCodeCli.bladPodgladu = odp;
    // Odmowa wskazuje plik i klucz: znajdujemy zmienioną pozycję, pokazujemy przy niej powód i przewijamy do niej.
    const tekst = String(odp.blad || "");
    const winna = pozycje.find((x) => stanCodeCli.zmiany.has(x.p.id) && x.p.plik && tekst.includes(String(x.p.plik).split("/").pop()) && tekst.includes("(" + x.p.sciezka + ")"))
      || pozycje.find((x) => stanCodeCli.zmiany.has(x.p.id) && x.p.sciezka && tekst.includes("(" + x.p.sciezka + ")"));
    stanCodeCli.bladPozycji = winna ? { id: winna.p.id, tekst: tekst.replace(/^.*Szczegóły:\s*/, "") } : null;
    if (winna) { odswiezWidok(); przejdzDoPozycji(winna.p.id); return; }
  }
  odswiezWidok();
  // Podgląd z przyciskiem zapisu pokazujemy od razu, bez szukania go na stronie.
  requestAnimationFrame(() => { const el = document.getElementById("config-code-cli-podglad"); if (el) { el.scrollIntoView({ behavior: "smooth", block: "center" }); const z = el.querySelector("button:not([disabled])"); if (z) z.focus({ preventScroll: true }); } });
}

function blokPodgladuCodeCli(podglad, serwerZapisu) {
  const pliki = plikiRoznicZlozonych(podglad.roznice_zlozone);
  const doUzupelnienia = tablica(podglad.do_uzupelnienia);
  const wygaslo = stanCodeCli.wygasaO && Date.now() > stanCodeCli.wygasaO;
  const ryzyko = podglad.ryzyko || {};
  return h("div", { klasa: "config-code-cli-podglad", klucz: "code-cli|podglad", id: "config-code-cli-podglad" },
    h("h3", { klasa: "k-etykieta" }, "Podgląd zmiany"),
    h("p", { klasa: "config-code-cli-ryzyko" }, plakietkaRyzyka({ poziom: ryzyko.poziom }), " ", ryzyko.powod || ""),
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
      h("button", { type: "button", klasa: "przycisk okno-przycisk", klucz: "code-cli|podglad-przycisk", disabled: mozna ? null : true, opis: "Sprawdza zmiany z katalogiem i składa konfigurację na próbę, niczego nie zapisując.", onclick: () => podgladZmianCodeCli(dane, zmianyDoWyslania(pozycje), poziomyDoWyslania(pozycje), pozycje) },
        stanCodeCli.trwaPodglad ? "Przygotowuję podgląd…" : "Podgląd zmian"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", klucz: "code-cli|odrzuc", disabled: liczba ? null : true, opis: "Odrzuca wszystkie niezapisane zmiany pozycji Code CLI.", onclick: () => { wyczyscZmiany(); odswiezWidok(); } }, "Odrzuć zmiany")),
    stanCodeCli.trwaPodglad ? ladowanie("Sprawdzam zmianę i składam konfigurację na próbę…", "config-code-cli|ladowanie") : null,
    stanCodeCli.bladPodgladu ? komunikat("krytyczne", stanCodeCli.bladPodgladu.blad, null) : null),
  stanCodeCli.podglad ? blokPodgladuCodeCli(stanCodeCli.podglad, serwerZapisu) : null];
}

/* Pozycje bieżącej sekcji: identyfikator → grupa i ukrycie (do przejścia od pozycji wyliczanej do pola, przy którym się ją ustawia). */
const indeksPozycji = new Map();

function przejdzDoPozycji(id) {
  const cel = indeksPozycji.get(id);
  if (!cel) return;
  stanCodeCli.menu = "grupa:" + cel.grupa;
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

/* ---------- Menu: stałe widoki i grupy katalogu; każda pozycja jest zwartym wierszem formularza z opisem dla nas i skutkiem wybranej wartości ---------- */
const MENU_STALE = [
  { id: "uwaga", tekst: "Wymaga uwagi", opis: "Pozycje do Twojej decyzji i pozycje, których obecna wartość różni się od zalecanej." },
  { id: "ustawione", tekst: "Ustawione w tym miejscu", opis: "Pozycje, które mają wartość w plikach tego miejsca albo w jego zasadzie nadrzędnej." },
  { id: "zmienione", tekst: "Niezapisane zmiany", opis: "Pozycje zmienione w panelu, które czekają na zapis." },
  { id: "wszystkie", tekst: "Wszystkie pozycje", opis: "Pełna lista pozycji Code CLI tego miejsca." },
];

function ustawiona(x) {
  const w = x.biezaca;
  return !(w === null || w === undefined || (x.p.rodzaj === "narzedzie" && w === false));
}

/* Brak wartości startowej w katalogu (`start` null) to brak zalecenia, a nie zalecenie usunięcia klucza: taka pozycja nie wymaga uwagi
   i nie bierze udziału w „Ustaw zalecane” (inaczej przycisk czyściłby skille, polecenia czy instrukcję miejsca). */
function maZalecana(start) {
  return start !== null && start !== undefined;
}

function rozniSieOdZalecanej(x) {
  return !x.blokada && x.p.decyzja === "ustawic" && maZalecana(x.start) && !rowne(wartoscDoWyslania(x.p, x.biezaca), wartoscDoWyslania(x.p, x.start));
}

function wymagaUwagi(x) {
  return !x.blokada && (x.p.decyzja === "do_decyzji" || rozniSieOdZalecanej(x));
}

function grupaPozycji(x) {
  return x.p.temat || x.p.grupa || "inne";
}

function wMenu(x, menu) {
  if (menu === "uwaga") return wymagaUwagi(x);
  if (menu === "ustawione") return ustawiona(x) || maZmiane(x.p.id);
  if (menu === "zmienione") return maZmiane(x.p.id);
  if (menu === "wszystkie") return true;
  return grupaPozycji(x) === String(menu).replace(/^grupa:/, "");
}

function ukrytaDomyslnie(p) {
  return p.ukryta_domyslnie === true || UKRYTE_DECYZJE.has(p.decyzja);
}

function widocznaPozycjaCodeCli(x) {
  return stanCodeCli.ukryte || !ukrytaDomyslnie(x.p) || maZmiane(x.p.id) || ustawiona(x);
}

function pasujeDoWzorca(x, wzorzec) {
  const p = x.p;
  return [p.nazwa, p.id, p.co_robi, p.polecam, p.dlaczego, p.dla_nas].some((t) => pasujeDoTekstu(t, wzorzec));
}

/* Skutek wybranej wartości z katalogu (`skutki`): przełącznik — `true`/`false`, wybór — klucz wartości, tekst i JSON — `ustawione`/`puste`. */
function skutekWartosci(p, w) {
  const s = p.skutki;
  if (!s || typeof s !== "object") return null;
  if (w === null || w === undefined || w === "") return s.puste || (p.typ === "logiczny" ? s.false : null) || null;
  if (p.typ === "logiczny") return s[jakoLogiczna(w) ? "true" : "false"] || null;
  if (p.typ === "wybor") return s[String(w)] || null;
  if (p.typ === "liczba") return null;
  return s.ustawione || null;
}

function krotko(t, n) {
  const s = String(t || "");
  return s.length > n ? s.slice(0, n - 1) + "…" : s;
}

/* Lista wyboru z opisem skutku przy każdej opcji (z `skutki` katalogu). */
function opcjeZeSkutkiem(p) {
  const s = p.skutki && typeof p.skutki === "object" ? p.skutki : {};
  return Object.assign({}, p, { opcje: opcjeWyboru(p).map((o) => ({ wartosc: o.wartosc, etykieta: s[o.wartosc] ? o.etykieta + " — " + krotko(s[o.wartosc], 90) : o.etykieta })) });
}

function objasnienie(p, w, idOpisu) {
  const s = p.skutki && typeof p.skutki === "object" ? p.skutki : null;
  const skutek = skutekWartosci(p, w);
  return h("div", { klasa: "config-code-cli-objasnienie", id: idOpisu },
    p.dla_nas ? h("p", null, h("strong", null, "U nas: "), p.dla_nas) : null,
    p.typ === "liczba" && s && (s.wiecej || s.mniej) ? h("p", null, h("strong", null, "Więcej: "), s.wiecej || "—", " ", h("strong", null, "Mniej: "), s.mniej || "—") : null,
    skutek ? h("p", { klasa: "config-code-cli-skutek" }, h("strong", null, "Przy tej wartości: "), skutek) : null,
    p.typ === "logiczny" && s && (s.true || s.false) && !skutek ? h("p", null, h("strong", null, "Włączone: "), s.true || "—", " ", h("strong", null, "Wyłączone: "), s.false || "—") : null,
    !p.dla_nas && !s && !p.co_robi ? h("p", null, "Brak opisu.") : null,
    h("p", { klasa: "config-code-cli-zalecenie" }, h("strong", null, "Zalecenie: "), p.polecam || "brak", p.dlaczego ? " — " + p.dlaczego : ""));
}

function pozycjaWidok(x) {
  const { p, biezaca, start, blokada, poziom } = x;
  const idOpisu = idPozycji(p) + "-opis";
  const w = stanCodeCli.zmiany.has(p.id) ? stanCodeCli.zmiany.get(p.id) : biezaca;
  const zmieniona = maZmiane(p.id);
  const blad = (stanCodeCli.zmiany.has(p.id) ? bladWartosci(p, w) : null) || (stanCodeCli.bladPozycji && stanCodeCli.bladPozycji.id === p.id ? "Ta wartość jest niedozwolona: " + stanCodeCli.bladPozycji.tekst : null);
  const decyzja = ETYKIETY_DECYZJI[p.decyzja];
  const jakZalecana = rowne(wartoscDoWyslania(p, w), wartoscDoWyslania(p, start));
  return h("li", { klasa: ["config-code-cli-pozycja", zmieniona && "config-code-cli-pozycja-zmieniona", blokada && "config-code-cli-pozycja-zablokowana"], klucz: "code-cli|pozycja|" + p.id, id: idPozycji(p) },
    h("div", { klasa: "config-code-cli-wiersz" },
      h("div", { klasa: "config-code-cli-etykieta" },
        h("span", { klasa: "config-code-cli-co" }, p.co_robi || p.nazwa),
        h("span", { klasa: "config-code-cli-nazwa" }, p.nazwa),
        decyzja && p.decyzja !== "domyslna" ? plakietka(decyzja[0], decyzja[1], null) : null,
        zmieniona ? plakietka("info", "Zmieniona", "Zmiana czeka na podgląd i zapis.") : null,
        blokada ? plakietka("neutralna", "Zablokowana", null) : null),
      h("div", { klasa: "config-code-cli-sterowanie" }, p.typ === "wybor" ? kontrolka(opcjeZeSkutkiem(p), w, biezaca, blokada, idOpisu) : kontrolka(p, w, biezaca, blokada, idOpisu)),
      h("div", { klasa: "config-code-cli-zalecana" },
        h("span", null, "Zalecane: ", h("strong", null, maZalecana(start) ? pokazPozycje(p, start) : "(katalog nie podaje)")),
        // Pozycja z blokadą nie ma przycisków: nic w niej nie zmienisz, a powód blokady stoi pod wierszem.
        blokada ? null : h("button", {
          type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "code-cli|start|" + p.id, disabled: blokada || jakZalecana || !maZalecana(start) ? true : null,
          etykieta: "Ustaw zalecaną wartość: " + p.nazwa, opis: "Ustawia wartość zalecaną dla tego rodzaju miejsca (brak wartości oznacza usunięcie klucza).", onclick: () => ustaw(p, biezaca, start),
        }, "Ustaw zalecaną"),
        blokada ? null : h("button", {
          type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "code-cli|usun|" + p.id, disabled: blokada || w === null || w === undefined ? true : null,
          etykieta: "Usuń: " + p.nazwa, opis: "Usuwa klucz z pliku miejsca; Code CLI użyje wtedy swojej wartości domyślnej.", onclick: () => ustaw(p, biezaca, null),
        }, "Usuń"))),
    objasnienie(p, w, idOpisu),
    p.wspolna !== undefined && p.wspolna !== null
      ? h("p", { klasa: "config-code-cli-poziomy", klucz: "code-cli|wspolna|" + p.id }, "Ustawiona dla wszystkich miejsc (zmienne wspólne, profile/zmienne-wspolne.json): ", h("strong", null, String(p.wspolna)), ". Zmiana tutaj nadpisze ją tylko w tym miejscu; zasadą nadrzędną miejsca być nie może.")
      : poziom ? h("p", { klasa: "config-code-cli-poziomy", klucz: "code-cli|poziomy|" + p.id }, poziomWidok(p, poziom, blokada)) : null,
    blokada ? h("p", { klasa: "config-code-cli-powod" }, blokada) : null,
    blokada && p.zrodlo_id && indeksPozycji.has(p.zrodlo_id) ? h("p", { klasa: "config-code-cli-zrodlo", klucz: "code-cli|zrodlo|" + p.id }, h("button", {
      type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "code-cli|zrodlo-przycisk|" + p.id, etykieta: "Przejdź do pola: " + p.zrodlo_nazwa,
      opis: "Przewija do pola, przy którym ustawia się tę wartość.", onclick: () => przejdzDoPozycji(p.zrodlo_id),
    }, "Przejdź do pola „" + p.zrodlo_nazwa + "”")) : null,
    EDYTORY_ZASOBOW[p.plik + "|" + p.sciezka] ? h("p", { klasa: "config-code-cli-podpowiedz", klucz: "code-cli|edytor|" + p.id },
      "Tę wartość można też zmienić w oknie edycji " + EDYTORY_ZASOBOW[p.plik + "|" + p.sciezka] + " w zakładce Danaco Config.") : null,
    p.start_uwaga ? h("p", { klasa: "config-code-cli-powod" }, p.start_uwaga) : null,
    blad ? h("p", { klasa: "config-code-cli-blad", rola: "alert" }, blad) : null);
}

/* Zmiana wielu pozycji jednym kliknięciem (zalecane w grupie, włącz/wyłącz wszystkie): ta sama reguła co `ustaw`, jedno odświeżenie widoku. */
function ustawWiele(pary) {
  for (const [x, wartosc] of pary) {
    stanCodeCli.surowe.delete(x.p.id);
    stanCodeCli.numery.set(x.p.id, numer(x.p.id) + 1);
    if (rowne(wartoscDoWyslania(x.p, wartosc), wartoscDoWyslania(x.p, x.biezaca))) stanCodeCli.zmiany.delete(x.p.id);
    else stanCodeCli.zmiany.set(x.p.id, wartosc);
  }
  zapiszSzkicCodeCli();
  Object.assign(stanCodeCli, { podglad: null, bladPodgladu: null });
  odswiezWidok();
}

function akcjeGrupowe(lista) {
  const edytowalne = lista.filter((x) => !x.blokada && !(x.p.lista_wyboru && tablica(x.p.opcje).length));
  const doZalecanych = edytowalne.filter((x) => maZalecana(x.start) && !rowne(wartoscDoWyslania(x.p, stanCodeCli.zmiany.has(x.p.id) ? stanCodeCli.zmiany.get(x.p.id) : x.biezaca), wartoscDoWyslania(x.p, x.start)));
  const logiczne = edytowalne.filter((x) => x.p.typ === "logiczny");
  const przycisk = (tekst, klucz, opis, pary) => h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "code-cli|grupowo|" + klucz, disabled: pary.length ? null : true, opis, onclick: () => ustawWiele(pary) }, tekst + " (" + pary.length + ")");
  return h("div", { klasa: "config-code-cli-akcje-grupowe", klucz: "code-cli|akcje-grupowe" },
    przycisk("Ustaw zalecane", "zalecane", "Ustawia wartość zalecaną w każdej pokazanej pozycji, która ją ma inną.", doZalecanych.map((x) => [x, x.start])),
    logiczne.length ? przycisk("Włącz wszystkie", "wlacz", "Włącza każdy pokazany przełącznik.", logiczne.map((x) => [x, true])) : null,
    logiczne.length ? przycisk("Wyłącz wszystkie", "wylacz", "Wyłącza każdy pokazany przełącznik.", logiczne.map((x) => [x, false])) : null,
    blokadyGrupowe(lista));
}

/* Zablokuj / odblokuj wszystkie: przenosi każdą pokazaną pozycję z poziomem do zasad nadrzędnych miejsca (agent ani użytkownik ich nie przesłoni) albo z powrotem. */
function blokadyGrupowe(lista) {
  const zPoziomem = lista.filter((x) => x.poziom && !x.blokada);
  if (!zPoziomem.length) return null;
  const docelowy = (x) => poziomDocelowy(x.p, x.poziom);
  const doZablokowania = zPoziomem.filter((x) => docelowy(x) !== POZIOM_POLITYKI);
  const doOdblokowania = zPoziomem.filter((x) => docelowy(x) === POZIOM_POLITYKI);
  const ustaw = (pary, cel) => {
    for (const x of pary) { if (cel === poziomWyjsciowy(x.poziom)) stanCodeCli.poziomy.delete(x.p.id); else stanCodeCli.poziomy.set(x.p.id, cel); }
    zapiszSzkicCodeCli();
    Object.assign(stanCodeCli, { podglad: null, bladPodgladu: null });
    odswiezWidok();
  };
  const przycisk = (tekst, klucz, opis, pary, cel) => h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "code-cli|grupowo|" + klucz, disabled: pary.length ? null : true, opis, onclick: () => ustaw(pary, cel) }, tekst + " (" + pary.length + ")");
  return [
    przycisk("Zablokuj wszystkie", "zablokuj", "Ustawia każdą pokazaną pozycję jako zasadę nadrzędną miejsca: ani agent, ani ustawienia użytkownika jej nie zmienią.", doZablokowania, POZIOM_POLITYKI),
    przycisk("Odblokuj wszystkie", "odblokuj", "Przenosi każdą pokazaną pozycję z zasad nadrzędnych z powrotem do zwykłych ustawień miejsca.", doOdblokowania, POZIOM_MIEJSCA),
  ];
}

function menuWidok(pozycje, grupy, tytuly, aktywne) {
  const przycisk = (id, tekst, opis, liczba, uwag) => h("button", {
    type: "button", klasa: ["config-code-cli-menu-pozycja", aktywne === id && "config-code-cli-menu-aktywna"], klucz: "code-cli|menu|" + id, "aria-current": aktywne === id ? "true" : null, opis,
    onclick: () => { stanCodeCli.menu = id; odswiezWidok(); },
  }, h("span", null, tekst), h("span", { klasa: "config-code-cli-licznik" }, String(liczba)), uwag ? plakietka("uwaga", String(uwag), "Pozycje wymagające uwagi w tej grupie.") : null);
  return h("nav", { klasa: "config-code-cli-menu", "aria-label": "Grupy ustawień Code CLI", klucz: "code-cli|menu" },
    MENU_STALE.map((m) => przycisk(m.id, m.tekst, m.opis, pozycje.filter((x) => wMenu(x, m.id)).length, 0)),
    h("p", { klasa: "config-code-cli-menu-naglowek" }, "Tematy"),
    grupy.map((g) => przycisk("grupa:" + g.id, tytulGrupy(g.id, tytuly), "Pozycje tematu " + tytulGrupy(g.id, tytuly) + ".", g.pozycje.length, g.pozycje.filter(wymagaUwagi).length)));
}

/* Sekcja „Code CLI” ekranu miejsca. `dane` — odpowiedź `GET /api/danaco-config/miejsce` (`id`, `wersja`, `pliki`, `uklad`), `katalog` — odpowiedź katalogu opcji (klucz `code_cli`). */
export function sekcjaCodeCli(dane, katalog, serwerZapisu) {
  const kat = katalogCodeCli(katalog, dane);
  const podstawa = { klucz: "config-code-cli", tytul: "Code CLI", klasaTytulu: "k-tytul-karty", podtytul: "Ustawienia Code CLI tego miejsca: wybierz temat w menu i przejdź go z góry na dół, ustaw wartości w wierszach, na końcu jeden zapis wszystkich zmian." };
  if (!kat.jest) return blok(podstawa, komunikat("info", "Nie odczytano katalogu ustawień Code CLI, więc nie ma czego pokazać. Odśwież stronę albo spróbuj za chwilę.", null));
  if (kat.niedostepny && !kat.pozycje.length) return blok(podstawa, komunikat("uwaga", kat.niedostepny, null));
  przygotujStanCodeCli(dane);
  const wszystkie = kat.pozycje.map((p) => ({
    p, biezaca: kat.zMiejsca && "wartosc" in p ? p.wartosc : wartoscBiezaca(p, dane), start: kat.zMiejsca && "start" in p ? p.start : wartoscStartowa(p, dane), blokada: powodBlokady(p, dane),
    poziom: poziomBiezacy(p, dane, kat.zMiejsca),
  }));
  indeksPozycji.clear();
  for (const x of wszystkie) indeksPozycji.set(x.p.id, { grupa: grupaPozycji(x), ukryta: ukrytaDomyslnie(x.p) });
  const pozycje = wszystkie.filter(widocznaPozycjaCodeCli);
  const ukrytych = wszystkie.length - pozycje.length;
  const grupy = new Map();
  for (const x of pozycje) {
    const g = grupaPozycji(x);
    if (!grupy.has(g)) grupy.set(g, { id: g, pozycje: [] });
    grupy.get(g).pozycje.push(x);
  }
  // Menu w kolejności tematów katalogu (z góry na dół); grupy spoza listy tematów — za nimi, alfabetycznie.
  const miejsceWMenu = (id) => (kat.kolejnosc.has(id) ? kat.kolejnosc.get(id) : Infinity);
  const listaGrup = [...grupy.values()].sort((a, b) => miejsceWMenu(a.id) - miejsceWMenu(b.id) || tytulGrupy(a.id, kat.tytuly).localeCompare(tytulGrupy(b.id, kat.tytuly), "pl"));
  if (!stanCodeCli.menu) stanCodeCli.menu = pozycje.some(wymagaUwagi) ? "uwaga" : "ustawione";
  const f = filtrListy(KLUCZ_FILTRA);
  const wzorzec = (f.tekst || "").trim();
  const pokazane = wzorzec ? pozycje.filter((x) => pasujeDoWzorca(x, wzorzec)) : pozycje.filter((x) => wMenu(x, stanCodeCli.menu));
  const tytulWidoku = wzorzec ? "Wyniki wyszukiwania" : (MENU_STALE.find((m) => m.id === stanCodeCli.menu) || {}).tekst || tytulGrupy(String(stanCodeCli.menu).replace(/^grupa:/, ""), kat.tytuly);
  const zablokowanych = wszystkie.filter((x) => x.blokada).length;
  return blok(podstawa,
    dane.uklad === "dawny" ? komunikat("uwaga", "Miejsce czeka na przeniesienie do nowego układu; pozycje Code CLI są tylko do odczytu.", null) : null,
    starySzkicWidok(wszystkie),
    h("p", { klasa: "config-code-cli-podsumowanie", klucz: "code-cli|podsumowanie", "aria-live": "polite" },
      "Pozycji Code CLI w tym miejscu: " + wszystkie.length + ((dane.pola || {}).konto ? " (konto " + dane.pola.konto + ")" : "") + ". "
        + (pokazane.length ? "Pasujące pozycje: " + pokazane.length + "." : "Żadna pozycja nie pasuje.")
        + " Można tu ustawić " + (wszystkie.length - zablokowanych) + ", a " + zablokowanych + " ma blokadę z podanym powodem."),
    h("div", { klasa: "config-code-cli-uklad", klucz: "code-cli|uklad" },
      menuWidok(pozycje, listaGrup, kat.tytuly, wzorzec ? null : stanCodeCli.menu),
      h("div", { klasa: "config-code-cli-tresc", klucz: "code-cli|tresc" },
        h("div", { klasa: "config-code-cli-filtry", klucz: "code-cli|filtry" },
          filtry({ klucz: KLUCZ_FILTRA, etykieta: "Pozycje Code CLI", listy: [], szukaj: "Szukaj w opisach", grupy: [] }),
          h("label", { klasa: "config-code-cli-przelacznik", klucz: "code-cli|ukryte", for: "config-code-cli-ukryte" },
            h("input", { type: "checkbox", rola: "switch", id: "config-code-cli-ukryte", checked: stanCodeCli.ukryte ? true : null, onchange: (e) => { stanCodeCli.ukryte = e.target.checked; odswiezWidok(); } }),
            h("span", null, "Pokaż pozycje, których u nas się nie ustawia (" + ukrytych + ")"))),
        h("div", { klasa: "config-code-cli-naglowek-widoku", klucz: "code-cli|naglowek-widoku" }, h("h3", { klasa: "k-etykieta" }, tytulWidoku + " (" + pokazane.length + ")"), akcjeGrupowe(pokazane)),
        pokazane.length ? h("ul", { klasa: "config-code-cli-lista-pozycji", klucz: "code-cli|lista|" + (wzorzec ? "szukaj" : stanCodeCli.menu) }, pokazane.map(pozycjaWidok))
          : komunikat("info", stanCodeCli.menu === "uwaga" ? "Nic nie wymaga uwagi: każda pozycja do ustawienia ma wartość zalecaną." : "W tym widoku nie ma pozycji.", null),
        pasekDzialan(dane, wszystkie, serwerZapisu))));
}
