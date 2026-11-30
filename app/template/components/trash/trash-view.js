// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { bajty, bajtyCzesci, dataGodzina, ilosc, liczba, ms, tablica, wiek, wiekOd } from "../../common/formatting.js";
import { h, id, ikona } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresEdycji, adresObszaru, adresPlikow } from "../../common/routes.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { plakietka } from "../badge/badge.js";
import { niedostepna, pustyKomunikat } from "../message/message.js";
import { moznaZmieniacSerwery } from "../server-addition/server-addition.js";
import { zapytaniePlikow } from "../explorer/explorer.js";
import { ukryjDymek } from "../tooltip/tooltip.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { cyklTeraz } from "../../common/communication.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { section } from "../section/section.js";
import { confirmAction } from "../confirm/confirm.js";
import { areaEntryView, areaNamesList, areaSafeId } from "../alerts/area-kit.js";
import { TRASH_PORTION_MAX, trashPortionHasMore, trashPortionLoad, trashPortionLoaded, trashPortionText } from "./trash-model.js";

/* ---------- Kosz (pakiet „obszary”): usunięte wpisy w `data-table` z filtrami, panelem szczegółów `?panel=`, przywracaniem i usuwaniem na stałe w jednym oknie potwierdzenia ----------
   Dane kosza trzyma `app.kosz` (odczyt `/api/kosz/lista`); szukanie po nazwie i katalogu źródłowym to `?q=`, filtry w `?f=`, sortowanie w `?sort=`. Konflikt nazw przy przywracaniu ma osobne okno
   z trzema wyborami (`okno-kosza`). Wpisy z bajtami spoza UTF-8 w nazwie nie dają się wskazać w żądaniu, więc tylko je zliczamy. */
const TRASH_PAGE = 100;
// Wpisy pobrane z usługi (porcja `TRASH_PAGE`) widać po 30; „Pokaż kolejne” filtra odsłania resztę porcji, więc strona nie rośnie ponad 3500 px.
const TRASH_SHOWN = 30;
const TRASH_SIZE_BATCH = 40;
const TRASH_URGENT_S = 3 * 3600;
const TRASH_RESTORE_LIMIT_MS = 3800000;
// Serwer przyjmuje w jednym żądaniu do 100 wpisów i 16 KiB treści, więc większe zaznaczenie idzie paczkami.
const TRASH_BATCH_ENTRIES = 100;
const TRASH_BATCH_BYTES = 12000;
const TRASH_FETCHED = new Map();
const trashDialog = id("okno-kosza");

function trashSize(w) {
  return Number.isFinite(w.rozmiar) ? w.rozmiar : app.kosz.rozmiary[w.sciezka];
}

function trashExpiry(w) {
  const t = ms(w.wygasa);
  if (t === null) return { text: "—", urgent: false, at: null };
  const s = (t - Date.now()) / 1000;
  return s > 0 ? { text: "za " + wiek(s), urgent: s < TRASH_URGENT_S, at: t } : { text: "przy najbliższym czyszczeniu", urgent: true, at: t };
}

function trashName(path) {
  const found = app.kosz.dane && app.kosz.dane.wpisy.find((x) => x.sciezka === path);
  return found ? found.nazwa : path.split("/").pop().replace(/^[^_]*_/, "");
}

/* ---------- Odczyt kosza i rozmiarów katalogów ---------- */
/* Lista kosza idzie porcjami (`trash/trash-model.js`): pierwsza ma `TRASH_PAGE` wpisów, „Pokaż więcej” (`more`) dociąga kolejną od liczby wpisów na ekranie z tym samym `before`.
   Odświeżenie (`more` fałszywe) czyta od początku tyle wpisów, ile było na ekranie (najwyżej porcja maksymalna), żeby po przywróceniu czy usunięciu lista nie wracała do pierwszej porcji. */
