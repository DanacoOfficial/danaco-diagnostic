import { app } from "../../wspolne/stale.js";
import { bajty, dataGodzina, ilosc, liczba, tablica } from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { IKONY_POZIOMU } from "../../wspolne/oceny.js";
import { PRINTER_TABS, printerAddress, zParametrami } from "../../wspolne/trasy.js";
import { nawiguj } from "../../wspolne/historia-przegladarki.js";
import { routeAddress } from "../../wspolne/route-registry.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { bladPobierania, czasZWiekiem, ladowanie } from "../../wspolne/elementy-config.js";
import { blok } from "../blok/blok.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { miernik } from "../miernik/miernik.js";
import { wykres } from "../wykres/wykres.js";
import { tabela } from "../tabela/tabela.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { KOMUNIKATY_BLEDOW, otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";
import { PRINTER_ACTIONS, PRINTER_SERVER, PRINTER_UPLOAD_DIR, printerActionDetails, printerApiClient } from "./printer-api.js";
import {
  PRINTER_FILE_TYPES,
  printerActiveReasons,
  printerBackupSource,
  printerChecklistItems,
  printerConfigChanges,
  printerConfigGroups,
  printerCopies,
  printerFieldDisplay,
  printerFieldErrors,
  printerFieldHint,
  printerFieldLabel,
  printerFormLayout,
  printerChangesText,
  printerFieldInitial,
  printerFieldOptions,
  printerFieldType,
  printerCheckboxValue,
  printerHistoryEntries,
  printerHistorySeries,
  printerJobInfo,
  printerList,
  printerMarkerGroups,
  printerMarkerLevel,
  printerMediaLabel,
  printerMediaTypeLabel,
  printerPresetGroups,
  printerPresetSummary,
  printerServerPathError,
  printerStateLabel,
  printerTrayLevel,
  printerUploadError,
  printerVisibleFields,
} from "./printer-model.js";

/* ---------- Drukarka: karta „Drukarka” z podwidokami Stan, Kopie konfiguracji, Drukowanie, Konfiguracja, Hasło administratora ----------
   Pakiet na żądanie „printer”: moduły są sklejane w jeden skrypt, więc każda nazwa najwyższego poziomu ma przedrostek „printer”. */
const PRINTER_TAB_LABELS = { stan: "Stan", kopie: "Kopie konfiguracji", drukowanie: "Drukowanie", konfiguracja: "Konfiguracja", haslo: "Hasło administratora" };
const PRINTER_STATUS_MAX_AGE_MS = 60000;
const PRINTER_HISTORY_MAX_AGE_MS = 300000;
const PRINTER_JOB_POLL_MS = 3000;
const PRINTER_JOB_MAX_CHECKS = 200;

function printerResource() {
  return { data: null, error: null, loading: false, fetchedAt: 0 };
}

const printerState = {
  status: printerResource(), history: printerResource(), backups: printerResource(), checklist: printerResource(), presets: printerResource(),
  groups: printerResource(), configHistory: printerResource(), password: printerResource(), pages: new Map(),
  checklistDone: new Set(),
  print: { fileId: "", fileVersion: 0, fileName: null, upload: null, uploadError: null, preset: "", copies: "1", attempted: false, validation: null, validating: false, job: null },
  config: { path: null, values: {}, formNumber: 0, attempted: false },
};

function printerConnected() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

function printerUploadRequest(path, file, onProgress) {
  return new Promise((resolve) => {
    const request = new XMLHttpRequest();
    request.open("POST", app.adres + path);
    if (app.sesja) request.setRequestHeader("Authorization", "Bearer " + app.sesja);
    request.setRequestHeader("Content-Type", "application/octet-stream");
    request.upload.onprogress = (e) => { if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100)); };
    request.onload = () => {
      let data = null;
      try { data = JSON.parse(request.responseText); } catch (_) { data = null; }
      resolve({ network: true, timeout: false, status: request.status, data });
    };
    request.onerror = () => resolve({ network: false, timeout: false, status: 0, data: null });
    request.send(file);
  });
}

const printerClient = printerApiClient({
  request: (path, o) => zadanieJson(app.adres, path, { metoda: o.method, cialo: o.body, limit: o.timeoutMs })
    .then((r) => ({ network: r.siec, timeout: r.przerwane, status: r.status, data: r.dane })),
  upload: printerUploadRequest,
});

function printerRefresh() {
  if (app.trasa && app.trasa.widok === "printer") odswiezWidok();
}

