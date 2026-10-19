import { app } from "../../wspolne/stale.js";
import { h, id } from "../../wspolne/drzewo-dom.js";
import { opisZRejestru } from "../dymek/dymek.js";
import { brakDanych } from "../plakietka/plakietka.js";
import { zaznaczanie } from "../zaznaczanie-hurtowe/zaznaczanie-hurtowe.js";

/* ---------- Tabele jako siatki obsługiwane strzałkami (komórki ukryte na wąskim ekranie są pomijane) ---------- */
function celKomorki(td) {
  return td.querySelector("button, input, select, a[href]") || td;
}

function widoczna(el) {
  return el.offsetParent !== null || el.getClientRects().length > 0;
}

function przesunFokusSiatki(tabela, cel) {
  const poprzedni = tabela.querySelector('[tabindex="0"]');
  if (poprzedni && poprzedni !== cel) poprzedni.setAttribute("tabindex", "-1");
  cel.setAttribute("tabindex", "0");
  cel.focus();
}

function zapamietajKomorke(e) {
  const td = e.target.closest ? e.target.closest("td, th") : null;
  const tabela = td ? td.closest("table[data-siatka]") : null;
  if (!tabela || !tabela.id) return;
  app.ui.siatki.set(tabela.id, td.getAttribute("data-klucz"));
  const cel = celKomorki(td);
  const poprzedni = tabela.querySelector('[tabindex="0"]');
  if (poprzedni && poprzedni !== cel) poprzedni.setAttribute("tabindex", "-1");
  cel.setAttribute("tabindex", "0");
}

export function normalizujSiatki(korzen) {
  for (const tabela of korzen.querySelectorAll("table[data-siatka]")) {
    const zapamietany = app.ui.siatki.get(tabela.id);
    let cel = null;
    if (zapamietany) {
      for (const td of tabela.querySelectorAll("td, th")) {
        if (td.getAttribute("data-klucz") === zapamietany && widoczna(td)) { cel = celKomorki(td); break; }
      }
    }
    if (!cel) {
      const pierwszy = Array.from(tabela.querySelectorAll("tbody td")).find(widoczna) || Array.from(tabela.querySelectorAll("th")).find(widoczna);
      cel = pierwszy ? celKomorki(pierwszy) : null;
    }
    for (const el of tabela.querySelectorAll('[tabindex="0"]')) {
      if (el !== cel) el.setAttribute("tabindex", "-1");
    }
    if (cel) cel.setAttribute("tabindex", "0");
  }
}

function widoczneKomorki(wiersz) {
  return Array.from(wiersz.cells).filter(widoczna);
}

document.addEventListener("focusin", zapamietajKomorke);

document.addEventListener("keydown", (e) => {
  const td = e.target.closest ? e.target.closest("td, th") : null;
  if (!td) return;
  const tabela = td.closest("table[data-siatka]");
  // Pole zaznaczania (checkbox) nie używa strzałek, więc w siatce przesuwają one fokus jak z każdej innej komórki; pola tekstowe i listy zachowują strzałki.
  if (!tabela || e.altKey || e.metaKey || (e.target.matches && e.target.matches("input:not([type=checkbox]), select, textarea"))) return;
  const wiersze = Array.from(tabela.rows).filter((w) => widoczneKomorki(w).length);
  const w = wiersze.indexOf(td.parentElement);
  if (w < 0) return;
  const komorkiBiezace = widoczneKomorki(wiersze[w]);
  const k = komorkiBiezace.indexOf(td);
  let nw = w;
  let nk = k;
  switch (e.key) {
    case "ArrowRight": nk = k + 1; break;
    case "ArrowLeft": nk = k - 1; break;
    case "ArrowDown": nw = w + 1; break;
    case "ArrowUp": nw = w - 1; break;
    case "PageDown": nw = Math.min(w + 10, wiersze.length - 1); break;
    case "PageUp": nw = Math.max(w - 10, 0); break;
    case "Home":
      nk = 0;
      if (e.ctrlKey) nw = 0;
      break;
    case "End":
      if (e.ctrlKey) nw = wiersze.length - 1;
      nk = Number.MAX_SAFE_INTEGER;
      break;
    default: return;
  }
  if (nw < 0 || nw >= wiersze.length || nk < 0) return;
  const komorki = widoczneKomorki(wiersze[nw]);
  if (nk >= komorki.length) {
    if (nw === w && e.key === "ArrowRight") return;
    nk = komorki.length - 1;
  }
  e.preventDefault();
  przesunFokusSiatki(tabela, celKomorki(komorki[nk]));
});

/* ---------- Tabela: priorytety kolumn, tryb kart na wąskim ekranie, nawigacja strzałkami ---------- */

/* Fokus z klawiatury trafia na komórkę siatki, a nie na jej wnętrze, więc opis komórki obejmuje też opisy
   wskaźników w środku (opis procesu bez sygnału, plakietki stanów, pełne polecenia). */
