import { app } from "../../wspolne/stale.js";
import { h, id, ikona } from "../../wspolne/drzewo-dom.js";
import {
  adresDanacoConfig, adresDodawaniaSerwera, adresKontModelu, adresKosztow, adresMiejscaConfig, adresObszaru, adresPomocy, adresProfilu, adresPulpitu, adresStron, adresWydan,
} from "../../wspolne/trasy.js";
import { KARTY_CONFIG, miejscaRejestru } from "../../wspolne/config-model.js";
import { raportConfig } from "../../wspolne/config-dane.js";
import { OBSZARY } from "../../wspolne/rejestr-obszarow.js";
import { kolejnoscSerwerow } from "../../wspolne/serwery.js";

/* ---------- Wyszukiwanie po wszystkim (skrót „/” albo lupa w nagłówku) ----------
   Indeks powstaje w przeglądarce z danych już załadowanych (serwery, obszary, karty Danaco Config, miejsca z raportu, strony stałe); wynik to adres trasy,
   więc nie ma żadnego nowego zapytania do usługi. Trafia każdy wpis zawierający wszystkie wpisane słowa (bez rozróżniania wielkości liter i polskich znaków). */
const MAKS_WYNIKOW = 12;
const SZUKAJ = { wyniki: [], wybrany: 0 };

function normalizuj(tekst) {
  return String(tekst || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/ł/g, "l");
}

function wpis(tytul, opis, adres) {
  return { tytul, opis, adres, klucz: normalizuj(tytul + " " + opis) };
}

export function indeksSzukania() {
  const wynik = [
    wpis("Pulpit", "Stan serwerów", adresPulpitu()),
    wpis("Wydania", "Przedsionek i produkcja, wydanie z panelu, cofnięcie", adresWydan()),
    wpis("Koszty i limity", "Zużycie kont modelu, limity pracy agentów, alarmy", adresKosztow()),
    wpis("Konta modelu", "Tokeny kont, organizacje, reguły przełączania", adresKontModelu()),
    wpis("Pomoc", "Jak czytać tę stronę", adresPomocy()),
    wpis("Profil", "Hasło, e-mail i logowanie", adresProfilu()),
    wpis("Strony i witryny", "Cele stron, odwiedziny", adresStron()),
    wpis("Dodaj serwer", "Nowy serwer w panelu", adresDodawaniaSerwera()),
  ];
  for (const k of KARTY_CONFIG) wynik.push(wpis("Danaco Config: " + k.tekst, k.opis, adresDanacoConfig(k.id)));
  for (const serwer of kolejnoscSerwerow()) {
    for (const o of OBSZARY) wynik.push(wpis(o.tytul + " — " + serwer, "Obszar serwera " + serwer, adresObszaru(serwer, o.id)));
  }
  const raport = raportConfig().dane;
  if (raport) {
    for (const m of miejscaRejestru(raport.miejsca).values()) {
      wynik.push(wpis("Miejsce: " + (m.funkcja || m.id), m.id + " — strona miejsca", adresMiejscaConfig(m.id)));
      wynik.push(wpis("Zmień konfigurację: " + (m.funkcja || m.id), m.id + " — formularz zmiany, zapis i wdrożenie na oba serwery", adresMiejscaConfig(m.id, true)));
    }
  }
  return wynik;
}

export function szukaj(zapytanie, indeks) {
  const slowa = normalizuj(zapytanie).split(/\s+/).filter(Boolean);
  if (!slowa.length) return [];
  return indeks.filter((w) => slowa.every((s) => w.klucz.includes(s)))
    .sort((a, b) => normalizuj(a.tytul).indexOf(slowa[0]) - normalizuj(b.tytul).indexOf(slowa[0]) || a.tytul.length - b.tytul.length).slice(0, MAKS_WYNIKOW);
}

function okno() {
  return id("okno-szukaj");
}

function rysujWyniki() {
  const lista = id("szukaj-wyniki");
  lista.replaceChildren(...SZUKAJ.wyniki.map((w, i) => h("li", { klasa: "szukaj-wynik", role: "option", "aria-selected": i === SZUKAJ.wybrany ? "true" : "false", id: "szukaj-wynik-" + i },
    h("a", { href: w.adres, onclick: () => okno().close() }, h("strong", null, w.tytul), h("span", { klasa: "szukaj-opis" }, w.opis)))));
  const pole = id("szukaj-pole");
  pole.setAttribute("aria-activedescendant", SZUKAJ.wyniki.length ? "szukaj-wynik-" + SZUKAJ.wybrany : "");
  id("szukaj-stan").textContent = !pole.value.trim() ? "Wpisz nazwę strony, serwera, obszaru lub miejsca." : (SZUKAJ.wyniki.length ? SZUKAJ.wyniki.length + " wyników." : "Brak wyników.");
}

function przejdzDoWybranego() {
  const w = SZUKAJ.wyniki[SZUKAJ.wybrany];
  if (!w) return;
  okno().close();
  location.hash = w.adres;
}

function przyKlawiszuPola(e) {
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    const n = SZUKAJ.wyniki.length;
    if (n) SZUKAJ.wybrany = (SZUKAJ.wybrany + (e.key === "ArrowDown" ? 1 : n - 1)) % n;
    rysujWyniki();
  } else if (e.key === "Enter") {
    e.preventDefault();
    przejdzDoWybranego();
  }
}

export function otworzSzukanie() {
  if (!app.sesja && app.tryb === "na-zywo") return;
  const o = okno();
  if (o.open) return;
  const pole = id("szukaj-pole");
  pole.value = "";
  SZUKAJ.wyniki = [];
  SZUKAJ.wybrany = 0;
  rysujWyniki();
  o.showModal();
  pole.focus();
}

function zbudujOkno() {
  const o = okno();
  if (o.childElementCount) return;
  o.append(
    h("h2", { id: "okno-szukaj-tytul", klasa: "szukaj-tytul" }, "Szukaj"),
    h("input", {
      type: "search", id: "szukaj-pole", klasa: "szukaj-pole", autocomplete: "off", spellcheck: "false", role: "combobox", "aria-expanded": "true", "aria-controls": "szukaj-wyniki",
      "aria-label": "Szukaj stron, serwerów, obszarów i miejsc", placeholder: "np. koszty, procesor, hooki, zmień miejsce…",
      oninput: (e) => { SZUKAJ.wyniki = szukaj(e.target.value, indeksSzukania()); SZUKAJ.wybrany = 0; rysujWyniki(); }, onkeydown: przyKlawiszuPola,
    }),
    h("p", { id: "szukaj-stan", klasa: "szukaj-stan", "aria-live": "polite" }),
    h("ul", { id: "szukaj-wyniki", klasa: "szukaj-wyniki", role: "listbox", "aria-label": "Wyniki wyszukiwania" }),
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => o.close() }, "Zamknij"));
}

/* Lupa w nagłówku i skrót „/” (poza polami tekstowymi). */
export function przygotujSzukanie() {
  zbudujOkno();
  const przycisk = id("przycisk-szukaj");
  przycisk.replaceChildren(ikona("lupa"));
  przycisk.setAttribute("aria-label", "Szukaj");
  przycisk.setAttribute("aria-keyshortcuts", "/");
  przycisk.setAttribute("data-opis", "Szuka stron, serwerów, obszarów i miejsc konfiguracji; wynik otwiera właściwą stronę. Skrót: /.");
  przycisk.onclick = otworzSzukanie;
  document.addEventListener("keydown", (e) => {
    if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented) return;
    const cel = e.target;
    if (cel && (cel.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(cel.tagName))) return;
    e.preventDefault();
    otworzSzukanie();
  });
}
