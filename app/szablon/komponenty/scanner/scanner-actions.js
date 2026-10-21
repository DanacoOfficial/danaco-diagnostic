import { app } from "../../wspolne/stale.js";
import { bajty } from "../../wspolne/formatowanie.js";
import { KOMUNIKATY_BLEDOW } from "../okno-naprawy/okno-naprawy.js";
import { confirmAction } from "../confirm/confirm.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";
import { SCANNER_ACTIONS } from "./scanner-api.js";
import { scannerClient, scannerHandleError } from "./scanner-data.js";
import { scannerColorLabel, scannerFormatLabel, scannerSourceLabel, scannerTarget } from "./scanner-model.js";

/* ---------- Skaner: czynności przez jedno okno potwierdzenia (`confirm`) ----------
   Skanowanie i przeniesienie skanów do kosza otwierają okno klocka `confirm` (czasownik, ryzyko, „Czy da się cofnąć”); dopiero po zgodzie okno woła usługę:
   `akcje/przygotuj` (token i ocena) i od razu `akcje/wykonaj`. Błąd usługi zostaje w oknie, a ten sam przycisk ponawia. Działania zbiorcze to jedno okno.
   Zgłoszenie do klocka `confirm`: ta sama pętla przygotuj → wykonaj jest też w karcie Drukarka (osobna kopia w pakiecie `printer`). */
function scannerActionError(error) {
  const code = error && error.code;
  const text = code && KOMUNIKATY_BLEDOW[code] ? KOMUNIKATY_BLEDOW[code] : error.text;
  return Object.assign(new Error(text), { code });
}

export async function scannerRunAction(action) {
  const prepared = await scannerClient.actionPrepare(action);
  if (!prepared.ok) { scannerHandleError(prepared.error); throw scannerActionError(prepared.error); }
  const data = prepared.data;
  if (!data || typeof data.token !== "string") throw new Error("Usługa nie przygotowała tej czynności.");
  if (data.wymaga_hasla === true) throw new Error("Ta czynność dotyka straży krytycznej i wymaga hasła Danaco Official. Wykonaj ją w oknie napraw");
  const done = await scannerClient.actionExecute(data.token);
  if (!done.ok) { scannerHandleError(done.error); throw scannerActionError(done.error); }
  return done.data;
}

/* Okno potwierdzenia czynności. Kontekst: tytul, przycisk, fakty, coSieStanie, ostrzezenia, ryzyko { poziom, powod }, odwracalne ("yes" | "partly" | "no") z cofniecie, danger, akcja i cel,
   poSukcesie (odpowiedź usługi). Zwraca obietnicę: true po wykonaniu, false po „Anuluj”. */
export function scannerConfirm(context) {
  const facts = (context.fakty || []).slice();
  if (context.coSieStanie && context.coSieStanie.length) facts.push(["Co się stanie", context.coSieStanie.join(" ")]);
  if (context.ostrzezenia && context.ostrzezenia.length) facts.push(["Uwaga", context.ostrzezenia.join(" ")]);
  let result = null;
  const level = context.ryzyko && context.ryzyko.poziom ? context.ryzyko.poziom : "srednie";
  return confirmAction({
    verb: context.przycisk, title: context.tytul, facts, danger: context.danger === true || level === "wysokie",
    risk: { level, reason: context.ryzyko ? context.ryzyko.powod : null }, reversible: { value: context.odwracalne || "no", note: context.cofniecie || null },
    onConfirm: async () => { result = await scannerRunAction({ akcja: context.akcja, cel: context.cel }); },
  }).then((confirmed) => {
    if (!confirmed) return false;
    app.dziennik.pobrano = 0;
    powiadom(result && typeof result.komunikat === "string" && result.komunikat ? result.komunikat : (context.tytulSukcesu || "Czynność została wykonana."), "ok");
    if (typeof context.poSukcesie === "function") context.poSukcesie(result);
    return true;
  });
}

export function scannerStartContext(form, onSuccess) {
  const feeder = form.source === "adf";
  return Object.assign({
    tytul: "Zeskanować dokument?", przycisk: "Skanuj", tytulSukcesu: "Skanowanie rozpoczęte", poSukcesie: onSuccess,
    fakty: [["Źródło", scannerSourceLabel(form.source)], ["Kolor", scannerColorLabel(form.color_mode)], ["Rozdzielczość", form.resolution_dpi + " dpi"], ["Format", scannerFormatLabel(form.document_format)],
      ["Dwustronnie", form.duplex ? "tak" : "nie"]],
    coSieStanie: [feeder ? "Włóż dokumenty do podajnika i sprawdź, czy prowadnice dotykają kartek." : "Połóż dokument na szybie skanera i zamknij pokrywę.",
      "Skanowanie działa w tle; w tym czasie nie da się zacząć drugiego skanu."],
    ryzyko: { poziom: "niskie", powod: "skaner tylko odczytuje dokument i zapisuje plik na serwerze, ustawienia drukarki się nie zmieniają." },
    odwracalne: "yes", cofniecie: "Zapisany skan można przenieść do kosza serwera.",
  }, SCANNER_ACTIONS.start(scannerTarget(form)));
}

/* Przeniesienie jednego albo kilku skanów do kosza serwera: jedno okno. */
export function scannerRemoveContext(scans, onSuccess) {
  const names = scans.map((s) => s.name);
  const total = scans.reduce((sum, s) => sum + (s.size || 0), 0);
  return Object.assign({
    tytul: names.length === 1 ? "Przenieść skan do kosza?" : "Przenieść skany do kosza (" + names.length + ")?", przycisk: "Do kosza", tytulSukcesu: "Skany w koszu", poSukcesie: onSuccess,
    fakty: [["Liczba skanów", String(names.length)], ["Rozmiar", bajty(total) || "0 B"], ["Skany", names.slice(0, 3).join(", ") + (names.length > 3 ? " i " + (names.length - 3) + " kolejnych" : "")]],
    coSieStanie: ["Pliki trafią do kosza serwera, a wpisy znikną z listy skanów."],
    ryzyko: { poziom: "niskie", powod: "skany zostają w koszu serwera do jego opróżnienia." },
    odwracalne: "partly", cofniecie: "Plik można przywrócić z kosza serwera, ale nie wróci on na tę listę skanów.", danger: true,
  }, SCANNER_ACTIONS.remove(names));
}
