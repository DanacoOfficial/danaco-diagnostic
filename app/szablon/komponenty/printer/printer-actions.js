import { app } from "../../wspolne/stale.js";
import { bajty, dataGodzina } from "../../wspolne/formatowanie.js";
import { KOMUNIKATY_BLEDOW } from "../okno-naprawy/okno-naprawy.js";
import { confirmAction } from "../confirm/confirm.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";
import { PRINTER_ACTIONS, PRINTER_SERVER } from "./printer-api.js";
import { printerClient, printerData, printerHandleError, printerPageResource, printerReload } from "./printer-data.js";
import { printerFormChanges } from "./printer-model.js";

/* ---------- Drukarka: czynności przez jedno okno potwierdzenia (`confirm`) ----------
   Każda zmiana stanu otwiera okno klocka `confirm` (czasownik na przycisku, ryzyko, „Czy da się cofnąć”, „było → będzie”); dopiero po zgodzie okno woła usługę:
   `akcje/przygotuj` (token i ocena) i od razu `akcje/wykonaj`. Błąd usługi zostaje w oknie z komunikatem, a ten sam przycisk próbuje jeszcze raz.
   Działania zbiorcze (kilka kopii, kilka zleceń) to jedno okno i jedna pętla czynności. Zgłoszenie do klocka `confirm`: ta sama pętla przygotuj → wykonaj
   jest też w skanerze (osobna kopia w pakiecie `scanner`); wspólny `confirmServerAction` zastąpiłby obie. */
const PRINTER_RESULT_FALLBACK = "Czynność została wykonana.";

function printerActionError(error) {
  const code = error && error.code;
  const text = code && KOMUNIKATY_BLEDOW[code] ? KOMUNIKATY_BLEDOW[code] : error.text;
  return Object.assign(new Error(text), { code });
}

/* Przygotowanie i wykonanie jednej czynności serwera; zwraca odpowiedź usługi (`komunikat`, `szczegoly`). */
export async function printerRunAction(action) {
  const prepared = await printerClient.actionPrepare(action);
  if (!prepared.ok) { printerHandleError(prepared.error); throw printerActionError(prepared.error); }
  const data = prepared.data;
  if (!data || typeof data.token !== "string") throw new Error("Usługa nie przygotowała tej czynności.");
  if (data.wymaga_hasla === true) throw new Error("Ta czynność dotyka straży krytycznej i wymaga hasła Danaco Official. Wykonaj ją w oknie napraw");
  const done = await printerClient.actionExecute(data.token);
  if (!done.ok) { printerHandleError(done.error); throw printerActionError(done.error); }
  return done.data;
}

function printerDetailsText(data) {
  return data && typeof data.komunikat === "string" && data.komunikat ? data.komunikat : PRINTER_RESULT_FALLBACK;
}

/* Okno potwierdzenia czynności. Kontekst: tytul, przycisk (czasownik), fakty [[etykieta, wartość, "mono"?]], coSieStanie [zdania], ostrzezenia [zdania], ryzyko { poziom, powod },
   odwracalne ("yes" | "partly" | "no") z cofniecie (zdanie), podglad [{ label, before, after }], danger, akcje (lista { akcja, cel } wykonywana po kolei w jednym oknie),
   poSukcesie (odpowiedzi usługi). Zwraca obietnicę: true po wykonaniu, false po „Anuluj”. */
export function printerConfirm(context) {
  const actions = context.akcje || [{ akcja: context.akcja, cel: context.cel }];
  const facts = (context.fakty || []).slice();
  if (context.coSieStanie && context.coSieStanie.length) facts.push(["Co się stanie", context.coSieStanie.join(" ")]);
  if (context.ostrzezenia && context.ostrzezenia.length) facts.push(["Uwaga", context.ostrzezenia.join(" ")]);
  const results = [];
  const level = context.ryzyko && context.ryzyko.poziom ? context.ryzyko.poziom : "srednie";
  return confirmAction({
    verb: context.przycisk, title: context.tytul, target: context.cel_opis || null, facts, preview: context.podglad || [],
    danger: context.danger === true || level === "wysokie",
    risk: { level, reason: context.ryzyko ? context.ryzyko.powod : null },
    reversible: { value: context.odwracalne || "no", note: context.cofniecie || null },
    onConfirm: async () => {
      // Po błędzie ten sam przycisk ponawia tylko niewykonane czynności (wykonane zostają w `results`).
      for (let index = results.length; index < actions.length; index += 1) results.push(await printerRunAction(actions[index]));
    },
  }).then((confirmed) => {
    if (!confirmed) return false;
    // Dziennik napraw i czynności odczytuje się od nowa przy następnym wejściu.
    app.dziennik.pobrano = 0;
    powiadom(results.length === 1 ? printerDetailsText(results[0]) : (context.tytulSukcesu || PRINTER_RESULT_FALLBACK), "ok");
    if (typeof context.poSukcesie === "function") context.poSukcesie(results.length === 1 ? results[0] : results);
    return true;
  });
}