function printerHandleError(error) {
  if (error && error.code === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
}

async function printerFetch(resource, call, force, maxAgeMs) {
  if (resource.loading || !printerConnected()) return;
  if (!force && resource.fetchedAt && (maxAgeMs === undefined || Date.now() - resource.fetchedAt < maxAgeMs)) return;
  resource.loading = true;
  const result = await call();
  resource.loading = false;
  resource.fetchedAt = Date.now();
  if (result.ok) Object.assign(resource, { data: result.data, error: null });
  else {
    resource.error = result.error;
    printerHandleError(result.error);
  }
  printerRefresh();
}

function printerResourceState(resource, label, retry, key) {
  if (resource.data !== null) return null;
  if (resource.error) return bladPobierania(resource.error.text, retry, key + "|blad");
  return ladowanie("Wczytuję " + label + "…", key + "|ladowanie");
}

function printerBadgeTone(tone) {
  return tone === "neutralne" ? "neutralna" : tone;
}

function printerAction(context) {
  otworzOknoAkcji(Object.assign({ serwer: PRINTER_SERVER, kicker: "Drukarka", ostrzezenia: [], fakty: [], coSieStanie: [] }, context));
}

function printerButton(key, text, description, onClick, variant) {
  return h("button", { type: "button", klasa: ["przycisk okno-przycisk przycisk-maly", variant || "przycisk-obrys"], klucz: key, opis: description, onclick: onClick }, text);
}

/* Stan w liczniku: kolor z ikoną i tekstem (nie sam kolor), zgodnie z tonami plakietek. */
function printerStatValue(text, tone) {
  const known = IKONY_POZIOMU[tone] ? tone : "neutralna";
  return h("span", { klasa: "printer-stan printer-stan-" + known }, ikona(IKONY_POZIOMU[known]), text);
}

/* ---------- Stan ---------- */
function printerLoadStatus(force) {
  printerFetch(printerState.status, () => printerClient.status(), force, PRINTER_STATUS_MAX_AGE_MS);
  printerFetch(printerState.history, () => printerClient.statusHistory(24), force, PRINTER_HISTORY_MAX_AGE_MS);
}

function printerMarkerRow(marker, index) {
  const level = printerMarkerLevel(marker);
  const name = String(marker.name);
  return h("li", { klasa: "printer-material printer-material-" + level.tone, klucz: "printer|material|" + index + "|" + name },
    h("span", { klasa: "printer-material-nazwa" }, name),
    h("span", { klasa: "printer-material-pasek" }, miernik({ wartosc: level.percent === null ? NaN : level.percent, maks: 100, poziom: level.tone, progi: [level.threshold], gruby: true,
      etykieta: name + ": " + (level.percent === null ? "poziom nieznany" : level.percent + "%") })),
    h("span", { klasa: "printer-material-wartosc" }, level.percent === null ? "—" : level.percent + "%"),
    level.tone === "ok" ? null : h("span", { klasa: "printer-material-plakietka" }, plakietka(printerBadgeTone(level.tone), level.text,
      level.tone === "neutralne" ? "Drukarka nie podaje poziomu tego materiału." : "Poziom poniżej progu " + level.threshold + "%.")));
}

function printerMarkersBlock(status) {
  const groups = printerMarkerGroups(status.markers);
  return blok({ klucz: "printer-materialy", tytul: "Materiały", podtytul: "Tonery, bębny, pas i utrwalacz według drukarki (IPP)." },
    groups.length ? h("div", { klasa: "printer-siatka", klucz: "printer|materialy" }, groups.map((g) => h("section", { klasa: "printer-grupa", klucz: "printer|grupa|" + g.kind, "aria-labelledby": "printer-grupa-" + g.kind },
      h("h3", { klasa: "printer-grupa-tytul", id: "printer-grupa-" + g.kind }, g.label),
      h("ul", { klasa: "printer-materialy" }, g.markers.map(printerMarkerRow)))))
      : pustyKomunikat("Drukarka nie podała poziomów materiałów.", "info"));
}

function printerTraysBlock(status) {
  const trays = printerList(status.trays, "trays").filter((t) => t && typeof t === "object");
  return blok({ klucz: "printer-podajniki", tytul: "Podajniki" },
    tabela({
      id: "printer-tabela-podajnikow", rejestr: "printerPodajniki", etykieta: "Podajniki papieru", zaznaczanie: false,
      kolumny: [{ id: "nazwa", naglowek: "Podajnik", glowna: true }, { id: "format", naglowek: "Format" }, { id: "rodzaj", naglowek: "Rodzaj", priorytet: 2 }, { id: "poziom", naglowek: "Poziom", klasa: "printer-kol-poziom" }],
      wiersze: trays.map((t, index) => {
        const level = printerTrayLevel(t);
        return {
          klucz: String(t.id || index),
          komorki: {
            nazwa: { tresc: h("span", { klasa: "tabela-nazwa-wiersza" }, String(t.name || t.id || "Podajnik " + (index + 1))) },
            format: printerMediaLabel(t.media), rodzaj: printerMediaTypeLabel(t.type),
            poziom: { tresc: h("span", { klasa: "printer-poziom" },
              h("span", { klasa: "printer-poziom-pasek" }, miernik({ wartosc: level.percent === null ? NaN : level.percent, maks: 100, poziom: level.tone, progi: [10],
                etykieta: "Papier: " + (level.percent === null ? "poziom nieznany" : level.percent + "%") })),
              h("span", { klasa: "printer-poziom-wartosc" }, level.percent === null ? "—" : level.percent + "%"),
              level.tone === "ok" || level.tone === "neutralne" ? null : h("span", { klasa: "printer-poziom-plakietka" }, plakietka(level.tone, level.text, "Poziom papieru poniżej 10%."))) },
          },
        };
      }),
      pusty: "Drukarka nie podała stanu podajników.",
    }));
}

function printerAlertsBlock(status) {
  const alerts = printerList(status.alerts, "alerts").filter((a) => a && typeof a.message === "string");
  const reasons = printerActiveReasons(status.state_reasons);
  const items = alerts.map((a, index) => h("li", { klasa: "printer-alarm printer-alarm-" + (a.severity === "critical" ? "krytyczne" : "uwaga"), klucz: "printer|alarm|" + (a.id || index) },
    plakietka(a.severity === "critical" ? "krytyczne" : "uwaga", a.severity === "critical" ? "Krytyczny" : "Ostrzeżenie", null),
    h("span", { klasa: "printer-alarm-tekst" }, a.message), a.since ? h("span", { klasa: "k-maly printer-alarm-czas" }, "od " + czasZWiekiem(a.since)) : null))
    .concat(reasons.map((r) => h("li", { klasa: "printer-alarm printer-alarm-" + (IKONY_POZIOMU[r.tone] ? r.tone : "neutralna"), klucz: "printer|powod|" + r.raw },
      plakietka(r.tone, r.text, "Powód stanu zgłoszony przez drukarkę: " + r.raw + "."), h("span", { klasa: "mono printer-alarm-tekst" }, r.raw))));
  return blok({ klucz: "printer-alarmy", tytul: "Alarmy" },
    items.length ? h("ul", { klasa: "printer-lista" }, items) : pustyKomunikat("Brak alarmów i ostrzeżeń drukarki.", "ok"));
}

/* Skanowanie ma osobną stronę „Skaner” (`#/skaner`): możliwości skanera, formularz skanu, zeskanowane dokumenty i magazyn. */
function printerScannerBlock() {
  return blok({ klucz: "printer-skaner", tytul: "Skaner", podtytul: "Skanowanie na tej drukarce i zeskanowane dokumenty.", link: { tekst: "Otwórz skaner", adres: routeAddress("scanner") } });
}

function printerHistoryBlock() {
  const resource = printerState.history;
  const series = printerHistorySeries(resource.data);
  let content;
  if (resource.data === null) content = printerResourceState(resource, "historię stanu", () => printerFetch(resource, () => printerClient.statusHistory(24), true), "printer|historia");
  else if (series.times.length < 2) content = pustyKomunikat("Historia stanu jest jeszcze za krótka, żeby narysować wykres.", "info");
  else {
    const offline = series.offline.filter(Boolean).length;
    content = [
      wykres({
        klucz: "printer|wykres", tytul: "Najniższy poziom materiałów", opis: "Najniższy poziom spośród tonerów, bębnów i innych materiałów w kolejnych odczytach.",
        czasy: series.times, serie: [{ nazwa: "Poziom", wartosci: series.levels }], maks: 100, awarie: series.offline, prog: 15, nazwaProgu: "próg 15%",
        opisProgu: "Poniżej tego poziomu usługa zgłasza alarm.", format: (v) => (Number.isFinite(v) ? Math.round(v) + "%" : null), nazwaWartosci: "najniższy poziom",
        okres: "w ostatniej dobie", opisBraku: "brak odpowiedzi",
      }),
      h("p", { klasa: "k-maly", klucz: "printer|historia|podsumowanie" }, offline
        ? "Brak odpowiedzi w " + ilosc(offline, "odczycie", "odczytach", "odczytach") + " z " + series.times.length + "."
        : "Drukarka odpowiadała w każdym z " + series.times.length + " odczytów."),
    ];
  }
  return blok({ klucz: "printer-historia", tytul: "Historia doby" }, content);
}

function printerStatusView() {
  printerLoadStatus(false);
  const resource = printerState.status;
  const waiting = printerResourceState(resource, "stan drukarki", () => printerLoadStatus(true), "printer|stan");
  if (waiting) return { tresc: [waiting] };
  const status = resource.data;
  const state = printerStateLabel(status.state);
  const alerts = printerList(status.alerts, "alerts").length + printerActiveReasons(status.state_reasons).length;
  const pages = status.counters && Number.isFinite(status.counters.pages_total) ? liczba(status.counters.pages_total, 0) : null;
  return {
    statystyki: [
      { etykieta: "Łączność", wartosc: printerStatValue(status.online === false ? "Brak" : "Online", status.online === false ? "krytyczne" : "ok"), slowna: true, opis: "Czy usługa diagnostyki dostała odpowiedź drukarki przez komputer biurowy." },
      { etykieta: "Stan", wartosc: printerStatValue(state.text, state.tone), slowna: true, opis: "Stan drukarki według IPP (printer-state)." },
      { etykieta: "Alarmy", wartosc: printerStatValue(String(alerts), alerts > 0 ? "uwaga" : "ok"), opis: "Alarmy usługi i powody stanu zgłoszone przez drukarkę." },
      { etykieta: "Strony", wartosc: pages, opis: "Licznik wydrukowanych stron." },
    ],
    tresc: [
      status.online === false ? komunikat("krytyczne", "Komputer biurowy albo drukarka nie odpowiada. Wartości poniżej pochodzą z ostatniego udanego odczytu.") : null,
      resource.error ? komunikat("uwaga", "Nie udało się odświeżyć stanu: " + resource.error.text) : null,
      h("p", { klasa: "k-maly printer-odczyt", klucz: "printer|odczyt" }, "Odczyt: " + (czasZWiekiem(status.checked_at) || "nieznany") + "."),
      printerAlertsBlock(status), printerMarkersBlock(status), printerTraysBlock(status), printerHistoryBlock(), printerScannerBlock(),
    ],
  };
}

/* ---------- Kopie konfiguracji ---------- */
function printerLoadBackups(force) {
  printerFetch(printerState.backups, () => printerClient.backups(), force);
  printerFetch(printerState.checklist, () => printerClient.restoreChecklist(), force);
}

function printerAfterBackupChange() {
  printerFetch(printerState.backups, () => printerClient.backups(), true);
}

function printerBackupCreateContext() {
  return Object.assign({ tytul: "Zrobić kopię konfiguracji drukarki?", przycisk: "Zrób kopię", tytulSukcesu: "Kopia zapisana", tytulBledu: "Kopia się nie udała", poSukcesie: printerAfterBackupChange,
    fakty: [["Miejsce kopii", "sekrety serwera " + PRINTER_SERVER], ["Sprawdzenie", "skrót SHA-256"]],
    coSieStanie: ["Drukarka zapisze kopię ustawień w udziale komputera biurowego, a usługa pobierze plik na serwer i sprawdzi jego skrót SHA-256.", "Zapis kopii w drukarce trwa zwykle kilka minut."],
    ryzyko: { poziom: "niskie", powod: "kopia tylko odczytuje ustawienia drukarki." }, cofniecie: "Niepotrzebną kopię można usunąć z listy." }, PRINTER_ACTIONS.backupCreate());
}

function printerBackupRestoreContext(backup) {
  return Object.assign({ tytul: "Przywrócić konfigurację z kopii?", przycisk: "Przywróć", tytulSukcesu: "Konfiguracja przywrócona", tytulBledu: "Przywracanie się nie udało",
    poSukcesie: () => printerLoadStatus(true),
    fakty: [["Kopia", String(backup.name || backup.id)], ["Utworzono", dataGodzina(backup.created_at) || "—"], ["SHA-256", String(backup.sha256 || "—"), "mono"]],
    coSieStanie: ["Usługa odłoży plik kopii do udziału komputera biurowego i uruchomi przywracanie w drukarce.", "Drukarka uruchomi ponownie swoje usługi i przez kilka minut nie będzie drukować.",
      "Po powrocie usługa sprawdzi, czy drukarka odpowiada i czy logowanie administratora działa."],
    ostrzezenia: ["Bieżące ustawienia drukarki zostaną zastąpione ustawieniami z kopii.", "Ustawienia zależne od komputera biurowego sprawdź potem z listą kontrolną na tej karcie."],
    ryzyko: { poziom: "wysokie", powod: "przywracanie zastępuje wszystkie ustawienia drukarki i restartuje jej usługi." },
    cofniecie: "Częściowo: przed przywróceniem zrób kopię bieżących ustawień, żeby móc do nich wrócić." }, PRINTER_ACTIONS.backupRestore(backup.id));
}

function printerBackupDeleteContext(backup) {
  return Object.assign({ tytul: "Usunąć kopię konfiguracji?", przycisk: "Usuń", tytulSukcesu: "Kopia usunięta", tytulBledu: "Nie usunięto kopii", poSukcesie: printerAfterBackupChange,
    fakty: [["Kopia", String(backup.name || backup.id)], ["Utworzono", dataGodzina(backup.created_at) || "—"]],
    coSieStanie: ["Plik kopii zniknie z sekretów serwera, a wpis z rejestru kopii."],
    ryzyko: { poziom: "srednie", powod: "usunięta kopia nie posłuży już do przywrócenia drukarki." }, cofniecie: "Nie przez panel: usuniętej kopii nie da się odtworzyć." }, PRINTER_ACTIONS.backupDelete(backup.id));
}

function printerBackupsTable() {
  const resource = printerState.backups;
  const waiting = printerResourceState(resource, "listę kopii", () => printerFetch(resource, () => printerClient.backups(), true), "printer|kopie");
  if (waiting) return waiting;
  const backups = printerList(resource.data, "backups").filter((b) => b && typeof b.id === "string");
  return tabela({
    id: "printer-tabela-kopii", rejestr: "printerKopie", etykieta: "Kopie konfiguracji drukarki", zaznaczanie: false,
    kolumny: [{ id: "nazwa", naglowek: "Kopia", glowna: true }, { id: "utworzono", naglowek: "Utworzono" }, { id: "rozmiar", naglowek: "Rozmiar", liczba: true, priorytet: 2 },
      { id: "skrot", naglowek: "SHA-256", priorytet: 3 }, { id: "zrodlo", naglowek: "Źródło", priorytet: 2 }, { id: "akcje", naglowek: "Działania", akcja: true }],
    wiersze: backups.map((b) => ({
      klucz: b.id,
      komorki: {
        nazwa: { tresc: h("span", { klasa: "tabela-nazwa-wiersza" }, String(b.name || b.id)) },
        utworzono: dataGodzina(b.created_at) || "—",
        rozmiar: Number.isFinite(b.size) ? bajty(b.size) : null,
        skrot: { tresc: h("span", { klasa: "mono printer-skrot" }, String(b.sha256 || "—").slice(0, 12)), opis: b.sha256 ? "SHA-256: " + b.sha256 : null },
        zrodlo: printerBackupSource(b.source),
        akcje: { tresc: h("span", { klasa: "printer-rzad" },
          printerButton("printer|przywroc|" + b.id, "Przywróć", "Przywraca ustawienia drukarki z tej kopii po potwierdzeniu.", () => printerAction(printerBackupRestoreContext(b)), "przycisk-obrys printer-przycisk-ryzyko"),
          printerButton("printer|usun|" + b.id, "Usuń", "Usuwa tę kopię z serwera po potwierdzeniu.", () => printerAction(printerBackupDeleteContext(b)))) },
      },
    })),
    pusty: "Nie ma jeszcze żadnej kopii konfiguracji. Zrób pierwszą przyciskiem „Zrób kopię”.",
  });
}

function printerChecklistBlock() {
  const resource = printerState.checklist;
  const waiting = printerResourceState(resource, "listę kontrolną", () => printerFetch(resource, () => printerClient.restoreChecklist(), true), "printer|lista");
  const items = waiting ? [] : printerChecklistItems(resource.data);
  const done = items.filter((i) => printerState.checklistDone.has(i.id)).length;
  return blok({ klucz: "printer-lista-kontrolna", tytul: "Lista kontrolna", podtytul: "Po reinstalacji albo awarii komputera biurowego: konta, udziały, reguły zapory i przekierowania portów. Zaznaczenia zostają tylko w tej karcie przeglądarki." },
    waiting || (items.length ? [
      h("p", { klasa: "k-maly printer-postep", klucz: "printer|lista|postep", rola: "status" }, "Zrobione: " + done + " z " + items.length + "."),
      h("ol", { klasa: "printer-kroki", klucz: "printer|lista|kroki" }, items.map((item) => {
        const fieldId = "printer-krok-" + item.id.replace(/[^A-Za-z0-9_-]/g, "-");
        return h("li", { klasa: "printer-krok", klucz: "printer|krok|" + item.id },
          h("input", { type: "checkbox", id: fieldId, checked: printerState.checklistDone.has(item.id) ? true : null,
            onchange: (e) => { if (e.target.checked) printerState.checklistDone.add(item.id); else printerState.checklistDone.delete(item.id); printerRefresh(); } }),
          h("div", null, h("label", { for: fieldId, klasa: "printer-krok-tytul" }, item.title),
            item.details ? h("p", { klasa: "k-maly" }, item.details) : null,
            item.commands.length ? h("pre", { klasa: "printer-polecenia", tabindex: "0", "aria-label": "Polecenia kroku: " + item.title }, item.commands.join("\n")) : null));
      })),
    ] : pustyKomunikat("Usługa nie podała kroków listy kontrolnej.", "info")));
}

function printerBackupsView() {
  printerLoadBackups(false);
  return {
    akcjePasmaDodatkowe: [przyciskAkcji({ klucz: "printer|zrob-kopie", tekst: "Zrób kopię", dostepna: true, maly: false, wariant: "przycisk", ikona: "plus",
      opis: "Zapisuje kopię ustawień drukarki na serwerze po potwierdzeniu.", dziala: () => printerAction(printerBackupCreateContext()) })],
    tresc: [blok({ klucz: "printer-kopie", tytul: "Kopie" }, printerBackupsTable()), printerChecklistBlock()],
  };
}

/* ---------- Drukowanie ---------- */
function printerUploadDirectory() {
  const data = printerState.presets.data;
  return data && typeof data === "object" && !Array.isArray(data) && typeof data.upload_dir === "string" && data.upload_dir.startsWith("/") ? data.upload_dir : PRINTER_UPLOAD_DIR;
}

async function printerUpload(file) {
  const p = printerState.print;
  p.validation = null;
  p.uploadError = printerUploadError(file);
  if (p.uploadError) { printerRefresh(); return; }
  p.upload = { name: file.name, percent: 0 };
  printerRefresh();
  const result = await printerClient.upload(file, printerUploadDirectory(), (percent) => { if (p.upload) { p.upload.percent = percent; printerRefresh(); } });
  p.upload = null;
  // Uzgadnianie drzewa nie nadpisuje wartości pól, więc nowa ścieżka dostaje nowe pole (nowy klucz).
  if (result.ok && result.data && typeof result.data.sciezka === "string") Object.assign(p, { fileId: result.data.sciezka, fileVersion: p.fileVersion + 1, fileName: file.name, uploadError: null });
  else {
    p.uploadError = result.ok ? "Usługa nie podała ścieżki wysłanego pliku." : result.error.text;
    if (!result.ok) printerHandleError(result.error);
  }
  printerRefresh();
}

function printerPrintErrors() {
  const p = printerState.print;
  const errors = {};
  const pathError = printerServerPathError(p.fileId);
  if (pathError) errors.plik = pathError;
  if (!p.preset || !printerPresetGroups(printerState.presets.data).some((g) => g.presets.some((x) => x.id === p.preset))) errors.wariant = "Wybierz wariant wydruku.";
  const copies = printerCopies(p.copies);
  if (copies.error) errors.kopie = copies.error;
  return errors;
}

function printerSelectedPreset() {
  for (const g of printerPresetGroups(printerState.presets.data)) for (const preset of g.presets) if (preset.id === printerState.print.preset) return preset;
  return null;
}

function printerFocusFirstError(errors) {
  const order = [["plik", "printer-sciezka"], ["wariant", "printer-wariant"], ["kopie", "printer-kopie"]];
  const first = order.find(([name]) => errors[name]);
  const element = first ? document.getElementById(first[1]) : null;
  if (element) element.focus();
}

async function printerValidate() {
  const p = printerState.print;
  p.attempted = true;
  const errors = printerPrintErrors();
  if (Object.keys(errors).length) { printerRefresh(); printerFocusFirstError(errors); return; }
  p.validating = true;
  p.validation = null;
  printerRefresh();
  const result = await printerClient.validatePrint(p.fileId.trim(), p.preset, printerCopies(p.copies).value);
  p.validating = false;
  p.validation = result.ok
    ? { ok: result.data && result.data.ok !== false, warnings: printerList(result.data && result.data.warnings, "warnings").filter((w) => typeof w === "string" && w) }
    : { ok: false, error: result.error.text, warnings: [] };
  if (!result.ok) printerHandleError(result.error);
  printerRefresh();
}

function printerStartJob(data) {
  const details = printerActionDetails(data);
  const jobId = details.job_id;
  if (jobId === undefined || jobId === null) return;
  printerState.print.job = { id: jobId, info: printerJobInfo(details), error: null, checks: 0, failures: 0, polling: false };
  printerPollJob();
  printerRefresh();
}

function printerPollJob() {
  const job = printerState.print.job;
  if (!job || job.polling || job.info.final || job.checks >= PRINTER_JOB_MAX_CHECKS || job.failures >= 5) return;
  job.polling = true;
  setTimeout(async () => {
    job.polling = false;
    if (printerState.print.job !== job || !printerConnected()) return;
    const result = await printerClient.job(job.id);
    job.checks += 1;
    if (result.ok) Object.assign(job, { info: printerJobInfo(result.data), error: null });
    else {
      job.failures += 1;
      job.error = result.error.text;
      printerHandleError(result.error);
    }
    printerRefresh();
    printerPollJob();
  }, PRINTER_JOB_POLL_MS);
}

function printerPrintContext() {
  const p = printerState.print;
  const preset = printerSelectedPreset();
  const copies = printerCopies(p.copies).value;
  return Object.assign({ tytul: "Wydrukować plik?", przycisk: "Drukuj", tytulSukcesu: "Zlecenie wysłane", tytulBledu: "Nie wysłano zlecenia", poSukcesie: printerStartJob,
    fakty: [["Plik", p.fileId.trim(), "mono"], ["Wariant", preset ? preset.label : p.preset], ["Kopie", String(copies)], ["Kolor", "kolorowy"]],
    coSieStanie: ["Usługa wyśle plik do drukarki zleceniem IPP z ustawieniami wybranego wariantu.", "Drukarka zużyje papier i toner; stan zlecenia pojawi się pod formularzem."],
    ryzyko: { poziom: "niskie", powod: "wydruk nie zmienia ustawień drukarki." }, cofniecie: "Częściowo: zlecenie oczekujące można anulować na panelu drukarki." },
  PRINTER_ACTIONS.print(p.fileId.trim(), p.preset, copies));
}

function printerPrintSubmit() {
  const p = printerState.print;
  p.attempted = true;
  const errors = printerPrintErrors();
  if (Object.keys(errors).length) { printerRefresh(); printerFocusFirstError(errors); return; }
  printerAction(printerPrintContext());
}

function printerFieldMessage(id, text) {
  return text ? h("span", { klasa: "printer-pole-blad", id, klucz: id }, ikona("krytyczne"), text) : null;
}

function printerPrintForm() {
  const p = printerState.print;
  const errors = p.attempted ? printerPrintErrors() : {};
  const groups = printerPresetGroups(printerState.presets.data);
  const preset = printerSelectedPreset();
  const accept = Object.keys(PRINTER_FILE_TYPES).map((ext) => "." + ext).concat(Array.from(new Set(Object.values(PRINTER_FILE_TYPES)))).join(",");
  const described = (base, error) => [base, error ? base + "-blad" : null].filter(Boolean).join(" ");
  return h("form", { klasa: "printer-formularz", klucz: "printer|formularz", novalidate: true, "aria-label": "Zlecenie wydruku", onsubmit: (e) => { e.preventDefault(); printerPrintSubmit(); } },
    h("div", { klasa: "pole", klucz: "printer|pole|wyslij" },
      h("label", { for: "printer-plik" }, "Plik z komputera"),
      h("input", { type: "file", id: "printer-plik", accept, "aria-describedby": "printer-plik-podpowiedz", disabled: p.upload ? true : null,
        onchange: (e) => { const file = e.target.files && e.target.files[0]; if (file) printerUpload(file); } }),
      h("span", { klasa: "pole-podpowiedz printer-podpowiedz", id: "printer-plik-podpowiedz", opis: "Katalog druku: " + printerUploadDirectory() }, "PDF, JPEG albo TIFF, najwyżej 50 MB. Plik trafi do katalogu druku na serwerze " + PRINTER_SERVER + "."),
      p.upload ? h("p", { klasa: "ladowanie", rola: "status", klucz: "printer|wysylanie" }, h("span", { klasa: "ladowanie-kolko" }), "Wysyłam " + p.upload.name + "… " + p.upload.percent + "%") : null,
      p.uploadError ? h("p", { klasa: "pole-blad", rola: "alert", klucz: "printer|wysylanie|blad" }, ikona("krytyczne"), h("span", null, p.uploadError)) : null),
    h("div", { klasa: "pole", klucz: "printer|pole|sciezka" },
      h("label", { for: "printer-sciezka" }, "Plik na serwerze"),
      h("input", { type: "text", id: "printer-sciezka", klucz: "printer|sciezka|" + p.fileVersion, wartosc: p.fileId, autocomplete: "off", spellcheck: "false", "aria-invalid": errors.plik ? "true" : null,
        "aria-describedby": described("printer-sciezka-podpowiedz", errors.plik), oninput: (e) => { p.fileId = e.target.value; p.validation = null; p.fileName = null; } }),
      h("span", { klasa: "pole-podpowiedz printer-podpowiedz", id: "printer-sciezka-podpowiedz" }, p.fileName ? "Wysłano: " + p.fileName + "." : "Uzupełnia się po wysłaniu pliku; można też wpisać ścieżkę pliku wysłanego wcześniej."),
      printerFieldMessage("printer-sciezka-podpowiedz-blad", errors.plik)),
    h("div", { klasa: "pole", klucz: "printer|pole|wariant" },
      h("label", { for: "printer-wariant" }, "Wariant"),
      h("select", { id: "printer-wariant", "aria-invalid": errors.wariant ? "true" : null, "aria-describedby": errors.wariant ? "printer-wariant-blad" : null,
        onchange: (e) => { p.preset = e.target.value; p.validation = null; printerRefresh(); } },
      h("option", { value: "", selected: p.preset ? null : true, klucz: "printer|wariant|brak" }, "Wybierz wariant"),
      groups.map((g) => h("optgroup", { label: g.name, klucz: "printer|grupa-wariantow|" + g.name },
        g.presets.map((x) => h("option", { value: x.id, selected: x.id === p.preset ? true : null, klucz: "printer|wariant|" + x.id }, x.label))))),
      printerFieldMessage("printer-wariant-blad", errors.wariant)),
    h("div", { klasa: "pole", klucz: "printer|pole|kopie" },
      h("label", { for: "printer-kopie" }, "Liczba kopii"),
      h("input", { type: "text", id: "printer-kopie", inputmode: "numeric", wartosc: p.copies, autocomplete: "off", "aria-invalid": errors.kopie ? "true" : null,
        "aria-describedby": errors.kopie ? "printer-kopie-blad" : null, oninput: (e) => { p.copies = e.target.value; p.validation = null; } }),
      printerFieldMessage("printer-kopie-blad", errors.kopie)),
    preset ? h("dl", { klasa: "printer-fakty", klucz: "printer|wariant|opis", "aria-label": "Ustawienia wariantu " + preset.label },
      printerPresetSummary(preset).map(([label, value]) => [h("dt", { klucz: "printer|fakt|" + label + "|t" }, label), h("dd", { klucz: "printer|fakt|" + label + "|d" }, value)])) : null,
    h("div", { klasa: "printer-rzad printer-formularz-przyciski", klucz: "printer|formularz|przyciski" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", klucz: "printer|sprawdz", disabled: p.validating || p.upload ? true : null,
        opis: "Sprawdza w drukarce, czy przyjmie to zlecenie (Validate-Job). Niczego nie drukuje.", onclick: () => printerValidate() }, "Sprawdź"),
      h("button", { type: "submit", klasa: "przycisk okno-przycisk", klucz: "printer|drukuj", disabled: p.upload ? true : null, opis: "Otwiera okno potwierdzenia wydruku." }, "Drukuj")));
}