async function trashLoad(serwer, more) {
  const kz = app.kosz;
  // Pierwsze wczytanie kosza trwa kilka sekund (setki tysięcy wpisów): „Szukaj w całym koszu” kliknięte w tym czasie ma uruchomić nowe zapytanie z tekstem, a odpowiedź na poprzednie zostaje odrzucona.
  if (kz.klucz !== serwer && kz.trwa !== serwer) kz.szukajWKoszu = "";
  const szukaj = kz.szukajWKoszu;
  if (kz.trwa === serwer && kz.trwaSzukanie === szukaj) return;
  const sameList = kz.klucz === serwer && !!kz.dane && (kz.dane.szukaj || "") === szukaj;
  const loaded = sameList ? trashPortionLoaded(kz.dane) : 0;
  kz.trwa = serwer;
  kz.trwaSzukanie = szukaj;
  const w = more === true && sameList
    ? await trashPortionLoad(zapytaniePlikow, serwer, kz.dane, { search: szukaj, limit: TRASH_PAGE })
    : await trashPortionLoad(zapytaniePlikow, serwer, null, { search: szukaj, limit: Math.min(TRASH_PORTION_MAX, Math.max(TRASH_PAGE, loaded)) });
  if (kz.trwa !== serwer || kz.trwaSzukanie !== szukaj) return;
  kz.trwa = false;
  if (kz.klucz !== serwer) Object.assign(kz, { rozmiary: {}, zaznaczone: new Set(), limit: TRASH_PAGE, usuwany: null, usuwanieZaznaczonych: false, komunikat: null, oproznianie: null });
  kz.klucz = serwer;
  if (more === true && sameList && !w.ok) kz.komunikat = { ok: false, tekst: w.error };
  else {
    kz.dane = w.ok ? w.data : null;
    kz.blad = w.ok ? null : w.error;
  }
  TRASH_FETCHED.set(serwer, Date.now());
  if (kz.dane) {
    const exist = new Set(kz.dane.wpisy.map((x) => x.sciezka));
    for (const key of Object.keys(kz.rozmiary)) if (!exist.has(key)) delete kz.rozmiary[key];
  }
  if (app.trasa && app.trasa.widok === "obszar" && app.trasa.obszar === "kosz") odswiezWidok();
}

function trashPlanSizes(serwer, visible) {
  const kz = app.kosz;
  if (kz.rozmiaryTrwa) return;
  const missing = visible.filter((w) => w.typ === "katalog" && kz.rozmiary[w.sciezka] === undefined).slice(0, TRASH_SIZE_BATCH).map((w) => w.sciezka);
  if (!missing.length) return;
  kz.rozmiaryTrwa = true;
  zapytaniePlikow("/api/kosz/rozmiar", { serwer, sciezki: missing }, 30000).then((w) => {
    kz.rozmiaryTrwa = false;
    if (kz.klucz !== serwer) return;
    for (const s of missing) {
      const r = w.ok && w.dane.rozmiary ? w.dane.rozmiary[s] : null;
      kz.rozmiary[s] = Number.isFinite(r) ? r : null;
    }
    if (app.trasa && app.trasa.widok === "obszar" && app.trasa.obszar === "kosz") odswiezWidok();
  });
}

/* ---------- Przywracanie, usuwanie i opróżnianie: paczki żądań, opis wyniku ---------- */
function trashResultText(results, verb) {
  const name = (x) => "„" + trashName(x.wpis) + "”";
  const gone = results.filter((x) => x.status === "zniknal");
  const errors = results.filter((x) => x.status === "blad");
  const parts = [];
  const done = results.filter((x) => x.status === "przywrocono" || x.status === "usunieto");
  if (done.length === 1 && done[0].status === "przywrocono") parts.push("Przywrócono " + name(done[0]) + ": " + done[0].cel + ".");
  else if (done.length) parts.push(verb + ": " + done.length + ".");
  if (gone.length) parts.push(gone.length === 1 ? "Ten wpis już zniknął z kosza (kosz opróżnia się automatycznie)." : "Wpisy, które już zniknęły z kosza: " + gone.length + ".");
  for (const b of errors.slice(0, 3)) parts.push(b.komunikat || "Nie udało się wykonać operacji.");
  if (errors.length > 3) parts.push("Pozostałe błędy: " + (errors.length - 3) + ".");
  return { ok: !gone.length && !errors.length, tekst: parts.join(" ") };
}