/* ---------- Konteksty czynności ---------- */
function printerAfterBackupChange() {
  printerReload(printerData.backups);
  printerReload(printerData.schedule);
}

export function printerBackupCreateContext() {
  return Object.assign({
    tytul: "Zrobić kopię konfiguracji drukarki?", przycisk: "Zrób kopię", tytulSukcesu: "Kopia zapisana", poSukcesie: printerAfterBackupChange,
    fakty: [["Miejsce kopii", "sekrety serwera " + PRINTER_SERVER], ["Sprawdzenie", "skrót SHA-256"]],
    coSieStanie: ["Drukarka zapisze kopię ustawień w udziale komputera biurowego, a usługa pobierze plik na serwer i sprawdzi jego skrót SHA-256.", "Zapis kopii w drukarce trwa zwykle kilka minut."],
    ryzyko: { poziom: "niskie", powod: "kopia tylko odczytuje ustawienia drukarki." }, odwracalne: "yes", cofniecie: "Niepotrzebną kopię można usunąć z listy.",
  }, PRINTER_ACTIONS.backupCreate());
}

export function printerBackupRestoreContext(backup) {
  return Object.assign({
    tytul: "Przywrócić konfigurację z kopii?", przycisk: "Przywróć", tytulSukcesu: "Konfiguracja przywrócona", poSukcesie: () => { printerReload(printerData.status); printerReload(printerData.groups); },
    fakty: [["Kopia", String(backup.name || backup.id)], ["Utworzono", dataGodzina(backup.createdAt) || "—"], ["SHA-256", String(backup.sha256 || "—"), "mono"]],
    coSieStanie: ["Usługa odłoży plik kopii do udziału komputera biurowego i uruchomi przywracanie w drukarce.", "Drukarka uruchomi ponownie swoje usługi i przez kilka minut nie będzie drukować.",
      "Po powrocie usługa sprawdzi, czy drukarka odpowiada i czy logowanie administratora działa."],
    ostrzezenia: ["Bieżące ustawienia drukarki zostaną zastąpione ustawieniami z kopii.", "Ustawienia zależne od komputera biurowego sprawdź potem z listą kontrolną na tej karcie."],
    ryzyko: { poziom: "wysokie", powod: "przywracanie zastępuje wszystkie ustawienia drukarki i restartuje jej usługi." },
    odwracalne: "partly", cofniecie: "Przed przywróceniem zrób kopię bieżących ustawień, żeby móc do nich wrócić.",
  }, PRINTER_ACTIONS.backupRestore(backup.id));
}

/* Usunięcie jednej albo kilku kopii: jedno okno, czynności po kolei. */
export function printerBackupDeleteContext(backups) {
  const list = Array.isArray(backups) ? backups : [backups];
  const total = list.reduce((sum, b) => sum + (b.size || 0), 0);
  return {
    tytul: list.length === 1 ? "Usunąć kopię konfiguracji?" : "Usunąć kopie konfiguracji (" + list.length + ")?", przycisk: "Usuń", tytulSukcesu: list.length === 1 ? "Kopia usunięta" : "Kopie usunięte", poSukcesie: printerAfterBackupChange,
    fakty: list.length === 1 ? [["Kopia", String(list[0].name || list[0].id)], ["Utworzono", dataGodzina(list[0].createdAt) || "—"]]
      : [["Liczba kopii", String(list.length)], ["Rozmiar", bajty(total) || "—"], ["Kopie", list.slice(0, 3).map((b) => b.name).join(", ") + (list.length > 3 ? " i " + (list.length - 3) + " kolejnych" : "")]],
    coSieStanie: [list.length === 1 ? "Plik kopii zniknie z sekretów serwera, a wpis z rejestru kopii." : "Pliki kopii znikną z sekretów serwera, a wpisy z rejestru kopii."],
    ryzyko: { poziom: "srednie", powod: "usunięta kopia nie posłuży już do przywrócenia drukarki." }, odwracalne: "no", cofniecie: "Usuniętej kopii nie da się odtworzyć.",
    akcje: list.map((b) => PRINTER_ACTIONS.backupDelete(b.id)), danger: true,
  };
}

export function printerPrintContext(print, preset, copies, onSuccess) {
  return Object.assign({
    tytul: "Wydrukować plik?", przycisk: "Drukuj", tytulSukcesu: "Zlecenie wysłane", poSukcesie: onSuccess,
    fakty: [["Plik", print.fileId.trim(), "mono"], ["Wariant", preset ? preset.label : print.preset], ["Kopie", String(copies)], ["Kolor", "kolorowy"]],
    coSieStanie: ["Usługa wyśle plik do drukarki zleceniem IPP z ustawieniami wybranego wariantu.", "Drukarka zużyje papier i toner; stan zlecenia pojawi się pod formularzem."],
    ryzyko: { poziom: "niskie", powod: "wydruk nie zmienia ustawień drukarki." }, odwracalne: "partly", cofniecie: "Zlecenie oczekujące można anulować na liście zleceń.",
  }, PRINTER_ACTIONS.print(print.fileId.trim(), print.preset, copies));
}

