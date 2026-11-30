// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { h, id, ikona } from "../../common/dom-tree.js";
import { adresMiejscaConfig, adresObszaru, adresPomocy, adresSerwera } from "../../common/routes.js";
import { ROUTE_LIST, TOPICS, gotoShortcuts, routeAddress, topicHome } from "../../common/route-registry.js";
import { miejscaRejestru } from "../../common/config-model.js";
import { raportConfig } from "../../common/config-data.js";
import { kolejnoscSerwerow } from "../../common/servers.js";
import { nawiguj, wGore, wstecz } from "../../common/browser-history.js";
import { neighbourTabAddress } from "../page-tabs/page-tabs.js";
import { recentEntries } from "../../common/route-history.js";
import { LABELS } from "../../common/labels.js";
import { cyklTeraz } from "../../common/communication.js";
import { pobierzOdczytZarzadzania } from "../../common/management.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { testujPolaczenia } from "../connections/connections-loading.js";
import { kluczTokenowGithub } from "../credentials/credentials-loading.js";

/* Wyszukiwanie i paleta poleceń („/”, Ctrl+K, lupa), skróty „g …” i okno skrótów („?”). Indeks powstaje w przeglądarce z załadowanych danych (serwery, obszary, karty Danaco Config,
   miejsca, strony stałe z rejestru tras); wynik to adres trasy. Trafia wpis zawierający wszystkie wpisane słowa (bez rozróżniania wielkości liter i polskich znaków). */
const MAKS_WYNIKOW = 12;
const SZUKAJ = { wyniki: [], wybrany: 0 };

function normalizuj(tekst) {
  return String(tekst || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/ł/g, "l");
}

function wpis(tytul, opis, adres, dziala) {
  return { tytul, opis, adres, dziala, klucz: normalizuj(tytul + " " + opis) };
}

/* Polecenia palety: działanie od razu (odświeżenie, test) albo okno skutków akcji — ta sama droga co przycisk w obszarze. */
function oknoPolecenia(serwer, akcja, tytul, przycisk, coSieStanie) {
  otworzOknoAkcji({ serwer, akcja, cel: {}, kicker: "Paleta poleceń", tytul, przycisk, fakty: [["Serwer", serwer]], coSieStanie,
    ryzyko: { poziom: "srednie", powod: "Szczegóły ryzyka poda usługa w tym oknie." }, cofniecie: "Opis cofnięcia poda usługa w tym oknie.", ostrzezenia: [] });
}

function polecenia() {
  const wynik = [wpis("Polecenie: odśwież stan serwerów", "pobierz stan teraz", null, cyklTeraz), wpis("Polecenie: skróty klawiszowe", "pomoc skrótów, klawiatura", null, otworzSkroty)];
  for (const s of kolejnoscSerwerow()) {
    wynik.push(
      wpis("Polecenie: testuj połączenia — " + s, "SSH, tunel, WebSocket Too, usługi sieciowe", null, () => { nawiguj(adresObszaru(s, "polaczenia")); testujPolaczenia(s, true); }),
      wpis("Polecenie: napraw połączenia — " + s, "test, naprawa, ponowny test", null, () => oknoPolecenia(s, "napraw-polaczenia", "Naprawić niedziałające połączenia?", "Napraw wszystkie",
        ["Usługa testuje połączenia, naprawia niedziałające i testuje je ponownie."])),
      wpis("Polecenie: synchronizuj konfigurację — " + s, "danaco-config, GitHub, złożenie miejsc", null, () => oknoPolecenia(s, "synchronizuj-konfiguracje", "Zsynchronizować konfigurację?", "Synchronizuj",
        ["Wysłanie, pobranie bez scalania i złożenie miejsc — tylko potrzebne kroki."])),
      wpis("Polecenie: testuj tokeny GitHub — " + s, "uwierzytelnienia, ważność tokenów", null, () => {
        nawiguj(adresObszaru(s, "uwierzytelnienia"));
        pobierzOdczytZarzadzania(s, "tokeny-github", { test: true }, kluczTokenowGithub(s, true));
      }));
  }
  return wynik;
}