function printerValidationBlock() {
  const p = printerState.print;
  if (p.validating) return ladowanie("Sprawdzam zlecenie w drukarce…", "printer|sprawdzanie");
  const v = p.validation;
  if (!v) return null;
  if (v.error || !v.ok) return h("div", { klucz: "printer|sprawdzenie|blad" }, komunikat("krytyczne", v.error || "Drukarka nie przyjmie tego zlecenia.",
    v.warnings.length ? h("ul", { klasa: "printer-lista" }, v.warnings.map((w, i) => h("li", { klucz: "printer|uwaga|" + i }, w))) : null));
  return h("div", { klucz: "printer|sprawdzenie|ok" },
    h("p", { klasa: "okno-sukces", rola: "status" }, ikona("ok"), h("span", null, "Drukarka przyjmie to zlecenie.")),
    v.warnings.length ? komunikat("uwaga", "Uwagi drukarki:", h("ul", { klasa: "printer-lista" }, v.warnings.map((w, i) => h("li", { klucz: "printer|uwaga|" + i }, w)))) : null);
}

function printerJobBlock() {
  const job = printerState.print.job;
  if (!job) return null;
  const info = job.info;
  return blok({ klucz: "printer-zlecenie", tytul: "Zlecenie nr " + job.id },
    h("p", { klasa: "printer-rzad", rola: "status", klucz: "printer|zlecenie|stan" }, plakietka(info.tone, info.text, "Stan zlecenia w drukarce: " + info.name + "."),
      info.impressions !== null ? h("span", { klasa: "k-maly" }, "Strony gotowe: " + liczba(info.impressions, 0)) : null,
      !info.final && !job.error ? h("span", { klasa: "k-maly" }, "Odświeżam co 3 s.") : null),
    info.reasons.length ? h("ul", { klasa: "printer-lista", klucz: "printer|zlecenie|powody" }, info.reasons.map((r) => h("li", { klucz: "printer|zlecenie|powod|" + r.raw }, plakietka(r.tone, r.text, null), h("span", { klasa: "mono" }, r.raw)))) : null,
    job.error ? komunikat("uwaga", "Nie udało się odczytać stanu zlecenia: " + job.error) : null);
}

