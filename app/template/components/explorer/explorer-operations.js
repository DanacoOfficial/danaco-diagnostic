// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { bajty, ilosc } from "../../common/formatting.js";
import { MAKS_DLUGOSC_NAZWY_PLIKU, parametrPoprawny, sciezkaPoprawna } from "../../common/routes.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { confirmAction } from "../confirm/confirm.js";
import { bladApi, odswiezListe, pobierzPlik, polaczSciezke, zapytaniePlikow } from "./explorer.js";

/* ---------- Czynności eksploratora na plikach serwera: każda przez jedno okno potwierdzenia (`confirm`), dotychczasowe żądania `/api/pliki/*` ----------
   Krótkie czynności (do kosza, zmiana nazwy, nowy katalog) wykonuje samo okno (`onConfirm`: stan „Wykonuję…”, błąd w oknie z ponowieniem).
   Długie (wysyłanie, kopiowanie, przenoszenie, pakowanie do ZIP) po potwierdzeniu idą na stronie z postępem, bo okno modalne zasłaniałoby wynik. */
export const FILES_TIME_COPY_MS = 1950000;
export const FILES_TIME_PACK_MS = 1050000;
const FILES_DOWNLOAD_PAUSE_MS = 400;
const FILES_CRITICAL_TEXT = "Wpis krytyczny dla serwera (katalog systemowy albo usług Danaco): usunięcie, przeniesienie lub zmiana nazwy może uszkodzić system albo zatrzymać usługi.";
const FILES_OUTSIDE_TRASH_TEXT = "Ten wpis nie trafi do kosza na tym serwerze: usunięcie jest trwałe i nie da się go cofnąć.";
const FILES_PREVIEW_ROWS = 8;

export const FILES_OPERATIONS = {
  kopiuj: { verb: "Kopiuj", title: "Kopiuj zaznaczone", running: "Kopiuję", done: "Skopiowano" },
  przenies: { verb: "Przenieś", title: "Przenieś zaznaczone", running: "Przenoszę", done: "Przeniesiono" },
  spakuj: { verb: "Spakuj", title: "Spakuj do ZIP", running: "Pakuję", done: "Spakowano" },
};

export const FILES_CONFLICTS = [["pomin", "Pomiń ten wpis"], ["nowa-nazwa", "Zapisz pod nową nazwą"], ["zamien", "Zastąp, obecny do kosza"]];

const filesEpoch = { value: 0 };

/* Numer „epoki” listy: wchodzi do klucza tabeli, więc jego zmiana (po operacji zbiorczej) zeruje zaznaczenie. */
export function filesTableEpoch() {
  return filesEpoch.value;
}

export function filesResetSelection() {
  filesEpoch.value += 1;
}

function filesNote(ok, text) {
  app.pliki.komunikat = { ok, tekst: text };
}

export function filesNamesText(names, max) {
  const limit = max || 4;
  return names.length <= limit ? names.join(", ") : names.slice(0, limit).join(", ") + " i " + ilosc(names.length - limit, "inny", "inne", "innych");
}

function filesPreviewRows(rows) {
  const shown = rows.slice(0, FILES_PREVIEW_ROWS);
  if (rows.length > shown.length) shown.push({ id: "wiecej", label: "Pozostałe", before: "(brak)", after: ilosc(rows.length - shown.length, "wpis", "wpisy", "wpisów") });
  return shown;
}

/* ---------- Do kosza / usunięcie ---------- */
/* Wykonuje usunięcie wpis po wpisie. Wpis, który usługa uznała za niemożliwy do odłożenia do kosza (`bez-kosza`), nie jest błędem: wraca w `noTrash` i dostaje osobne okno
   „Usuń trwale” (trwałe usunięcie nigdy nie dzieje się bez wyraźnej zgody). */