/* Opisy stron w palecie (nazwy z rejestru tras uzupełnione słowami, pod którymi właściciel ich szuka). */
const PAGE_KEYWORDS = {
  dashboard: "Stan serwerów", releases: "Staging i produkcja, wydanie z panelu, cofnięcie", costs: "Zużycie kont modelu, limity pracy agentów, alarmy",
  "model-accounts": "Stan kont, organizacje, etykiety, nowe tokeny", access: "Terminal i asystent panelu, konsole, konta techniczne automatów, klucze SSH",
  help: "Jak czytać tę stronę", profile: "Hasło, e-mail i logowanie", sites: "Strony i witryny, cele stron, odwiedziny", "add-server": "Nowy serwer w panelu", orders: "Centrum zleceń, agenci w tle i zespoły",
  printer: "Drukarka biurowa", mail: "Domeny, konta i skrzynki pocztowe", visits: "Odwiedziny, goście, statystyki",
};

function pageDescription(route, topic) {
  return (PAGE_KEYWORDS[route.id] || (route.menu && route.menu.description) || "") + (topic ? " · " + topic.label : "");
}

export function indeksSzukania() {
  const wynik = [];
  for (const route of ROUTE_LIST) {
    if (route.pattern === null || route.pattern.includes(":")) continue;
    const topic = TOPICS.find((x) => x.id === route.topic);
    // Strona z kartami: osobny wpis na każdą kartę („Danaco Config: Raport”, „Drukarka: Kopie”); karty Pomocy to rozdziały, więc mają jeden wpis.
    if (route.tabs && route.id !== "help") {
      for (const tab of route.tabs) wynik.push(wpis(route.title + ": " + tab.label, pageDescription(route, topic), routeAddress(route.id, {}, tab.id)));
      if (route.id !== "config") wynik.push(wpis(route.title, pageDescription(route, topic), routeAddress(route.id)));
    } else {
      wynik.push(wpis(route.id === "sites" ? "Strony i witryny" : route.title, pageDescription(route, topic), routeAddress(route.id)));
    }
  }
  for (const serwer of kolejnoscSerwerow()) {
    wynik.push(wpis("Serwer " + serwer, "Strona serwera: stan, alarmy i obszary", adresSerwera(serwer)));
    for (const route of ROUTE_LIST) {
      if (!route.menuInto && (!route.menu || route.menu.scope !== "server")) continue;
      wynik.push(wpis(route.title + " — " + serwer, (route.areaId ? "Obszar serwera " : "Serwer ") + serwer, routeAddress(route.id, { server: serwer })));
    }
  }
  const raport = raportConfig().dane;
  if (raport) {
    for (const m of miejscaRejestru(raport.miejsca).values()) {
      wynik.push(wpis("Miejsce: " + (m.funkcja || m.id), m.id + " — strona miejsca", adresMiejscaConfig(m.id)));
      wynik.push(wpis("Zmień konfigurację: " + (m.funkcja || m.id), m.id + " — formularz zmiany, zapis i wdrożenie na oba serwery", adresMiejscaConfig(m.id, true)));
    }
  }
  return wynik.concat(polecenia());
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
  // Polecenie nie ma własnego przycisku w opcji listy (zagnieżdżony element interaktywny): klika się całą opcję, a klawiaturą wybiera Enter w polu.
  lista.replaceChildren(...SZUKAJ.wyniki.map((w, i) => h("li", {
    klasa: "search-wynik", role: "option", "aria-selected": i === SZUKAJ.wybrany ? "true" : "false", id: "szukaj-wynik-" + i,
    onclick: w.dziala ? () => { SZUKAJ.wybrany = i; przejdzDoWybranego(); } : null,
  },
    w.dziala ? h("span", { klasa: "search-polecenie" }, h("strong", null, w.tytul), h("span", { klasa: "search-opis" }, w.opis))
      : h("a", { href: w.adres, onclick: () => okno().close() }, h("strong", null, w.tytul), h("span", { klasa: "search-opis" }, w.opis)))));
  const pole = id("szukaj-pole");
  pole.setAttribute("aria-activedescendant", SZUKAJ.wyniki.length ? "szukaj-wynik-" + SZUKAJ.wybrany : "");
  id("szukaj-stan").textContent = !pole.value.trim() ? (SZUKAJ.wyniki.length ? LABELS.recentPages + ". Wpisz nazwę strony, serwera, obszaru, miejsca albo polecenia."
    : "Wpisz nazwę strony, serwera, obszaru, miejsca albo polecenia (np. „napraw”, „synchronizuj”).") : (SZUKAJ.wyniki.length ? SZUKAJ.wyniki.length + " wyników." : "Brak wyników.");
}