function printerPrintView() {
  printerFetch(printerState.presets, () => printerClient.presets(), false);
  const waiting = printerResourceState(printerState.presets, "warianty wydruku", () => printerFetch(printerState.presets, () => printerClient.presets(), true), "printer|warianty");
  return { tresc: [blok({ klucz: "printer-drukowanie", tytul: "Nowy wydruk", podtytul: "Kolor zawsze kolorowy. Wydruk wymaga potwierdzenia w oknie." }, waiting || [printerPrintForm(), printerValidationBlock()]), printerJobBlock()] };
}

/* ---------- Konfiguracja ---------- */
function printerLoadConfig(force) {
  printerFetch(printerState.groups, () => printerClient.configGroups(), force);
  printerFetch(printerState.configHistory, () => printerClient.configHistory(), force);
  const path = printerState.config.path;
  if (path) printerFetch(printerPage(path), () => printerClient.configPage(path), force);
}

function printerPage(path) {
  if (!printerState.pages.has(path)) printerState.pages.set(path, printerResource());
  return printerState.pages.get(path);
}

/* Wybór strony ustawień trafia do adresu (`?strona=`); zmiana adresu rysuje widok, a ten stosuje stronę (`printerApplyPage`). */
function printerSelectPage(path) {
  nawiguj(zParametrami(printerAddress("konfiguracja"), { strona: path }));
}