async function filesTrashRun(t, entries, permanentAll) {
  const pl = app.pliki;
  pl.zajete = "usun";
  pl.komunikat = null;
  const failed = [];
  const noTrash = [];
  let permanent = 0;
  for (const wpis of entries) {
    const outside = permanentAll === true || wpis.poza_koszem === true;
    const w = await zapytaniePlikow("/api/pliki/usun", { serwer: t.serwer, sciezka: polaczSciezke(t.sciezka, wpis.nazwa), trwale: outside });
    if (w.ok && outside) permanent += 1;
    if (!w.ok && w.kod === "bez-kosza") noTrash.push(wpis);
    else if (!w.ok) failed.push(wpis.nazwa + (w.blad ? ": " + w.blad : ""));
  }
  pl.zajete = null;
  const done = entries.length - failed.length - noTrash.length;
  if (failed.length) filesNote(false, "Usunięto " + done + " z " + entries.length + ". Nie udało się: " + failed.join("; "));
  else if (noTrash.length) filesNote(false, (done ? "Usunięto " + done + " z " + entries.length + ". " : "") + "Nie trafią do kosza na tym serwerze: " + filesNamesText(noTrash.map((w) => w.nazwa), 6) + ".");
  else filesNote(true, entries.length === 1 && !permanent ? "Przeniesiono do kosza: " + entries[0].nazwa + "." : (permanent ? "Usunięto: " + done + (permanentAll ? " na stałe." : " (w tym trwale, poza koszem: " + permanent + ").") : "Przeniesiono do kosza: " + done + "."));
  filesResetSelection();
  odswiezListe();
  return { failed, noTrash };
}

function filesTrashPermanent(t, entries) {
  return confirmAction({
    verb: "Usuń trwale", title: entries.length === 1 ? "Usunąć trwale " + entries[0].nazwa + "?" : "Usunąć trwale (" + entries.length + ")?", target: entries.length === 1 ? polaczSciezke(t.sciezka, entries[0].nazwa) : t.sciezka, danger: true,
    risk: { level: "wysokie", reason: entries.length === 1 ? FILES_OUTSIDE_TRASH_TEXT : "Te wpisy nie trafią do kosza na tym serwerze: usunięcie jest trwałe i nie da się go cofnąć." },
    reversible: { value: "no", note: "Wpisów nie da się odzyskać." },
    facts: [["Serwer", t.serwer], ["Katalog", t.sciezka], ["Wpisy", filesNamesText(entries.map((w) => w.nazwa), 6)]],
    onConfirm: async () => {
      const result = await filesTrashRun(t, entries, true);
      if (result.failed.length === entries.length) throw new Error(result.failed[0]);
    },
  });
}

export function filesTrash(t, entries) {
  const pl = app.pliki;
  if (!entries.length || pl.zajete) return Promise.resolve(false);
  const outside = entries.filter((w) => w.poza_koszem === true);
  const critical = entries.filter((w) => w.krytyczny);
  const names = entries.map((w) => w.nazwa);
  const all = outside.length === entries.length;
  let result = { failed: [], noTrash: [] };
  const reasons = [];
  if (outside.length) reasons.push(outside.length === 1 && entries.length === 1 ? FILES_OUTSIDE_TRASH_TEXT : outside.length + " z zaznaczonych nie trafi do kosza na tym serwerze: zostanie usuniętych trwale, bez możliwości cofnięcia.");
  if (critical.length) reasons.push(critical.length + " z zaznaczonych (" + filesNamesText(critical.map((w) => w.nazwa), 3) + "): " + FILES_CRITICAL_TEXT);
  return confirmAction({
    verb: outside.length ? "Usuń" : "Do kosza",
    title: entries.length === 1 ? (outside.length ? "Usunąć " : "Przenieść do kosza: ") + names[0] + (outside.length ? "?" : "?") : (outside.length ? "Usunąć " : "Przenieść do kosza: ") + ilosc(entries.length, "wpis", "wpisy", "wpisów") + "?",
    target: entries.length === 1 ? polaczSciezke(t.sciezka, names[0]) : t.sciezka,
    danger: outside.length > 0 || critical.length > 0,
    risk: { level: critical.length || outside.length ? "wysokie" : "srednie", reason: reasons.length ? reasons.join(" ") : "Wpisy znikną z katalogu " + t.sciezka + " (trafiają do kosza serwera)." },
    reversible: all ? { value: "no", note: "Wpisy poza koszem znikną na stałe." }
      : (outside.length ? { value: "partly", note: "Wpisy w koszu przywrócisz z kosza; pozostałe znikną na stałe." } : { value: "yes", note: "Wpisy trafiają do kosza serwera; przywrócisz je z kosza." }),
    facts: [["Serwer", t.serwer], ["Katalog", t.sciezka], ["Wpisy", filesNamesText(names, 6)]],
    onConfirm: async () => {
      result = await filesTrashRun(t, entries, false);
      if (result.failed.length === entries.length) throw new Error(result.failed[0]);
    },
  }).then(async (ok) => {
    odswiezWidok();
    if (ok && result.noTrash.length) await filesTrashPermanent(t, result.noTrash);
    odswiezWidok();
    return ok;
  });
}

