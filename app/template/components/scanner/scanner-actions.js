// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { bajty } from "../../common/formatting.js";
import { confirmServerAction } from "../../common/confirm-server-action.js";
import { serverActionFromContext } from "../../common/server-action.js";
import { KOMUNIKATY_BLEDOW } from "../repair-window/repair-window.js";
import { SCANNER_ACTIONS } from "./scanner-api.js";
import { scannerClient, scannerHandleError } from "./scanner-data.js";
import { scannerColorLabel, scannerFormatLabel, scannerSourceLabel, scannerTarget } from "./scanner-model.js";

/* ---------- Skaner: czynności przez jedno okno potwierdzenia (`confirm`) ----------
   Skanowanie i przeniesienie skanów do kosza otwierają okno klocka `confirm` (czasownik, ryzyko, „Czy da się cofnąć”); dopiero po zgodzie okno woła usługę:
   `akcje/przygotuj` (token i ocena) i od razu `akcje/wykonaj`. Błąd usługi zostaje w oknie, a ten sam przycisk ponawia. Działania zbiorcze to jedno okno.
   Pętlę przygotuj → wykonaj i okno daje wspólny `confirmServerAction` (`common/confirm-server-action.js`); tu są tylko klient Skanera, teksty błędów i konteksty czynności. */
/* Okno potwierdzenia czynności. Kontekst: tytul, przycisk, fakty, coSieStanie, ostrzezenia, ryzyko { poziom, powod }, odwracalne ("yes" | "partly" | "no") z cofniecie, danger, akcja i cel,
   tytulSukcesu (tekst powiadomienia, gdy usługa nie podała komunikatu), poSukcesie (odpowiedź usługi). Zwraca obietnicę: true po wykonaniu, false po „Anuluj”. */
export function scannerConfirm(context) {
  return confirmServerAction(Object.assign({ client: scannerClient, errorTexts: KOMUNIKATY_BLEDOW, onError: scannerHandleError }, serverActionFromContext(context)));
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