function opisKomorki(td) {
  const wewnetrzne = Array.from(td.querySelectorAll("[data-opis]"))
    .filter((el) => !el.closest("button, a[href], input"))
    .map((el) => el.getAttribute("data-opis"));
  if (!wewnetrzne.length) return td;
  const wlasny = td.hasAttribute("data-opis") ? td.getAttribute("data-opis") : opisZRejestru(td.getAttribute("data-opis-odwolanie"));
  td.setAttribute("data-opis", Array.from(new Set(wlasny ? wewnetrzne.concat(wlasny) : wewnetrzne)).join("\n"));
  td.removeAttribute("data-opis-odwolanie");
  td.removeAttribute("data-opis-ref");
  return td;
}

function klasyKolumny(k) {
  return ["tabela-kol-p" + (k.priorytet || 1), k.liczba && "tabela-liczba", k.glowna && "tabela-komorka-glowna", k.akcja && "tabela-kol-akcja", k.szeroka && "tabela-szeroka", k.klasa];
}

/* Tekst komórki do kopiowania i CSV: napis, liczba, węzeł, tablica albo obiekt `{ tresc }`. */
function tekstKomorkiTabeli(v) {
  if (v === null || v === undefined || v === false) return "";
  if (typeof v === "string" || typeof v === "number") return String(v);
  if (v instanceof Node) return (v.textContent || "").replace(/\s+/g, " ").trim();
  if (Array.isArray(v)) return v.map(tekstKomorkiTabeli).filter(Boolean).join(" ").trim();
  if (typeof v === "object" && "tresc" in v) return tekstKomorkiTabeli(v.tresc);
  return "";
}

/* Zaznaczanie hurtowe w każdej tabeli z co najmniej trzema wierszami, która nie ma własnego (kolumny „wybor”): kopiowanie i CSV zaznaczonych.
   `o.zaznaczanie === false` wyłącza je dla tabel faktów; `o.zaznaczanie = { akcje, dostepny(dane) → true | powód, etykieta(dane), nazwa }` dodaje akcje
   domenowe (wiersz niesie obiekt w `w.dane`); elementy liczone są z całej listy (także wierszy schowanych przez „Pokaż kolejne”). */
function zaznaczanieOgolne(o) {
  const wszystkie = o.wszystkieWiersze || o.wiersze;
  const zo = o.zaznaczanie && typeof o.zaznaczanie === "object" ? o.zaznaczanie : {};
  if (o.zaznaczanie === false || o.kolumny.some((k) => k.id === "wybor") || wszystkie.length < (zo.akcje ? 1 : 3)) return null;
  const glowna = o.kolumny.find((k) => k.glowna) || o.kolumny[0];
  const kolumny = o.kolumny.filter((k) => !k.akcja);
  const elementy = wszystkie.map((w) => {
    const wiersz = kolumny.map((k) => tekstKomorkiTabeli(w.komorki[k.id]));
    const etykieta = (tekstKomorkiTabeli(w.komorki[glowna.id]) || String(w.klucz)).slice(0, 200);
    const powod = typeof zo.dostepny === "function" && w.dane !== undefined ? zo.dostepny(w.dane) : true;
    return { id: String(w.klucz), etykieta: zo.etykieta && w.dane !== undefined ? zo.etykieta(w.dane) : etykieta, wiersz, dane: w.dane,
      dostepny: powod === true || powod === undefined || powod === null, powod: typeof powod === "string" ? powod : null };
  });
  const z = zaznaczanie("tabela|" + o.id, {
    etykieta: zo.nazwa || o.etykieta || "pozycje", elementy, nazwaPliku: o.id, akcje: zo.akcje || [],
    kolumnyCsv: kolumny.map((k) => (typeof k.naglowek === "string" ? k.naglowek : (k.etykieta || k.id))),
  });
  z.elementy = new Map(elementy.map((e) => [e.id, e]));
  return z;
}

export function tabela(o0) {
  const z = zaznaczanieOgolne(o0);
  const o = z ? Object.assign({}, o0, {
    kolumny: [z.kolumna].concat(o0.kolumny),
    wiersze: o0.wiersze.map((w) => Object.assign({}, w, { komorki: Object.assign({}, w.komorki, { wybor: z.komorka(z.elementy.get(String(w.klucz))) }) })),
  }) : o0;
  const zbudowana = tabelaZbudowana(o);
  return z ? h("div", { klucz: o.id + "|zh-tabela" }, z.pasek(), zbudowana) : zbudowana;
}