async function trashBatches(api, serwer, paths, extra) {
  const encoder = new TextEncoder();
  const results = [];
  let i = 0;
  while (i < paths.length) {
    const batch = [];
    let bytes = 0;
    while (i < paths.length && batch.length < TRASH_BATCH_ENTRIES) {
      const size = encoder.encode(JSON.stringify(paths[i])).length + 1;
      if (batch.length && bytes + size > TRASH_BATCH_BYTES) break;
      bytes += size;
      batch.push(paths[i++]);
    }
    const w = await zapytaniePlikow(api, Object.assign({ serwer, wpisy: batch }, extra), TRASH_RESTORE_LIMIT_MS);
    if (!w.ok) return { ok: false, blad: w.blad, wyniki: results };
    results.push(...tablica(w.dane.wyniki));
  }
  return { ok: true, wyniki: results };
}

function trashAfter(serwer) {
  odswiezWidok();
  trashLoad(serwer);
  cyklTeraz();
}

/* Przywrócenie po potwierdzeniu: konflikty nazw (wpisy, na których miejscu coś już jest) trafiają do okna z trzema wyborami. */
async function trashRestore(serwer, paths, conflict) {
  const kz = app.kosz;
  if (kz.zajete || !paths.length) return { ok: true, konflikty: [] };
  kz.zajete = "przywroc";
  kz.komunikat = null;
  odswiezWidok();
  const w = await trashBatches("/api/kosz/przywroc", serwer, paths, { konflikt: conflict });
  kz.zajete = null;
  if (!w.ok && !w.wyniki.length) {
    if (w.blad) kz.komunikat = { ok: false, tekst: w.blad };
    odswiezWidok();
    throw new Error(w.blad || "Nie udało się przywrócić wpisów.");
  }
  const conflicts = w.wyniki.filter((x) => x.status === "konflikt");
  const others = w.wyniki.filter((x) => x.status !== "konflikt");
  const text = trashResultText(others, "Przywrócono");
  kz.komunikat = w.ok ? (others.length ? text : null) : { ok: false, tekst: [text.tekst, w.blad].filter(Boolean).join(" ") };
  trashAfter(serwer);
  return { ok: w.ok, konflikty: w.ok ? conflicts : [] };
}

async function trashDelete(serwer, paths) {
  const kz = app.kosz;
  if (kz.zajete || !paths.length) return;
  kz.zajete = "usun";
  kz.komunikat = null;
  odswiezWidok();
  const w = await trashBatches("/api/kosz/usun", serwer, paths, {});
  kz.zajete = null;
  if (w.wyniki.length) {
    const text = trashResultText(w.wyniki, "Usunięto z kosza na stałe");
    kz.komunikat = w.ok ? text : { ok: false, tekst: [text.tekst, w.blad].filter(Boolean).join(" ") };
    trashAfter(serwer);
  } else if (w.blad) {
    kz.komunikat = { ok: false, tekst: w.blad };
    odswiezWidok();
    throw new Error(w.blad);
  }
}

async function trashEmpty(serwer) {
  const kz = app.kosz;
  if (kz.zajete) return;
  kz.zajete = "oproznij";
  kz.komunikat = null;
  odswiezWidok();
  const w = await zapytaniePlikow("/api/kosz/oproznij", { serwer }, TRASH_RESTORE_LIMIT_MS);
  kz.zajete = null;
  kz.zaznaczone = new Set();
  if (w.ok) {
    const results = tablica(w.dane.wyniki);
    const text = trashResultText(results, "Usunięto z kosza na stałe");
    const rest = w.dane.obcieto ? " W koszu zostały jeszcze wpisy. Opróżnij kosz jeszcze raz." : "";
    kz.komunikat = results.length ? { ok: text.ok && !rest, tekst: text.tekst + rest } : { ok: true, tekst: "Kosz był już pusty." };
  } else {
    kz.komunikat = { ok: false, tekst: w.blad || "Nie udało się opróżnić kosza." };
  }
  trashLoad(serwer);
  cyklTeraz();
  odswiezWidok();
  if (!w.ok) throw new Error(w.blad || "Nie udało się opróżnić kosza.");
}