/* ---------- Zmiana nazwy ---------- */
export function filesRename(t, wpis, newName) {
  const pl = app.pliki;
  const name = String(newName || "").trim();
  if (pl.zajete) return Promise.resolve(false);
  if (!name || name === wpis.nazwa) {
    filesNote(false, name ? "To jest obecna nazwa. Wpisz inną." : "Wpisz nową nazwę.");
    odswiezWidok();
    return Promise.resolve(false);
  }
  if (!parametrPoprawny("nazwa", name)) {
    filesNote(false, "Nazwa nie może zawierać ukośnika ani znaków sterujących i ma najwyżej " + MAKS_DLUGOSC_NAZWY_PLIKU + " znaków.");
    odswiezWidok();
    return Promise.resolve(false);
  }
  const path = polaczSciezke(t.sciezka, wpis.nazwa);
  return confirmAction({
    verb: "Zmień nazwę", title: "Zmienić nazwę?", target: path,
    danger: wpis.krytyczny === true,
    risk: wpis.krytyczny ? { level: "wysokie", reason: FILES_CRITICAL_TEXT } : { level: "niskie", reason: "Zmiana dotyczy tylko nazwy w katalogu " + t.sciezka + "." },
    reversible: { value: "yes", note: "Nazwę zmienisz z powrotem tą samą czynnością." },
    preview: [{ id: "nazwa", label: "Nazwa", before: wpis.nazwa, after: name }],
    onConfirm: async () => {
      pl.zajete = "nazwa";
      const w = await zapytaniePlikow("/api/pliki/nazwa", { serwer: t.serwer, sciezka: path, nowa: name });
      pl.zajete = null;
      if (!w.ok) throw new Error(w.blad || "nie udało się zmienić nazwy");
    },
  }).then((ok) => {
    if (ok) {
      pl.zmianaNazwy = null;
      filesNote(true, "Zmieniono nazwę.");
      filesResetSelection();
      odswiezListe();
    }
    odswiezWidok();
    return ok;
  });
}

/* ---------- Nowy katalog ---------- */
export function filesMakeDirectory(t, newName) {
  const pl = app.pliki;
  const name = String(newName || "").trim();
  if (pl.zajete || !name) return Promise.resolve(false);
  if (!parametrPoprawny("nazwa", name)) {
    filesNote(false, "Nazwa nie może zawierać ukośnika ani znaków sterujących i ma najwyżej " + MAKS_DLUGOSC_NAZWY_PLIKU + " znaków.");
    odswiezWidok();
    return Promise.resolve(false);
  }
  return confirmAction({
    verb: "Utwórz", title: "Utworzyć katalog?", target: polaczSciezke(t.sciezka, name),
    risk: { level: "niskie", reason: "Powstaje pusty katalog w " + t.sciezka + "." }, reversible: { value: "yes", note: "Pusty katalog usuniesz do kosza." },
    onConfirm: async () => {
      pl.zajete = "nowy";
      const w = await zapytaniePlikow("/api/pliki/katalog", { serwer: t.serwer, sciezka: polaczSciezke(t.sciezka, name) });
      pl.zajete = null;
      if (!w.ok) throw new Error(w.blad || "nie udało się utworzyć katalogu");
    },
  }).then((ok) => {
    if (ok) {
      pl.nowy = null;
      filesNote(true, "Utworzono katalog " + name + ".");
      odswiezListe();
    }
    odswiezWidok();
    return ok;
  });
}