function printerApplyPage(path) {
  Object.assign(printerState.config, { path, values: {}, attempted: false, formNumber: printerState.config.formNumber + 1 });
  printerFetch(printerPage(path), () => printerClient.configPage(path), true);
}

function printerResetForm() {
  Object.assign(printerState.config, { values: {}, attempted: false, formNumber: printerState.config.formNumber + 1 });
  printerRefresh();
}

function printerAfterConfigChange() {
  const path = printerState.config.path;
  Object.assign(printerState.config, { values: {}, attempted: false, formNumber: printerState.config.formNumber + 1 });
  if (path) printerFetch(printerPage(path), () => printerClient.configPage(path), true);
  printerFetch(printerState.configHistory, () => printerClient.configHistory(), true);
}

function printerCurrentGroups() {
  return printerConfigGroups(printerState.groups.data);
}

function printerPageInfo(path) {
  for (const g of printerCurrentGroups()) for (const page of g.pages) if (page.path === path) return page;
  return null;
}

function printerPagesNav() {
  const resource = printerState.groups;
  const waiting = printerResourceState(resource, "grupy ustawień", () => printerFetch(resource, () => printerClient.configGroups(), true), "printer|grupy");
  if (waiting) return blok({ klucz: "printer-strony", tytul: "Strony" }, waiting);
  const groups = printerCurrentGroups();
  const current = printerState.config.path;
  // Od 900 px lista po lewej (nav); poniżej rozwijana lista nad formularzem (select). Oba widoki wybierają tę samą stronę.
  const picker = groups.length ? h("div", { klasa: "printer-strony-wybor", klucz: "printer|strony|wybor" },
    h("label", { for: "printer-strony-lista", klasa: "printer-etykieta" }, "Strona ustawień"),
    h("select", { id: "printer-strony-lista", klasa: "printer-kontrolka", onchange: (e) => { if (e.target.value) printerSelectPage(e.target.value); } },
      h("option", { value: "", selected: current ? null : true, klucz: "printer|strony|wybor|brak" }, "Wybierz stronę"),
      groups.map((g) => h("optgroup", { label: g.label, klucz: "printer|strony|wybor|" + g.id },
        g.pages.map((page) => h("option", { value: page.path, selected: page.path === current ? true : null, klucz: "printer|strony|wybor|" + page.path }, page.label + (page.locked ? " (tylko odczyt)" : ""))))))) : null;
  return blok({ klucz: "printer-strony", tytul: "Strony" }, picker, h("nav", { klasa: "printer-strony", "aria-label": "Strony ustawień drukarki", klucz: "printer|strony" },
    groups.length ? groups.map((g) => h("section", { klasa: "printer-strony-grupa", klucz: "printer|strony|" + g.id, "aria-labelledby": "printer-strony-" + g.id },
      h("h3", { klasa: "printer-grupa-tytul", id: "printer-strony-" + g.id }, g.label),
      h("ul", null, g.pages.map((page) => h("li", { klucz: "printer|strona|" + page.path },
        h("button", { type: "button", klasa: "printer-strona", "aria-current": page.path === current ? "true" : null, opis: page.path, onclick: () => printerSelectPage(page.path) },
          h("span", null, page.label), page.locked ? h("span", { klasa: "k-maly" }, "tylko odczyt") : null))))))
      : pustyKomunikat("Usługa nie podała grup ustawień.", "info")));
}