function przejdzDoWybranego() {
  const w = SZUKAJ.wyniki[SZUKAJ.wybrany];
  if (!w) return;
  okno().close();
  if (w.dziala) w.dziala();
  else location.hash = w.adres;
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
  // Bez wpisanego tekstu paleta pokazuje ostatnio odwiedzone strony (własny stos tras programu).
  SZUKAJ.wyniki = recentEntries(app.historiaTras, 8).map((e) => wpis(e.title, LABELS.recentPages, e.address));
  SZUKAJ.wybrany = 0;
  rysujWyniki();
  o.showModal();
  pole.focus();
}

function zbudujOkno() {
  const o = okno();
  if (o.childElementCount) return;
  o.append(
    h("h2", { id: "okno-szukaj-tytul", klasa: "search-tytul" }, "Szukaj i polecenia"),
    h("input", {
      type: "search", id: "szukaj-pole", klasa: "search-pole", autocomplete: "off", spellcheck: "false", role: "combobox", "aria-expanded": "true", "aria-controls": "szukaj-wyniki",
      "aria-label": "Szukaj stron, serwerów, obszarów, miejsc i poleceń", placeholder: "np. koszty, procesor, napraw połączenia, synchronizuj…",
      oninput: (e) => { SZUKAJ.wyniki = szukaj(e.target.value, indeksSzukania()); SZUKAJ.wybrany = 0; rysujWyniki(); }, onkeydown: przyKlawiszuPola,
    }),
    h("p", { id: "szukaj-stan", klasa: "search-stan", "aria-live": "polite" }),
    h("ul", { id: "szukaj-wyniki", klasa: "search-wyniki", role: "listbox", "aria-label": "Wyniki wyszukiwania" }),
    h("button", { type: "button", klasa: "button window-przycisk button-obrys button-maly", onclick: () => o.close() }, "Zamknij"));
}

/* Skróty: „/” i Ctrl+K — paleta, „?” — okno skrótów, „g” i litera albo cyfra (1–9, 0: zakładki) — przejście do zakładki albo strony (w obszarach: bieżący serwer); lista z rejestru tras. */
const SKROTY_G = {};
for (const shortcut of gotoShortcuts()) {
  SKROTY_G[shortcut.key] = [shortcut.label, (serwer) => {
    if (shortcut.kind === "topic") return topicHome(shortcut.id, serwer);
    return routeAddress(shortcut.id, shortcut.scope === "server" ? { server: serwer } : {}, null);
  }, shortcut];
}
const SKROTY_OGOLNE = [["Ctrl+K albo /", "Szukaj i polecenia (paleta)"], ["?", "To okno: skróty klawiszowe"], ["Esc", "Zamknij okno albo panel"],
  ["↑ ↓, Enter", "Wybór w palecie i w tabelach"], ["Spacja, Shift+klik", "Zaznaczanie w tabelach (zakres z Shift)"],
  ["Alt+←", "Wstecz: poprzednia strona programu, a bez niej strona nadrzędna"], ["u", "W górę: strona nadrzędna z rejestru tras"], ["r", "Odśwież bieżącą stronę"], ["[ i ]", "Poprzednia i następna karta strony"]];
let czasG = 0;

function serwerSkrotu() {
  return (app.trasa && app.trasa.serwer) || kolejnoscSerwerow()[0];
}