/* ---------- Potwierdzenia (jedno okno `confirm` na działanie) ---------- */
function trashNames(rows) {
  return areaNamesList(rows.map((row) => row.w.nazwa));
}

function trashConfirmRestore(serwer, rows) {
  const paths = rows.map((row) => row.w.sciezka);
  let conflicts = [];
  return confirmAction({
    verb: "Przywróć", title: rows.length === 1 ? "Przywrócić „" + rows[0].w.nazwa + "”?" : "Przywrócić zaznaczone wpisy (" + rows.length + ")?", target: ilosc(rows.length, "wpis", "wpisy", "wpisów"),
    facts: [["Obejmie", trashNames(rows)], ["Dokąd", "na dawne miejsca; gdy coś tam już jest, zapytam o rozwiązanie"]],
    risk: { level: "niskie", reason: "Przywrócenie dodaje pliki na dawnym miejscu; niczego nie nadpisuje bez pytania." }, reversible: { value: "yes", note: "Przywrócone wpisy można znów usunąć do kosza." },
    onConfirm: async () => { const r = await trashRestore(serwer, paths, "zapytaj"); conflicts = r.konflikty; },
  }).then((ok) => { if (ok && conflicts.length) trashOpenConflicts(serwer, conflicts); return ok; });
}

function trashConfirmDelete(serwer, rows) {
  const paths = rows.map((row) => row.w.sciezka);
  return confirmAction({
    verb: "Usuń", title: rows.length === 1 ? "Usunąć „" + rows[0].w.nazwa + "” na stałe?" : "Usunąć na stałe zaznaczone wpisy (" + rows.length + ")?", target: ilosc(rows.length, "wpis", "wpisy", "wpisów"), danger: true,
    facts: [["Obejmie", trashNames(rows)]],
    risk: { level: "wysokie", reason: "Wpisy znikną z kosza bezpowrotnie." }, reversible: { value: "no", note: "Usuniętych na stałe wpisów nie da się odzyskać." },
    preview: rows.slice(0, 8).map((row) => ({ id: row.id, label: row.w.nazwa, before: "w koszu", after: "usunięty na stałe" })),
    onConfirm: () => trashDelete(serwer, paths),
  });
}

function trashConfirmEmpty(serwer, d) {
  const count = (d.obcieto ? "ponad " : "") + ilosc(d.wpisy.length, "wpis", "wpisy", "wpisów");
  return confirmAction({
    verb: "Opróżnij", title: "Opróżnić cały kosz?", target: count, danger: true,
    facts: [["Obejmie", "cały kosz serwera " + serwer + ", także wpisy ukryte przez filtry"]],
    risk: { level: "wysokie", reason: "Wszystko, co leży w koszu, zostanie usunięte na stałe." }, reversible: { value: "no", note: "Tego nie da się cofnąć." },
    onConfirm: () => trashEmpty(serwer),
  });
}

/* ---------- Konflikt nazw przy przywracaniu (okno z trzema wyborami) ---------- */
function trashOpenConflicts(serwer, conflicts) {
  app.kosz.konflikt = { serwer, pozycje: conflicts };
  ukryjDymek();
  trashDrawDialog();
  if (!trashDialog.open) trashDialog.showModal();
  const button = id("kosz-nowa-nazwa");
  if (button) button.focus();
}

function trashResolve(choice) {
  const k = app.kosz.konflikt;
  app.kosz.konflikt = null;
  if (trashDialog.open) trashDialog.close();
  if (k && choice) {
    trashRestore(k.serwer, k.pozycje.map((p) => p.wpis), choice).then((r) => { if (r.konflikty.length) trashOpenConflicts(k.serwer, r.konflikty); }, () => {});
  }
}