/* ---------- Wysyłanie ---------- */
function filesUploadOne(serwer, katalog, plik, nadpisz) {
  return new Promise((done) => {
    const x = new XMLHttpRequest();
    const params = new URLSearchParams({ serwer, katalog, nazwa: plik.name, nadpisz: nadpisz ? "1" : "0" });
    x.open("POST", app.adres + "/api/pliki/wyslij?" + params.toString());
    if (app.sesja) x.setRequestHeader("Authorization", "Bearer " + app.sesja);
    x.setRequestHeader("Content-Type", "application/octet-stream");
    x.upload.onprogress = (e) => {
      if (!e.lengthComputable || !app.pliki.wysylanie) return;
      app.pliki.wysylanie.procent = Math.round((e.loaded / e.total) * 100);
      odswiezWidok();
    };
    x.onload = () => {
      let data = null;
      try { data = JSON.parse(x.responseText); } catch (_) { data = null; }
      done({ siec: true, status: x.status, dane: data });
    };
    x.onerror = () => done({ siec: false, dane: null });
    x.send(plik);
  });
}

async function filesUploadRun(serwer, katalog, files, overwrite) {
  const pl = app.pliki;
  if (pl.wysylanie || !files.length) return;
  pl.komunikat = null;
  const sent = [];
  for (const [i, plik] of files.entries()) {
    pl.wysylanie = { nazwa: plik.name, procent: 0, numer: i + 1, razem: files.length };
    odswiezWidok();
    const r = await filesUploadOne(serwer, katalog, plik, overwrite && i === 0);
    if (r.siec && r.dane && r.dane.ok === true) { sent.push(plik.name); continue; }
    pl.wysylanie = null;
    if (r.dane && r.dane.kod === "istnieje") {
      odswiezListe();
      odswiezWidok();
      const replace = await confirmAction({
        verb: "Zastąp", title: "Zastąpić plik " + plik.name + "?", target: polaczSciezke(katalog, plik.name), danger: true,
        risk: { level: "wysokie", reason: "W katalogu jest już plik o tej nazwie; wysłany go zastąpi." },
        reversible: { value: "partly", note: "Poprzednia wersja trafia do kosza serwera, jeśli kosz jest dostępny." },
      });
      if (replace) await filesUploadRun(serwer, katalog, [plik], true);
      if (files.length > i + 1) await filesUploadRun(serwer, katalog, files.slice(i + 1), false);
      return;
    }
    const error = bladApi(r);
    if (error) filesNote(false, error);
    odswiezListe();
    odswiezWidok();
    return;
  }
  pl.wysylanie = null;
  filesNote(true, sent.length === 1 ? "Wysłano " + sent[0] + "." : "Wysłano pliki: " + sent.length + ".");
  odswiezListe();
  odswiezWidok();
}