function tabelaZbudowana(o) {
  // `odwolanieOpisu` kolumny do katalogu opisów; `opisRef` to dawna nazwa pola czytana do fali 3 (kolumny komponentów innych pakietów).
  const refKolumny = (k) => k.odwolanieOpisu || k.opisRef || "kolumny." + o.rejestr + "." + k.id;
  const naglowek = h("thead", null, h("tr", { rola: "row", "aria-rowindex": "1" }, o.kolumny.map((k) => h("th", {
    scope: "col", rola: "columnheader", klasa: klasyKolumny(k), tabindex: "-1", klucz: o.id + "|g|" + k.id, odwolanieOpisu: refKolumny(k),
  }, k.naglowek))));
  const przesuniecie = o.przesuniecie || 0;
  const cialo = h("tbody", null, o.wiersze.length
    ? o.wiersze.map((w, i) => h("tr", {
      rola: "row", klucz: o.id + "|" + w.klucz, klasa: [w.klasa, w.nowy && "tabela-nowy-wiersz"], "aria-rowindex": String(i + 2),
      "data-pozycja": String(przesuniecie + i),
    }, o.kolumny.map((k) => {
      let tresc = w.komorki[k.id];
      let dodatkowe = {};
      if (tresc && typeof tresc === "object" && !(tresc instanceof Node) && !Array.isArray(tresc)) {
        dodatkowe = tresc;
        tresc = tresc.tresc;
      }
      return opisKomorki(h("td", {
        rola: "gridcell", klasa: klasyKolumny(k).concat(dodatkowe.klasa), tabindex: "-1", "data-etykieta": typeof k.naglowek === "string" ? k.naglowek : (k.etykieta || ""),
        klucz: o.id + "|" + w.klucz + "|" + k.id, opis: dodatkowe.opis, odwolanieOpisu: dodatkowe.opis ? null : refKolumny(k),
      }, tresc === undefined || tresc === null ? brakDanych() : tresc));
    })))
    : h("tr", { rola: "row", klucz: o.id + "|pusty", klasa: "tabela-wiersz-pusty", "aria-rowindex": "2" },
      h("td", { rola: "gridcell", colspan: o.kolumny.length, tabindex: "-1", klucz: o.id + "|pusty|0" }, h("span", { klasa: "tabela-pusty-tresc" }, o.pusty || "Brak pozycji."))));
  return h("div", { klasa: "tabela-opakowanie", klucz: o.id + "|opakowanie" },
    h("table", {
      id: o.id, klasa: "tabela", "data-siatka": "", rola: "grid", etykieta: o.etykieta,
      "aria-rowcount": String((o.wszystkich === undefined ? o.wiersze.length : o.wszystkich) + 1),
    }, naglowek, cialo));
}

const SZEROKOSC_KART_PX = 560;

const SZEROKOSC_GLOWNEJ_PX = 288;

const UDZIAL_GLOWNEJ = 0.3;

const POZIOMY_DOPASOWANIA = ["bez-p4", "bez-p3", "karty"];

/* Kolejne priorytety kolumn znikają, gdy tabela wystaje poza swoje miejsce albo gdy kolumna z nazwą jest ściśnięta;
   w karty tabela przechodzi tylko wtedy, gdy mimo schowania kolumn nadal się nie mieści. */
function dopasujJedna(op) {
  op.removeAttribute("data-dopasowanie");
  const szerokosc = op.clientWidth;
  if (!szerokosc) return;
  if (szerokosc < SZEROKOSC_KART_PX) {
    op.setAttribute("data-dopasowanie", "karty");
    return;
  }
  const glowna = op.querySelector("thead th.tabela-komorka-glowna");
  for (const poziom of POZIOMY_DOPASOWANIA) {
    const przepelniona = op.scrollWidth > szerokosc + 1;
    const scisnieta = poziom !== "karty" && glowna !== null && glowna.getBoundingClientRect().width < Math.min(SZEROKOSC_GLOWNEJ_PX, szerokosc * UDZIAL_GLOWNEJ);
    if (!przepelniona && !scisnieta) break;
    op.setAttribute("data-dopasowanie", poziom);
  }
}

/* W trybie kart etykietę kolumny pokazuje każda karta (`td::before`), więc nagłówek tabeli zostaje już tylko dla czytnika ekranu (klasa ogólna `tylko-czytnik`). */
function naglowekTylkoDlaCzytnika(op, tylkoDlaCzytnika) {
  const naglowek = op.querySelector(":scope > .tabela > thead");
  if (naglowek) naglowek.classList.toggle("tylko-czytnik", tylkoDlaCzytnika);
}

export function dopasujTabele(kontener) {
  for (const op of kontener.querySelectorAll(".tabela-opakowanie")) {
    // Pomiar wymaga widocznego nagłówka (jego etykiety też mają swoją szerokość), więc klasa schodzi przed dopasowaniem, tak jak atrybut `data-dopasowanie`.
    naglowekTylkoDlaCzytnika(op, false);
    dopasujJedna(op);
    naglowekTylkoDlaCzytnika(op, op.getAttribute("data-dopasowanie") === "karty");
  }
}

let dopasowanieZaplanowane = false;

export function zaplanujDopasowanieTabel() {
  if (dopasowanieZaplanowane) return;
  dopasowanieZaplanowane = true;
  requestAnimationFrame(() => {
    dopasowanieZaplanowane = false;
    dopasujTabele(id("widok"));
  });
}

export function linkWiersza(tekst, adres, opis) {
  return h("a", { klasa: "tabela-nazwa-wiersza", href: adres, tabindex: "-1", opis }, tekst);
}

export function drugaLinia(tekst, mono, opis) {
  if (!tekst) return null;
  return h("span", { klasa: ["tabela-druga-linia", mono && "mono tabela-mono"], opis: opis === undefined ? tekst : opis }, tekst);
}