function trashDrawDialog() {
  const k = app.kosz.konflikt;
  if (!k) { trashDialog.replaceChildren(); return; }
  const many = k.pozycje.length > 1;
  trashDialog.replaceChildren(h("div", { klasa: "window-wnetrze" },
    h("div", { klasa: "window-naglowek" },
      h("div", null, h("p", { klasa: "k-kicker" }, "Przywracanie z kosza · " + k.serwer), h("h2", { id: "okno-kosza-tytul" }, many ? "Na tych miejscach coś już jest" : "Na tym miejscu coś już jest")),
      h("button", { type: "button", klasa: "button-ikona", "aria-label": "Zamknij okno", onclick: () => trashResolve(null) }, ikona("zamknij"))),
    h("div", { klasa: "window-tresc" },
      h("ul", { klasa: "trash-lista-konfliktow" }, k.pozycje.map((p) => h("li", { klucz: "konflikt|" + p.wpis },
        h("strong", null, trashName(p.wpis)), h("span", { klasa: "mono window-mono" }, p.cel), p.proponowana_nazwa ? h("span", { klasa: "przyciszone" }, "Nowa nazwa: " + p.proponowana_nazwa) : null))),
      many ? h("p", { klasa: "przyciszone" }, "Wybór dotyczy wszystkich wymienionych plików.") : null),
    h("div", { klasa: "window-stopka" },
      h("button", { type: "button", klasa: "button window-przycisk button-obrys", onclick: () => trashResolve(null) }, "Anuluj"),
      h("button", { type: "button", klasa: "button window-przycisk button-niebezpieczny", onclick: () => trashResolve("zamien") }, "Zamień — obecny trafi do kosza"),
      h("button", { type: "button", klasa: "button window-przycisk", id: "kosz-nowa-nazwa", onclick: () => trashResolve("nowa-nazwa") }, "Przywróć pod nową nazwą"))));
}

trashDialog.addEventListener("close", () => {
  app.kosz.konflikt = null;
  trashDialog.replaceChildren();
});

/* ---------- Wiersze, filtry, tabela i panel ---------- */
function trashRows(entries) {
  const used = new Set();
  return entries.filter((w) => !w.nieczytelna).map((w) => ({ id: areaSafeId(w.sciezka, used), w, deleted: ms(w.usunieto), expiry: trashExpiry(w) }));
}

function trashAge(row) {
  if (row.deleted === null) return "unknown";
  const h24 = 24 * 3600 * 1000;
  const age = Date.now() - row.deleted;
  return age < h24 ? "dzis" : (age < 7 * h24 ? "tydzien" : "starsze");
}

function trashNameCell(serwer, w) {
  const mark = ikona(w.typ === "dowiazanie" ? "dowiazanie" : (w.typ === "katalog" ? "katalog" : "plik"));
  if (w.typ === "katalog") return h("a", { href: adresPlikow(serwer, w.sciezka), klasa: "kosz-nazwa", "data-kosz": "name", opis: "Zobacz zawartość (tylko do odczytu)" }, mark, h("span", null, w.nazwa));
  if (w.typ === "plik") return h("a", { href: adresEdycji(serwer, w.sciezka), klasa: "kosz-nazwa", "data-kosz": "name", opis: "Zobacz zawartość (tylko do odczytu)" }, mark, h("span", null, w.nazwa));
  return h("span", { klasa: "kosz-nazwa", "data-kosz": "name" }, mark, h("span", null, w.nazwa));
}

function trashSizeText(w) {
  const size = trashSize(w);
  if (Number.isFinite(size)) return bajty(size);
  return w.typ === "katalog" && size === undefined ? "liczę…" : "—";
}