/* Wybór plików (pole pliku albo upuszczenie): okno potwierdzenia z listą, a dopiero po nim wysłanie. */
export async function filesUpload(t, files) {
  const pl = app.pliki;
  if (pl.wysylanie || !files.length) return false;
  const total = files.reduce((sum, plik) => sum + (plik.size || 0), 0);
  const ok = await confirmAction({
    verb: "Wyślij", title: files.length === 1 ? "Wysłać plik " + files[0].name + "?" : "Wysłać pliki (" + files.length + ")?", target: t.serwer + " · " + t.sciezka,
    facts: [["Serwer", t.serwer], ["Katalog", t.sciezka], ["Pliki", filesNamesText(files.map((plik) => plik.name), 6)], ["Rozmiar razem", bajty(total)]],
    risk: { level: "niskie", reason: "Pliki trafią do katalogu " + t.sciezka + "; istniejącego pliku nie zastępuję bez osobnego pytania." },
    reversible: { value: "yes", note: "Wysłane pliki usuniesz do kosza." },
  });
  if (ok) await filesUploadRun(t.serwer, t.sciezka, files, false);
  return ok;
}

/* ---------- Pobieranie ---------- */
export async function filesDownload(t, names) {
  for (const name of names) {
    await pobierzPlik(t.serwer, polaczSciezke(t.sciezka, name));
    await new Promise((done) => setTimeout(done, FILES_DOWNLOAD_PAUSE_MS));
  }
}

/* ---------- Kopiowanie, przenoszenie, pakowanie do ZIP ---------- */
const FILES_ARCHIVE_ROOT = "archiwum";

export function filesOperationOpen(t, kind, names) {
  const pl = app.pliki;
  const dirName = t.sciezka === "/" ? FILES_ARCHIVE_ROOT : t.sciezka.slice(t.sciezka.lastIndexOf("/") + 1);
  const archive = names.length === 1 ? names[0] + ".zip" : dirName + ".zip";
  pl.zbiorcza = { rodzaj: kind, nazwy: names, katalog: t.sciezka, nazwa: archive, konflikt: "pomin", postep: null };
  odswiezWidok();
}

export function filesOperationClose() {
  app.pliki.zbiorcza = null;
  odswiezWidok();
}

export function filesOperationBlock(t, z) {
  const dir = z.katalog.trim();
  if (!sciezkaPoprawna(dir)) return "Podaj katalog docelowy jako ścieżkę bezwzględną, np. /var/tmp.";
  if (z.rodzaj === "przenies" && dir.replace(/(.)\/+$/, "$1") === t.sciezka) return "Wpisy już są w tym katalogu. Wpisz inny katalog docelowy.";
  if (z.rodzaj === "spakuj" && !parametrPoprawny("nazwa", z.nazwa.trim())) return "Podaj nazwę archiwum bez ukośnika.";
  return null;
}

async function filesOperationRun(t, entries, z) {
  const pl = app.pliki;
  const op = FILES_OPERATIONS[z.rodzaj];
  const dir = z.katalog.trim().replace(/(.)\/+$/, "$1");
  const names = entries.map((w) => w.nazwa);
  const policy = z.konflikt === "pomin" ? "zapytaj" : z.konflikt;
  pl.zajete = "zbiorcza";
  pl.komunikat = null;
  if (z.rodzaj === "spakuj") {
    z.postep = { numer: 1, razem: 1 };
    odswiezWidok();
    const w = await zapytaniePlikow("/api/pliki/spakuj", { serwer: t.serwer, sciezka: t.sciezka, nazwy: names, katalog: dir, nazwa: z.nazwa.trim(), konflikt: policy }, FILES_TIME_PACK_MS);
    pl.zajete = null;
    pl.zbiorcza = null;
    if (w.ok && w.dane.status === "konflikt") filesNote(false, "W katalogu " + dir + " jest już " + w.dane.cel.slice(w.dane.cel.lastIndexOf("/") + 1) + ". Wybierz „Zapisz pod nową nazwą” albo „Zastąp”.");
    else if (w.ok) { filesNote(true, "Spakowano " + ilosc(names.length, "wpis", "wpisy", "wpisów") + " do " + w.dane.cel + " (" + bajty(w.dane.rozmiar_b) + ")."); filesResetSelection(); odswiezListe(); }
    else filesNote(false, w.blad || "Nie udało się spakować zaznaczonych wpisów.");
    odswiezWidok();
    return;
  }
  const failed = [];
  const skipped = [];
  for (const [i, name] of names.entries()) {
    z.postep = { numer: i + 1, razem: names.length };
    odswiezWidok();
    const w = await zapytaniePlikow("/api/pliki/" + z.rodzaj, { serwer: t.serwer, sciezka: polaczSciezke(t.sciezka, name), katalog: dir, konflikt: policy }, FILES_TIME_COPY_MS);
    if (!w.ok) failed.push(name + ": " + (w.blad || "nie udało się"));
    else if (w.dane.status === "konflikt") skipped.push(name);
  }
  pl.zajete = null;
  if (pl.zbiorcza === z) pl.zbiorcza = null;
  const done = names.length - failed.length - skipped.length;
  const parts = [op.done + " do " + dir + ": " + done + " z " + names.length + "."];
  if (skipped.length) parts.push("Pominięto, bo nazwa jest zajęta: " + skipped.join(", ") + ".");
  if (failed.length) parts.push("Nie udało się: " + failed.join("; ") + ".");
  filesNote(!failed.length && !skipped.length, parts.join(" "));
  filesResetSelection();
  odswiezListe();
  odswiezWidok();
}