function printerFieldId(name) {
  return "printer-pole-" + name.replace(/[^A-Za-z0-9_-]/g, "-");
}

/* Pole „Możliwość edytowania przez użytkownika” razem z polem, którego dotyczy: mały checkbox w nagłówku tego samego wiersza, po prawej. */
function printerFlagControl(flag, ctx) {
  if (!flag) return null;
  const id = printerFieldId(flag.name);
  const disabled = ctx.locked || flag.readonly === true || flag.disabled === true;
  const checked = !!ctx.values[flag.name];
  return h("span", { klasa: "printer-flaga", klucz: ctx.key + "|flaga" },
    h("input", { type: "checkbox", id, checked: checked ? true : null, disabled: disabled ? true : null,
      onchange: (e) => ctx.set(flag.name, e.target.checked ? printerCheckboxValue(flag) : "") }),
    h("label", { for: id }, printerFieldLabel(flag)));
}

function printerFieldRow(row, ctx) {
  const field = row.field;
  const type = printerFieldType(field);
  const fieldId = printerFieldId(field.name);
  const label = printerFieldLabel(field);
  const error = ctx.errors[field.name];
  const errorId = fieldId + "-blad";
  const hintId = fieldId + "-opis";
  const hint = printerFieldHint(field);
  const disabled = ctx.locked || field.readonly === true || field.disabled === true;
  const key = ctx.formKey + "|" + field.name;
  const value = ctx.values[field.name];
  const describedBy = [hint ? hintId : null, error ? errorId : null].filter(Boolean).join(" ") || null;
  const common = { id: fieldId, disabled: disabled ? true : null, "aria-invalid": error ? "true" : null, "aria-describedby": describedBy };
  const flag = printerFlagControl(row.flag, Object.assign({}, ctx, { key }));
  const labelClass = ["printer-etykieta", ctx.technical ? "mono" : null];
  const hintNode = hint ? h("p", { klasa: "printer-opis", id: hintId, klucz: key + "|opis" }, hint) : null;
  if (type === "checkbox") {
    return h("div", { klasa: "printer-wiersz printer-wiersz-przelacznik", klucz: key },
      h("div", { klasa: "printer-wiersz-glowa" },
        h("label", { for: fieldId, klasa: labelClass }, label),
        h("input", Object.assign({ type: "checkbox", klasa: "printer-przelacznik", checked: value ? true : null, onchange: (e) => ctx.set(field.name, e.target.checked ? printerCheckboxValue(field) : "") }, common))),
      flag ? h("div", { klasa: "printer-wiersz-flaga" }, flag) : null, printerFieldMessage(errorId, error));
  }
  if (type === "radio") {
    return h("fieldset", { klasa: "printer-wiersz printer-wybor", klucz: key, "aria-describedby": describedBy },
      h("legend", { klasa: "printer-etykieta" }, label),
      h("div", { klasa: "printer-opcje" }, printerFieldOptions(field).map((o, index) => h("label", { klasa: "printer-opcja", klucz: key + "|" + o.value },
        h("input", { type: "radio", name: fieldId, id: fieldId + "-" + index, value: o.value, checked: o.value === value ? true : null, disabled: disabled ? true : null, onchange: () => ctx.set(field.name, o.value) }), o.label))),
      flag ? h("div", { klasa: "printer-wiersz-flaga" }, flag) : null, hintNode, printerFieldMessage(errorId, error));
  }
  let control;
  if (type === "select") {
    control = h("select", Object.assign({ klasa: "printer-kontrolka", onchange: (e) => ctx.set(field.name, e.target.value) }, common),
      printerFieldOptions(field).map((o) => h("option", { value: o.value, selected: o.value === value ? true : null, klucz: key + "|" + o.value }, o.label)));
  } else if (type === "textarea") {
    control = h("textarea", Object.assign({ klasa: "printer-kontrolka printer-tekst", rows: "4", wartosc: value, spellcheck: "false", oninput: (e) => { printerState.config.values[field.name] = e.target.value; } }, common));
  } else {
    control = h("input", Object.assign({ type: "text", klasa: "printer-kontrolka", inputmode: type === "number" ? "decimal" : null, wartosc: value, autocomplete: "off", spellcheck: "false",
      oninput: (e) => { printerState.config.values[field.name] = e.target.value; }, onchange: () => printerRefresh() }, common));
  }
  return h("div", { klasa: "printer-wiersz", klucz: key },
    h("div", { klasa: "printer-wiersz-glowa" }, h("label", { for: fieldId, klasa: labelClass }, label), flag),
    control, hintNode, printerFieldMessage(errorId, error));
}