function trashPanel(serwer, rows) {
  return detailPanel({
    key: "kosz", items: rows, getId: (row) => row.id,
    render: (row) => {
      const w = row.w;
      return {
        title: w.nazwa, kicker: "Wpis kosza",
        actions: [
          { id: "panel-restore", label: "Przywróć", onclick: () => trashConfirmRestore(serwer, [row]) },
          { id: "panel-delete", label: "Usuń na stałe", danger: true, onclick: () => trashConfirmDelete(serwer, [row]) },
        ],
        facts: [
          { id: "typ", label: "Rodzaj", value: w.typ === "katalog" ? "Katalog" : (w.typ === "dowiazanie" ? "Dowiązanie" : "Plik") },
          { id: "skad", label: "Katalog źródłowy", value: w.katalog_zrodlowy, mono: true, copy: true, href: adresPlikow(serwer, w.katalog_zrodlowy), linkLabel: "Otwórz katalog" },
          { id: "zrodlo", label: "Dawna ścieżka", value: w.zrodlo, mono: true, copy: true },
          { id: "rozmiar", label: "Rozmiar", value: trashSizeText(w) },
          { id: "usunieto", label: "Usunięto", value: w.usunieto ? dataGodzina(w.usunieto) : null },
          { id: "zniknie", label: "Zniknie z kosza", value: row.expiry.text, state: row.expiry.urgent ? { level: "uwaga", text: "Wkrótce" } : null },
        ],
        related: w.typ === "katalog" ? [{ label: "Zobacz zawartość (tylko do odczytu)", href: adresPlikow(serwer, w.sciezka) }] : (w.typ === "plik" ? [{ label: "Zobacz zawartość (tylko do odczytu)", href: adresEdycji(serwer, w.sciezka) }] : []),
      };
    },
  });
}

function trashBulk(serwer, chosen) {
  const button = (label, action, onclick, klass) => h("button", { type: "button", klasa: ["przycisk przycisk-maly", klass || "przycisk-obrys"], klucz: "bulk|" + action, "data-akcja": action, onclick }, label);
  return [button("Przywróć zaznaczone", "trash-bulk-restore", () => trashConfirmRestore(serwer, chosen)), button("Usuń na stałe", "trash-bulk-delete", () => trashConfirmDelete(serwer, chosen), "przycisk-niebezpieczny")];
}

/* Opis listy z `total` usługi („100 najnowszych z 183”) i „Pokaż więcej”, gdy usługa ma kolejną porcję (`has_more`). Bez porcji w odpowiedzi (starszy pomocnik na serwerze) lista jest cała, więc przycisku nie ma. */
function trashCountNote(serwer, d) {
  const hasMore = trashPortionHasMore(d);
  const text = trashPortionText(d);
  if (!d.szukaj && !hasMore) return null;
  return h("p", { klasa: "area-kit-note", klucz: "kosz|porcja", "data-kosz": "count-note" },
    (d.szukaj ? "Wyniki szukania „" + d.szukaj + "” w całym koszu: " : "") + text + (hasMore ? (d.szukaj ? ". " : ". Starsze znajdziesz też przyciskiem „Szukaj w całym koszu”. ") : "."),
    hasMore ? h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "trash-more", opis: "Dociąga kolejną porcję starszych wpisów kosza z usługi.", onclick: () => trashLoad(serwer, true) }, "Pokaż więcej") : null);
}

