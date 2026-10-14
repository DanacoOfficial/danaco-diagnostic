import { app } from "../../wspolne/stale.js";
import { h, id } from "../../wspolne/drzewo-dom.js";
import { opisZRejestru } from "../dymek/dymek.js";
import { brakDanych } from "../plakietka/plakietka.js";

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
  if (!tabela || e.altKey || e.metaKey || (e.target.matches && e.target.matches("input, select, textarea"))) return;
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
  const wlasny = td.hasAttribute("data-opis") ? td.getAttribute("data-opis") : opisZRejestru(td.getAttribute("data-opis-ref"));
  td.setAttribute("data-opis", Array.from(new Set(wlasny ? wewnetrzne.concat(wlasny) : wewnetrzne)).join("\n"));
  td.removeAttribute("data-opis-ref");
  return td;
}

function klasyKolumny(k) {
  return ["tabela-kol-p" + (k.priorytet || 1), k.liczba && "tabela-liczba", k.glowna && "tabela-komorka-glowna", k.akcja && "tabela-kol-akcja", k.szeroka && "tabela-szeroka", k.klasa];
}

export function tabela(o) {
  const refKolumny = (k) => k.opisRef || "kolumny." + o.rejestr + "." + k.id;
  const naglowek = h("thead", null, h("tr", { rola: "row", "aria-rowindex": "1" }, o.kolumny.map((k) => h("th", {
    scope: "col", rola: "columnheader", klasa: klasyKolumny(k), tabindex: "-1", klucz: o.id + "|g|" + k.id, opisRef: refKolumny(k),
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
        klucz: o.id + "|" + w.klucz + "|" + k.id, opis: dodatkowe.opis, opisRef: dodatkowe.opis ? null : refKolumny(k),
      }, tresc === undefined || tresc === null ? brakDanych() : tresc));
    })))
    : h("tr", { rola: "row", klucz: o.id + "|pusty", klasa: "tabela-wiersz-pusty", "aria-rowindex": "2" },
      h("td", { rola: "gridcell", colspan: o.kolumny.length, tabindex: "-1", klucz: o.id + "|pusty|0" }, h("span", { klasa: "tabela-pusty-tresc" }, o.pusty || "Brak pozycji."))));
  return h("div", { klasa: "tabela-opakowanie", klucz: o.id + "|opakowanie" },
    h("table", {
      id: o.id, klasa: "tabela", "data-siatka": "", rola: "grid", "aria-label": o.etykieta,
      "aria-rowcount": String((o.wszystkich === undefined ? o.wiersze.length : o.wszystkich) + 1),
    }, naglowek, cialo));
}

const SZEROKOSC_KART_PX = 560;

const SZEROKOSC_GLOWNEJ_PX = 288;

const UDZIAL_GLOWNEJ = 0.3;

const POZIOMY_DOPASOWANIA = ["bez-p4", "bez-p3", "karty"];

/* Kolejne priorytety kolumn znikają, gdy tabela wystaje poza swoje miejsce albo gdy kolumna z nazwą jest ściśnięta;
   w karty tabela przechodzi tylko wtedy, gdy mimo schowania kolumn nadal się nie mieści. */
export function dopasujTabele(kontener) {
  for (const op of kontener.querySelectorAll(".tabela-opakowanie")) {
    op.removeAttribute("data-dopasowanie");
    const szerokosc = op.clientWidth;
    if (!szerokosc) continue;
    if (szerokosc < SZEROKOSC_KART_PX) {
      op.setAttribute("data-dopasowanie", "karty");
      continue;
    }
    const glowna = op.querySelector("thead th.tabela-komorka-glowna");
    for (const poziom of POZIOMY_DOPASOWANIA) {
      const przepelniona = op.scrollWidth > szerokosc + 1;
      const scisnieta = poziom !== "karty" && glowna !== null && glowna.getBoundingClientRect().width < Math.min(SZEROKOSC_GLOWNEJ_PX, szerokosc * UDZIAL_GLOWNEJ);
      if (!przepelniona && !scisnieta) break;
      op.setAttribute("data-dopasowanie", poziom);
    }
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