export function filesOperationConfirm(t, entries) {
  const pl = app.pliki;
  const z = pl.zbiorcza;
  if (!z || z.postep || pl.zajete || filesOperationBlock(t, z)) return Promise.resolve(false);
  const op = FILES_OPERATIONS[z.rodzaj];
  const dir = z.katalog.trim().replace(/(.)\/+$/, "$1");
  const critical = z.rodzaj === "przenies" ? entries.filter((w) => w.krytyczny) : [];
  const replacing = z.konflikt === "zamien";
  const names = entries.map((w) => w.nazwa);
  const rows = z.rodzaj === "spakuj" ? [{ id: "zip", label: "Archiwum", before: "(brak)", after: polaczSciezke(dir, z.nazwa.trim()) }]
    : filesPreviewRows(entries.map((w) => ({ id: w.nazwa, label: w.nazwa, before: z.rodzaj === "przenies" ? polaczSciezke(t.sciezka, w.nazwa) : "(brak)", after: polaczSciezke(dir, w.nazwa) })));
  const reasons = [];
  if (critical.length) reasons.push(critical.length + " z wpisów (" + filesNamesText(critical.map((w) => w.nazwa), 3) + "): " + FILES_CRITICAL_TEXT);
  if (replacing) reasons.push("Istniejące wpisy o tych samych nazwach w katalogu docelowym trafią do kosza.");
  if (!reasons.length) reasons.push(z.rodzaj === "przenies" ? "Wpisy znikną z katalogu " + t.sciezka + "." : "Oryginały zostają bez zmian.");
  return confirmAction({
    verb: op.verb,
    title: z.rodzaj === "spakuj" ? "Spakować do ZIP?" : (z.rodzaj === "przenies" ? "Przenieść " : "Skopiować ") + ilosc(names.length, "wpis", "wpisy", "wpisów") + "?",
    target: dir, danger: critical.length > 0,
    risk: { level: critical.length ? "wysokie" : (replacing || z.rodzaj === "przenies" ? "srednie" : "niskie"), reason: reasons.join(" ") },
    reversible: { value: replacing ? "partly" : "yes", note: z.rodzaj === "przenies" ? "Wpisy przeniesiesz z powrotem." : (replacing ? "Zastąpione wpisy odzyskasz z kosza; kopie usuniesz do kosza." : "Utworzone kopie usuniesz do kosza.") },
    facts: [["Serwer", t.serwer], ["Z katalogu", t.sciezka], ["Wpisy", filesNamesText(names, 6)]],
    preview: rows,
  }).then((ok) => {
    if (ok) filesOperationRun(t, entries, z);
    return ok;
  });
}