function trashList(serwer, d, entries) {
  const kz = app.kosz;
  const rows = trashRows(entries);
  const unreadable = entries.length - rows.length;
  const q = app.trasa && app.trasa.parametry && app.trasa.parametry.q ? app.trasa.parametry.q.trim() : "";
  const table = (visible) => {
    trashPlanSizes(serwer, visible.map((row) => row.w));
    return dataTable({
      key: "kosz", label: "Usunięte wpisy", rows: visible, select: true, defaultSort: "-usunieto", rowLabel: (row) => "wpis " + row.w.nazwa, emptyText: "Nic nie pasuje do filtrów.",
      columns: [
        { id: "nazwa", label: "Nazwa", priority: 1, main: true, sortable: true, technical: true, title: (row) => row.w.nazwa, value: (row) => row.w.nazwa.toLocaleLowerCase("pl"), render: (row) => trashNameCell(serwer, row.w) },
        { id: "skad", label: "Skąd", priority: 4, sortable: true, technical: true, title: (row) => row.w.katalog_zrodlowy, value: (row) => row.w.katalog_zrodlowy.toLocaleLowerCase("pl"), render: (row) => h("span", { klasa: "mono window-mono trash-skad", "data-kosz": "source" }, row.w.katalog_zrodlowy) },
        { id: "usunieto", label: "Usunięto", priority: 2, sortable: true, numeric: true, value: (row) => row.deleted, render: (row) => dataGodzina(row.w.usunieto) || "—" },
        { id: "rozmiar", label: "Rozmiar", priority: 3, sortable: true, numeric: true, value: (row) => { const s = trashSize(row.w); return Number.isFinite(s) ? s : null; }, render: (row) => trashSizeText(row.w) },
        { id: "zniknie", label: "Zniknie za", priority: 2, sortable: true, numeric: true, value: (row) => row.expiry.at, render: (row) => (row.expiry.urgent ? plakietka("uwaga", row.expiry.text, "Wpis zniknie z kosza w ciągu 3 godzin.") : row.expiry.text) },
      ],
      actions: (row) => ({
        main: { label: "Przywróć", icon: "ok", attrs: { "data-akcja": "trash-restore" }, onclick: () => trashConfirmRestore(serwer, [row]) },
        more: [{ id: "details", label: "Szczegóły", onclick: () => openDetailPanel(row.id) }, { id: "delete", label: "Usuń z kosza", danger: true, onclick: () => trashConfirmDelete(serwer, [row]) }],
      }),
      bulk: (chosen) => trashBulk(serwer, chosen),
    });
  };
  const list = filterList({
    key: "kosz", items: rows, step: TRASH_SHOWN, label: "Filtry kosza", text: (row) => row.w.nazwa + " " + row.w.zrodlo + " " + row.w.katalog_zrodlowy, emptyText: "Nic nie pasuje do filtrów.",
    dimensions: [
      { id: "rodzaj", label: "Rodzaj", value: (row) => row.w.typ, options: ["plik", "katalog", "dowiazanie"].filter((t) => rows.some((row) => row.w.typ === t)).map((t) => ({ value: t, label: { plik: "Pliki", katalog: "Katalogi", dowiazanie: "Dowiązania" }[t] })) },
      { id: "usuniete", label: "Usunięto", value: trashAge, options: [{ value: "dzis", label: "Ostatnia doba" }, { value: "tydzien", label: "Ostatni tydzień" }, { value: "starsze", label: "Starsze" }] },
      { id: "zniknie", label: "Zniknie", value: (row) => (row.expiry.urgent ? "wkrotce" : "pozniej"), options: [{ value: "wkrotce", label: "W ciągu 3 godz." }, { value: "pozniej", label: "Później" }] },
    ],
    render: table,
  });
  return [
    q && q !== kz.szukajWKoszu ? h("p", { klucz: "kosz|caly" }, h("button", {
      type: "button", klasa: "button button-obrys button-maly", "data-akcja": "trash-search-all", opis: "Przeszukuje po nazwie cały kosz na serwerze, nie tylko wpisy z listy.",
      onclick: () => { kz.szukajWKoszu = q; trashLoad(serwer); },
    }, "Szukaj w całym koszu")) : null,
    kz.szukajWKoszu ? h("p", { klucz: "kosz|najnowsze" }, h("button", {
      type: "button", klasa: "button button-obrys button-maly", "data-akcja": "trash-latest", onclick: () => { kz.szukajWKoszu = ""; trashLoad(serwer); },
    }, "Pokaż najnowsze wpisy")) : null,
    trashCountNote(serwer, d),
    unreadable ? h("p", { klasa: "area-kit-note", klucz: "kosz|nieczytelne" }, ilosc(unreadable, "wpis ma", "wpisy mają", "wpisów ma") + " w nazwie bajty spoza UTF-8, więc nie da się go przywrócić z tej strony; kosz usunie go sam.") : null,
    detailLayout(list, trashPanel(serwer, rows)),
  ];
}

