import { h } from "../../wspolne/drzewo-dom.js";
import { segment } from "../../wspolne/trasy.js";

/* ---------- Odwiedziny w programie głównym: filtry i adresy tras (#/odwiedziny…), eksport CSV. Widoki (odwiedziny.js) są w pakiecie na żądanie „narzedzia”. ---------- */
export const OKRESY_ODWIEDZIN = [["dzis", "Dziś"], ["wczoraj", "Wczoraj"], ["7", "7 dni"], ["30", "30 dni"], ["90", "90 dni"], ["wlasny", "Własny"]];

export const GRUPY_ODWIEDZIN = [["witryny", "Witryny"], ["uslugi", "Usługi"], ["wszystkie", "Witryny i usługi"], ["testowe", "Testowe"], ["techniczne", "Techniczne"], ["zaparkowane", "Zaparkowane"]];

export const KTO_ODWIEDZIN = [["ludzie", "Ludzie"], ["niepewni", "Niepewni"], ["uzytkownicy", "Zalogowani"], ["roboty", "Roboty"], ["proby", "Próby"], ["wszyscy", "Wszyscy"]];

const FILTR_PUSTY_ODWIEDZIN = { okres: "7", od: "", do: "", grupa: "witryny", witryna: "", kto: "ludzie", q: "", kraj: "", miasto: "", ip: "", zrodlo: "", sciezka: "", strona: "1", wlasciwosc: "" };

export const POLA_FILTRU = {
  przeglad: ["okres", "od", "do", "grupa", "witryna"],
  wizyty: ["okres", "od", "do", "grupa", "witryna", "kto", "q", "kraj", "miasto", "ip", "zrodlo", "sciezka", "strona"],
  google: ["okres", "od", "do", "wlasciwosc"],
};

const WZOR_DATY = /^\d{4}-\d{2}-\d{2}$/;

function filtrZAdresu(zapytanie) {
  const p = new URLSearchParams(zapytanie || "");
  const f = Object.assign({}, FILTR_PUSTY_ODWIEDZIN);
  for (const klucz of Object.keys(FILTR_PUSTY_ODWIEDZIN)) {
    const wartosc = (p.get(klucz) || "").trim().slice(0, 100);
    if (wartosc) f[klucz] = wartosc;
  }
  if (!OKRESY_ODWIEDZIN.some((o) => o[0] === f.okres)) f.okres = FILTR_PUSTY_ODWIEDZIN.okres;
  if (!GRUPY_ODWIEDZIN.some((g) => g[0] === f.grupa)) f.grupa = FILTR_PUSTY_ODWIEDZIN.grupa;
  if (!KTO_ODWIEDZIN.some((k) => k[0] === f.kto)) f.kto = FILTR_PUSTY_ODWIEDZIN.kto;
  if (!WZOR_DATY.test(f.od) || !WZOR_DATY.test(f.do)) { f.od = ""; f.do = ""; }
  if (!/^[1-9]\d{0,3}$/.test(f.strona)) f.strona = "1";
  return f;
}

export function adresOdwiedzin(podwidok, filtr, id) {
  const p = new URLSearchParams();
  for (const klucz of POLA_FILTRU[podwidok] || []) {
    const wartosc = filtr ? String(filtr[klucz] || "") : "";
    if (wartosc && wartosc !== FILTR_PUSTY_ODWIEDZIN[klucz]) p.set(klucz, wartosc);
  }
  if (podwidok !== "przeglad" && podwidok !== "wizyty" && podwidok !== "google") return "#/odwiedziny";
  const sciezka = "#/odwiedziny" + (podwidok === "przeglad" ? "" : "/" + podwidok) + (id ? "/" + segment(id) : "");
  const zapytanie = p.toString();
  return zapytanie ? sciezka + "?" + zapytanie : sciezka;
}

export function rozbierzOdwiedziny(czesci, zapytanie, brak) {
  if (czesci.length === 1) return { widok: "odwiedziny", podwidok: "przeglad", filtr: filtrZAdresu(zapytanie), klucz: "odwiedziny|przeglad" };
  if (czesci.length === 2 && (czesci[1] === "wizyty" || czesci[1] === "google")) return { widok: "odwiedziny", podwidok: czesci[1], filtr: filtrZAdresu(zapytanie), klucz: "odwiedziny|" + czesci[1] };
  if (czesci.length === 3 && czesci[1] === "wizyty" && czesci[2]) return { widok: "odwiedziny-wizyta", id: czesci[2], filtr: filtrZAdresu(zapytanie), klucz: "odwiedziny-wizyta|" + czesci[2] };
  return brak;
}

/* Eksport do pliku CSV: średniki i UTF-8 z BOM, żeby polski arkusz kalkulacyjny otworzył plik bez importu. */
function komorkaCsv(wartosc) {
  if (wartosc === null || wartosc === undefined) return "";
  let tekst = String(wartosc);
  if (typeof wartosc === "string" && /^[=+\-@\t\r]/.test(tekst)) tekst = "'" + tekst;
  return /[";\r\n]/.test(tekst) ? '"' + tekst.replace(/"/g, '""') + '"' : tekst;
}

function tekstCsv(wiersze) {
  return "\ufeff" + wiersze.map((w) => w.map(komorkaCsv).join(";")).join("\r\n") + "\r\n";
}

export function zapiszPlikCsv(nazwa, wiersze) {
  const adres = URL.createObjectURL(new Blob([tekstCsv(wiersze)], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = adres;
  a.download = nazwa;
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(adres), 10000);
}

export function przyciskCsv(o) {
  return h("button", {
    type: "button", klasa: "przycisk tabela-przycisk przycisk-obrys przycisk-maly", klucz: o.klucz, disabled: o.wylaczony ? true : null, opis: o.opis, onclick: o.dziala,
  }, o.tekst || "Pobierz CSV");
}