function printerFormSections(layout, ctx) {
  const sections = layout.sections.map((section) => {
    const headingId = ctx.formKey.replace(/[^A-Za-z0-9_-]/g, "-") + "-sekcja-" + section.id;
    return h("section", { klasa: "printer-sekcja", klucz: ctx.formKey + "|sekcja|" + section.id, "aria-labelledby": headingId },
      h("h3", { klasa: "printer-sekcja-tytul", id: headingId }, section.title),
      h("div", { klasa: "printer-sekcja-pola" }, section.rows.map((row) => printerFieldRow(row, ctx))));
  });
  if (layout.technical.length) {
    const technicalErrors = layout.technical.some((row) => ctx.errors[row.field.name] || (row.flag && ctx.errors[row.flag.name]));
    sections.push(h("details", { klasa: "printer-zaawansowane", klucz: ctx.formKey + "|zaawansowane", open: technicalErrors ? true : null },
      h("summary", null, "Zaawansowane (pola techniczne)", h("span", { klasa: "printer-zaawansowane-liczba" }, String(layout.technical.length))),
      h("div", { klasa: "printer-sekcja-pola" }, layout.technical.map((row) => printerFieldRow(row, Object.assign({}, ctx, { technical: true }))))));
  }
  return sections;
}

function printerConfigApplyContext(path, fields, changes, label) {
  const byName = new Map(fields.map((f) => [f.name, f]));
  return Object.assign({ tytul: "Zapisać zmiany w drukarce?", przycisk: "Zapisz", tytulSukcesu: "Zmiany zapisane", tytulBledu: "Nie zapisano zmian", poSukcesie: printerAfterConfigChange,
    fakty: [["Strona", label], ["Adres strony", path, "mono"], ["Zmienione pola", String(Object.keys(changes).length)]],
    coSieStanie: Object.keys(changes).map((name) => {
      const field = byName.get(name);
      const fieldLabel = field && typeof field.label === "string" && field.label.trim() ? field.label.trim() : name;
      return fieldLabel + ": " + printerFieldDisplay(field, printerFieldInitial(field)) + " → " + printerFieldDisplay(field, changes[name]) + ".";
    }).concat(["Usługa zapisze stan sprzed zmiany w historii, zapisze formularz w drukarce i sprawdzi wynik ponownym odczytem."]),
    ryzyko: { poziom: "srednie", powod: "zmiana ustawień wpływa na pracę drukarki dla wszystkich użytkowników." }, cofniecie: "Tak: zmianę można cofnąć z historii zmian na tej karcie." },
  PRINTER_ACTIONS.configApply(path, changes));
}

function printerEditorBlock() {
  const path = printerState.config.path;
  if (!path) return blok({ klucz: "printer-edytor", tytul: "Ustawienia" }, pustyKomunikat("Wybierz stronę ustawień z listy.", "info"));
  const info = printerPageInfo(path);
  const label = info ? info.label : path;
  // Nagłówek strony: tytuł, pod nim ścieżka z urządzenia jako mała szara etykieta techniczna.
  const header = h("header", { klasa: "printer-edytor-naglowek", klucz: "printer|edytor|naglowek" },
    h("h2", { klasa: "k-h2", id: "printer-edytor-tytul" }, label), h("p", { klasa: "mono printer-sciezka-techniczna" }, path));
  const resource = printerPage(path);
  const waiting = printerResourceState(resource, "ustawienia strony", () => printerFetch(resource, () => printerClient.configPage(path), true), "printer|strona");
  const section = (...content) => h("section", { klasa: "blok printer-edytor", klucz: "blok|printer-edytor", "aria-labelledby": "printer-edytor-tytul" }, header, content);
  if (waiting) return section(waiting);
  const page = resource.data;
  const locked = (info && info.locked) || page.locked === true || page.read_only === true;
  const fields = printerVisibleFields(page);
  const values = {};
  for (const field of fields) values[field.name] = printerState.config.values[field.name] !== undefined ? printerState.config.values[field.name] : printerFieldInitial(field);
  const errors = printerFieldErrors(fields, values);
  const changes = printerConfigChanges(fields, values);
  const count = Object.keys(changes).length;
  const shownErrors = printerState.config.attempted ? errors : Object.fromEntries(Object.entries(errors).filter(([name]) => printerState.config.values[name] !== undefined));
  const apply = () => {
    printerState.config.attempted = true;
    if (Object.keys(errors).length) {
      printerRefresh();
      const first = fields.find((f) => errors[f.name]);
      const element = first ? document.getElementById(printerFieldId(first.name)) : null;
      if (element) element.focus();
      return;
    }
    printerAction(printerConfigApplyContext(path, fields, changes, label));
  };
  const formKey = "printer|formularz-ustawien|" + printerState.config.formNumber;
  const ctx = { formKey, values, errors: shownErrors, locked, technical: false, set: (name, value) => { printerState.config.values[name] = value; printerRefresh(); } };
  return section(
    locked ? komunikat("info", "Ta strona jest chroniona: ustawień sieci, adresu, resetu fabrycznego i oprogramowania nie zmienia się z panelu.") : null,
    resource.error ? komunikat("uwaga", "Nie udało się odświeżyć strony: " + resource.error.text) : null,
    fields.length ? h("form", { klasa: "printer-ustawienia", klucz: formKey, novalidate: true, "aria-label": "Ustawienia: " + label, onsubmit: (e) => { e.preventDefault(); apply(); } },
      printerFormSections(printerFormLayout(fields), ctx),
      locked ? null : h("div", { klasa: "printer-akcje", klucz: formKey + "|przyciski" },
        h("span", { klasa: ["printer-licznik", count ? "printer-licznik-zmiany" : null], rola: "status" }, printerChangesText(count)),
        h("div", { klasa: "printer-akcje-przyciski" },
          h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", disabled: count ? null : true, opis: "Przywraca wartości odczytane z drukarki.", onclick: printerResetForm }, "Przywróć wartości"),
          h("button", { type: "submit", klasa: "przycisk okno-przycisk", disabled: count ? null : true, opis: "Otwiera okno potwierdzenia zapisu w drukarce." }, "Zastosuj"))))
      : pustyKomunikat("Ta strona nie ma pól do edycji.", "info"));
}

function printerRevertContext(entry) {
  return Object.assign({ tytul: "Cofnąć zmianę ustawień?", przycisk: "Cofnij", tytulSukcesu: "Zmiana cofnięta", tytulBledu: "Nie cofnięto zmiany", poSukcesie: printerAfterConfigChange,
    fakty: [["Zmiana z", dataGodzina(entry.at) || "—"], ["Strona", entry.path || "—", "mono"], ["Pola", String(entry.changes.length)]],
    coSieStanie: entry.changes.map((c) => c.name + ": " + (c.after === null || c.after === undefined ? "puste" : String(c.after)) + " → " + (c.before === null || c.before === undefined ? "puste" : String(c.before)) + ".")
      .concat(["Usługa przywróci wartości sprzed tej zmiany i zapisze cofnięcie w historii."]),
    ryzyko: { poziom: "srednie", powod: "przywrócone wartości zastąpią bieżące ustawienia tej strony." }, cofniecie: "Tak: cofnięcie też trafia do historii i można je cofnąć." },
  PRINTER_ACTIONS.configRevert(entry.id));
}