function trashBody(serwer, d) {
  const kz = app.kosz;
  const message = kz.komunikat ? h("p", { klasa: kz.komunikat.ok ? "okno-sukces" : "pole-blad", rola: kz.komunikat.ok ? "status" : "alert", klucz: "kom-kosza|" + kz.komunikat.tekst }, ikona(kz.komunikat.ok ? "ok" : "krytyczne"), h("span", null, kz.komunikat.tekst)) : null;
  if (d.dostepny === false) return [message, pustyKomunikat("Na tym serwerze nie ma kosza: usunięte pliki znikają od razu.", "info")];
  if (!d.wpisy.length) {
    return [message, d.szukaj
      ? [pustyKomunikat("W całym koszu nic nie pasuje do „" + d.szukaj + "”.", "info"), h("p", { klucz: "najnowsze-w-koszu-puste" }, h("button", { type: "button", klasa: "button button-obrys button-maly", onclick: () => { kz.szukajWKoszu = ""; trashLoad(serwer); } }, "Pokaż najnowsze wpisy"))]
      : pustyKomunikat("Kosz jest pusty.", "ok")];
  }
  return [message, trashList(serwer, d, d.wpisy)];
}

function trashEntry(serwer) {
  const kz = app.kosz;
  const mine = kz.klucz === serwer;
  return { dane: mine ? kz.dane : null, blad: mine ? kz.blad : null, trwa: kz.trwa === serwer || !!kz.zajete, pobrano: TRASH_FETCHED.get(serwer) || 0 };
}

function trashSection(ctx) {
  const serwer = ctx.nazwa;
  const kz = app.kosz;
  if (!moznaZmieniacSerwery()) return null;
  if (kz.klucz !== serwer && kz.trwa !== serwer) trashLoad(serwer);
  const entry = trashEntry(serwer);
  const d = entry.dane;
  return section({
    key: "kosz-wpisy", title: "Usunięte wpisy", subtitle: "Zaznacz wpisy, żeby przywrócić je na dawne miejsca albo usunąć na stałe jednym oknem. Kosz opróżnia się sam po terminie z kolumny „Zniknie za”.",
    actions: d && d.dostepny !== false && d.wpisy.length ? h("button", {
      type: "button", klasa: "button button-obrys button-maly", klucz: "kosz|oproznij", "data-akcja": "trash-empty", "aria-disabled": kz.zajete ? "true" : null,
      opis: "Usuwa na stałe wszystko, co leży w koszu, jednym działaniem. Przed usunięciem pokaże skutki i poprosi o potwierdzenie.", onclick: () => { if (!kz.zajete) trashConfirmEmpty(serwer, d); },
    }, "Opróżnij kosz") : null,
  }, areaEntryView("kosz", entry, { what: "wpisy kosza", emptyWhat: "wpisów kosza", height: 240, reload: () => trashLoad(serwer), render: (data) => trashBody(serwer, data) }));
}

export function trashAreaContent(ctx) {
  const k = ctx.st.kosz;
  const brak = niedostepna(k);
  if (brak || !k || typeof k !== "object") return { statystyki: [], tresc: [brak || pustyKomunikat("Brak danych o koszu.", "info"), trashSection(ctx)] };
  const cz = bajtyCzesci(k.rozmiar_b);
  const za = ms(k.nastepne_czyszczenie);
  return {
    statystyki: [
      { etykieta: "Rozmiar", wartosc: cz && cz.wartosc, jednostka: cz && cz.jednostka, opis: OPISY.kosz.rozmiar },
      { etykieta: "Pozycje", wartosc: liczba(k.wpisy, 0), opis: OPISY.kosz.wpisy },
      { etykieta: "Najstarsza", wartosc: wiekOd(k.najstarszy) ? wiekOd(k.najstarszy) + " temu" : null, slowna: true, kontekst: k.najstarszy ? dataGodzina(k.najstarszy) : null, opis: OPISY.kosz.najstarszy },
      { etykieta: "Następne czyszczenie", wartosc: za === null ? null : (za > Date.now() ? "za " + wiek((za - Date.now()) / 1000) : "wkrótce"), slowna: true, kontekst: k.nastepne_czyszczenie ? dataGodzina(k.nastepne_czyszczenie) : null, opis: OPISY.kosz.czyszczenie },
    ],
    tresc: [trashSection(ctx), h("p", { klasa: "przyciszone", klucz: "kosz|dyski" }, linkStrzalka("Zajętość dysków", adresObszaru(ctx.nazwa, "dyski")))],
  };
}