/* Anulowanie zleceń z kolejki (nowa czynność `printer.job.cancel`): jedno okno dla jednego albo kilku zleceń. */
export function printerJobCancelContext(jobs, onSuccess) {
  const names = jobs.slice(0, 3).map((j) => "#" + j.id + " " + j.name).join(", ") + (jobs.length > 3 ? " i " + (jobs.length - 3) + " kolejnych" : "");
  return Object.assign({
    tytul: jobs.length === 1 ? "Anulować zlecenie?" : "Anulować zlecenia (" + jobs.length + ")?", przycisk: "Anuluj zlecenie", tytulSukcesu: "Zlecenia anulowane", poSukcesie: onSuccess,
    fakty: [["Liczba zleceń", String(jobs.length)], ["Zlecenia", names]],
    coSieStanie: ["Usługa wyśle do drukarki polecenie Cancel-Job dla każdego zlecenia; strony już wydrukowane zostają w odbiorniku."],
    ryzyko: { poziom: "srednie", powod: "anulowane zlecenia trzeba wysłać do wydruku od nowa." }, odwracalne: "no", cofniecie: "Anulowanego zlecenia nie da się wznowić; wyślij plik ponownie.", danger: true,
  }, PRINTER_ACTIONS.jobCancel(jobs.map((j) => j.number !== null ? j.number : j.id)));
}

/* Zapis strony ustawień (formularz `form`): podgląd „było → będzie” dodaje klocek, tu tylko czynność i skutki. */
export function printerConfigApplyOptions(path, label, fields, onSuccess) {
  return {
    target: label, confirmTitle: "Zapisać zmiany w drukarce?", successMessage: "Zmiany zapisane w drukarce.",
    risk: { level: "srednie", reason: "zmiana ustawień wpływa na pracę drukarki dla wszystkich użytkowników." },
    reversible: { value: "yes", note: "Zmianę można cofnąć z osi czasu zmian na tej karcie; usługa zapisuje stan sprzed zmiany." },
    onApply: async (changed) => {
      await printerRunAction(PRINTER_ACTIONS.configApply(path, printerFormChanges(fields, changed)));
      if (typeof onSuccess === "function") onSuccess();
    },
  };
}

/* Cofnięcie zmiany z osi czasu. */
export function printerRevertContext(entry) {
  return Object.assign({
    tytul: "Cofnąć zmianę ustawień?", przycisk: "Cofnij zmianę", tytulSukcesu: "Zmiana cofnięta",
    poSukcesie: () => { printerReload(printerData.configHistory); if (entry.path) printerReload(printerPageResource(entry.path)); },
    fakty: [["Zmiana z", dataGodzina(entry.at) || "—"], ["Strona", entry.path || "—", "mono"], ["Pola", String(entry.changes.length)]],
    podglad: entry.changes.map((c) => ({ id: c.name, label: c.name, before: c.after === null || c.after === undefined ? "(puste)" : String(c.after), after: c.before === null || c.before === undefined ? "(puste)" : String(c.before) })),
    coSieStanie: ["Usługa przywróci wartości sprzed tej zmiany i zapisze cofnięcie w historii."],
    ryzyko: { poziom: "srednie", powod: "przywrócone wartości zastąpią bieżące ustawienia tej strony." }, odwracalne: "yes", cofniecie: "Cofnięcie też trafia do historii i można je cofnąć.",
  }, PRINTER_ACTIONS.configRevert(entry.id));
}

export function printerPasswordContext() {
  return Object.assign({
    tytul: "Zmienić hasło administratora drukarki?", przycisk: "Zmień hasło", tytulSukcesu: "Hasło zmienione", poSukcesie: () => printerReload(printerData.password),
    fakty: [["Nowe hasło", "losowe, co najmniej 20 znaków"], ["Zapis", "sekrety serwera " + PRINTER_SERVER]],
    coSieStanie: ["Usługa wygeneruje nowe hasło, ustawi je w drukarce i sprawdzi logowanie.", "Dopiero po udanym logowaniu zapisze hasło w sekretach serwera."],
    ostrzezenia: ["Panel nie pokaże nowego hasła. Do strony drukarki loguje się odtąd usługa diagnostyki.", "Jeśli zmiana się nie uda, drukarka i serwer zachowają poprzednie hasło."],
    ryzyko: { poziom: "wysokie", powod: "błąd zapisu mógłby odciąć usługę od ustawień drukarki." }, odwracalne: "no", cofniecie: "Hasło zmienia się tylko na kolejne losowe tym samym przyciskiem.",
  }, PRINTER_ACTIONS.passwordChange());
}