function printerConfigHistoryBlock() {
  const resource = printerState.configHistory;
  const waiting = printerResourceState(resource, "historię zmian", () => printerFetch(resource, () => printerClient.configHistory(), true), "printer|historia-zmian");
  const entries = waiting ? [] : printerHistoryEntries(resource.data);
  return blok({ klucz: "printer-historia-zmian", tytul: "Historia zmian" }, waiting || tabela({
    id: "printer-tabela-historii", rejestr: "printerHistoria", etykieta: "Historia zmian ustawień drukarki", zaznaczanie: false,
    kolumny: [{ id: "kiedy", naglowek: "Kiedy", glowna: true }, { id: "strona", naglowek: "Strona", priorytet: 2 }, { id: "zmiany", naglowek: "Zmiany", szeroka: true }, { id: "kto", naglowek: "Kto", priorytet: 3 }, { id: "akcje", naglowek: "Działania", akcja: true }],
    wiersze: entries.map((e) => ({
      klucz: e.id,
      komorki: {
        kiedy: { tresc: h("span", { klasa: "tabela-nazwa-wiersza" }, dataGodzina(e.at) || "—") },
        strona: { tresc: h("span", { klasa: "mono printer-sciezka" }, e.path || "—") },
        zmiany: { tresc: h("ul", { klasa: "printer-zmiany" }, e.changes.map((c) => h("li", { klucz: "printer|zmiana|" + e.id + "|" + c.name },
          h("span", { klasa: "mono" }, c.name), ": ", c.before === null || c.before === undefined ? "puste" : String(c.before), " → ", c.after === null || c.after === undefined ? "puste" : String(c.after)))) },
        kto: e.actor || "—",
        akcje: { tresc: e.reverted ? plakietka("neutralna", "Cofnięta", "Ta zmiana została już cofnięta.") : printerButton("printer|cofnij|" + e.id, "Cofnij", "Przywraca wartości sprzed tej zmiany po potwierdzeniu.", () => printerAction(printerRevertContext(e))) },
      },
    })),
    pusty: "Z panelu nie zmieniono jeszcze żadnych ustawień drukarki.",
  }));
}

function printerConfigView() {
  printerLoadConfig(false);
  return { tresc: [h("div", { klasa: "printer-konfiguracja", klucz: "printer|konfiguracja" }, printerPagesNav(), h("div", { klasa: "printer-konfiguracja-tresc" }, printerEditorBlock())), printerConfigHistoryBlock()] };
}

/* ---------- Hasło administratora ---------- */
function printerPasswordContext() {
  return Object.assign({ tytul: "Zmienić hasło administratora drukarki?", przycisk: "Zmień hasło", tytulSukcesu: "Hasło zmienione", tytulBledu: "Nie zmieniono hasła",
    poSukcesie: () => printerFetch(printerState.password, () => printerClient.passwordStatus(), true),
    fakty: [["Nowe hasło", "losowe, co najmniej 20 znaków"], ["Zapis", "sekrety serwera " + PRINTER_SERVER]],
    coSieStanie: ["Usługa wygeneruje nowe hasło, ustawi je w drukarce i sprawdzi logowanie.", "Dopiero po udanym logowaniu zapisze hasło w sekretach serwera."],
    ostrzezenia: ["Panel nie pokaże nowego hasła. Do strony drukarki loguje się odtąd usługa diagnostyki.", "Jeśli zmiana się nie uda, drukarka i serwer zachowają poprzednie hasło."],
    ryzyko: { poziom: "wysokie", powod: "błąd zapisu mógłby odciąć usługę od ustawień drukarki." }, cofniecie: "Nie: hasło zmienia się tylko na kolejne losowe tym samym przyciskiem." },
  PRINTER_ACTIONS.passwordChange());
}

function printerPasswordView() {
  const resource = printerState.password;
  printerFetch(resource, () => printerClient.passwordStatus(), false);
  const waiting = printerResourceState(resource, "stan hasła", () => printerFetch(resource, () => printerClient.passwordStatus(), true), "printer|haslo");
  const data = resource.data && typeof resource.data === "object" ? resource.data : {};
  return {
    tresc: [blok({ klucz: "printer-haslo", tytul: "Hasło administratora", podtytul: "Hasło logowania usługi do strony administracyjnej drukarki." },
      waiting || [
        h("dl", { klasa: "printer-fakty", klucz: "printer|haslo|fakty" },
          h("dt", null, "Hasło w sekretach"), h("dd", null, data.set === true ? plakietka("ok", "Ustawione", "Usługa ma zapisane hasło administratora.") : plakietka("uwaga", "Brak", "Usługa nie ma jeszcze zapisanego hasła administratora.")),
          h("dt", null, "Ostatnia zmiana"), h("dd", null, czasZWiekiem(data.changed_at) || "nieznana")),
        h("p", { klasa: "k-maly", klucz: "printer|haslo|opis" }, "Panel nie pokazuje hasła i nie przyjmuje go od użytkownika. Nowe hasło generuje usługa i zapisuje je w sekretach serwera."),
        h("p", { klasa: "printer-rzad", klucz: "printer|haslo|przyciski" }, przyciskAkcji({ klucz: "printer|zmien-haslo", tekst: "Zmień hasło", dostepna: true, maly: false, wariant: "przycisk-niebezpieczny",
          opis: "Ustawia nowe losowe hasło administratora drukarki po potwierdzeniu.", dziala: () => printerAction(printerPasswordContext()) })),
      ])],
  };
}

/* ---------- Widok karty ---------- */
/* Karty drukarki rysuje szkielet strony z rejestru tras (karta w adresie); wybrana strona ustawień jest w adresie jako `?strona=`. */
const PRINTER_TAB_RESOURCES = { stan: "status", kopie: "backups", drukowanie: "presets", konfiguracja: "groups", haslo: "password" };

function printerReload(tab) {
  if (tab === "stan") printerLoadStatus(true);
  else if (tab === "kopie") printerLoadBackups(true);
  else if (tab === "drukowanie") printerFetch(printerState.presets, () => printerClient.presets(), true);
  else if (tab === "konfiguracja") printerLoadConfig(true);
  else printerFetch(printerState.password, () => printerClient.passwordStatus(), true);
}

const PRINTER_TAB_VIEWS = { stan: printerStatusView, kopie: printerBackupsView, drukowanie: printerPrintView, konfiguracja: printerConfigView, haslo: printerPasswordView };

export function printerView(t) {
  const tab = PRINTER_TABS.includes(t && t.karta) ? t.karta : "stan";
  // Strona ustawień z adresu (`?strona=`): link i „wstecz” przeglądarki wracają do tej samej strony formularza.
  const wantedPage = tab === "konfiguracja" && t && t.parametry ? t.parametry.strona : null;
  if (wantedPage && wantedPage !== printerState.config.path) printerApplyPage(wantedPage);
  const base = {
    tytul: "Drukarka · " + PRINTER_TAB_LABELS[tab], kicker: "Urządzenia · Biuro", h1: "Drukarka", lead: "Stan, kopie konfiguracji, drukowanie i ustawienia drukarki biurowej.",
    refresh: () => printerReload(tab), freshness: { at: printerState[PRINTER_TAB_RESOURCES[tab]].fetchedAt || null, source: "manual", connected: printerConnected() },
    actions: { more: [{ id: "open-scanner", label: "Skaner", href: routeAddress("scanner"), opis: "Otwiera stronę Skaner: skanowanie i zeskanowane dokumenty." }] },
  };
  if (!printerConnected()) return Object.assign(base, { tresc: [komunikat("info", "Drukarka jest dostępna, gdy strona ma połączenie z usługą diagnostyki.")] });
  const content = PRINTER_TAB_VIEWS[tab]();
  return Object.assign(base, {
    statystyki: content.statystyki || null,
    akcjePasma: tablica(content.akcjePasmaDodatkowe),
    tresc: [h("div", { klasa: "printer-tresc", klucz: "printer|tresc|" + tab }, content.tresc)],
  });
}