export function otworzSkroty() {
  const o = id("okno-skrotow");
  if (o.open) return;
  const wiersz = (klawisz, opis, i) => h("tr", { klucz: "skrot|" + i }, h("th", { scope: "row" }, h("kbd", null, klawisz)), h("td", null, opis));
  o.replaceChildren(h("h2", { id: "okno-skrotow-tytul", klasa: "search-tytul" }, "Skróty klawiszowe"),
    h("table", { klasa: "search-skroty" }, h("caption", { klasa: "tylko-czytnik" }, "Skróty klawiszowe"), h("tbody", null,
      SKROTY_OGOLNE.map((s, i) => wiersz(s[0], s[1], i)), Object.entries(SKROTY_G).map(([k, [opis]], i) => wiersz("g " + k, "Przejdź: " + opis, "g" + i)))),
    h("p", { klasa: "search-stan" }, "Skróty nie działają, gdy kursor jest w polu tekstowym. ", h("a", { href: adresPomocy(), onclick: () => o.close() }, "Pełna pomoc")),
    h("button", { type: "button", klasa: "button window-przycisk button-obrys button-maly", onclick: () => o.close() }, "Zamknij"));
  o.showModal();
}

/* Pisanie w polu, liście albo edytorze (także zagnieżdżonym: edytor kodu, terminal) nigdy nie uruchamia skrótu. */
function wPoluTekstowym(e) {
  const sciezka = (e.composedPath ? e.composedPath() : [e.target]).concat(document.activeElement || []);
  return sciezka.some((el) => !!el && el.nodeType === 1 && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName)
    || (el.classList && (el.classList.contains("cm-editor") || el.classList.contains("cm-content") || el.classList.contains("xterm")))));
}

function przyKlawiszu(e) {
  if (e.defaultPrevented) return;
  if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "k") { e.preventDefault(); otworzSzukanie(); return; }
  // Alt+← to „Wstecz” po stosie tras programu (a bez niego do rodzica z rejestru); nie działa w polach tekstowych i w oknach.
  if (e.altKey && !e.ctrlKey && !e.metaKey && !e.shiftKey && e.key === "ArrowLeft") {
    if (wPoluTekstowym(e) || document.querySelector("dialog[open]")) return;
    e.preventDefault();
    wstecz();
    return;
  }
  if (e.ctrlKey || e.metaKey || e.altKey || wPoluTekstowym(e) || document.querySelector("dialog[open]")) { czasG = 0; return; }
  if (e.key === "/") { e.preventDefault(); otworzSzukanie(); return; }
  if (e.key === "?") { e.preventDefault(); otworzSkroty(); return; }
  if (czasG && Date.now() - czasG < 1500 && SKROTY_G[e.key]) { czasG = 0; e.preventDefault(); nawiguj(SKROTY_G[e.key][1](serwerSkrotu())); return; }
  czasG = e.key === "g" ? Date.now() : 0;
  if (e.key === "u") { e.preventDefault(); wGore(); return; }
  if (e.key === "r") { e.preventDefault(); odswiezStroneSkrotem(); return; }
  if (e.key === "[" || e.key === "]") {
    const adres = neighbourTabAddress(id("widok"), e.key === "[" ? -1 : 1);
    if (adres) { e.preventDefault(); nawiguj(adres); }
  }
}

/* Skrót `r`: przycisk ⟳ szkieletu bieżącej strony (jej własny odczyt), a bez niego odświeżenie stanu serwerów. */
function odswiezStroneSkrotem() {
  const przycisk = id("widok").querySelector('[data-akcja="refresh"]');
  if (przycisk) przycisk.click(); else cyklTeraz();
}

/* Lupa w nagłówku i skrót „/” (poza polami tekstowymi). */
export function przygotujSzukanie() {
  zbudujOkno();
  const przycisk = id("przycisk-szukaj");
  przycisk.replaceChildren(ikona("lupa"));
  przycisk.setAttribute("aria-label", "Szukaj");
  przycisk.setAttribute("aria-keyshortcuts", "/ Control+K");
  przycisk.setAttribute("data-opis", "Szuka stron, serwerów, obszarów i miejsc oraz uruchamia polecenia (naprawa połączeń, synchronizacja, testy). Skróty: / albo Ctrl+K; ? — lista skrótów.");
  przycisk.onclick = otworzSzukanie;
  document.addEventListener("keydown", przyKlawiszu);
}
