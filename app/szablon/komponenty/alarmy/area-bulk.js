import { app } from "../../wspolne/stale.js";
import { pluralPl } from "../../wspolne/labels.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { cyklTeraz } from "../../wspolne/komunikacja.js";
import { pobierzObszarZarzadzania } from "../../wspolne/zarzadzanie.js";
import { errorReason } from "../../wspolne/resource-model.js";
import { confirmAction } from "../confirm/confirm.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";

/* ---------- Działania zbiorcze w jednym oknie `confirm` (obszary serwera, Historia logowań, Terminale) ----------
   Osobny moduł od `area-kit.js`: korzysta z niego kilka pakietów widoków, a wspólny moduł dwóch pakietów trafia do programu głównego; `area-kit.js` udostępnia te funkcje
   dalej pod nazwami `areaBulkConfirm` i `areaNamesList`. Działania wykonują te same akcje usługi co pojedyncze okna, ale po jednym potwierdzeniu. */
const BULK_PREVIEW_ROWS = 8;
const BULK_NAMES_IN_WINDOW = 12;

/* Lista nazw do okna potwierdzenia: najwyżej kilkanaście, reszta jako „… i N kolejnych”. */
export function bulkNamesList(names) {
  const shown = names.slice(0, BULK_NAMES_IN_WINDOW).join(", ");
  return names.length > BULK_NAMES_IN_WINDOW ? shown + " … i " + (names.length - BULK_NAMES_IN_WINDOW) + " " + pluralPl(names.length - BULK_NAMES_IN_WINDOW, "kolejna", "kolejne", "kolejnych") : shown;
}

function bulkAfter() {
  cyklTeraz();
  setTimeout(() => cyklTeraz(), 2000);
  try { pobierzObszarZarzadzania(app.trasa, true); } catch (_) { /* odczyt obszaru odświeży się przy następnym rysowaniu */ }
  odswiezWidok();
}

/* Działanie zbiorcze w jednym oknie `confirm`. spec: { verb, title, noun ("kont" — dopełniacz liczby mnogiej do podsumowań), items: [{ id, label, skip (powód pominięcia albo null), change: { before, after }, run: () => Promise<{ ok, komunikat }> }],
   risk: { level, reason }, reversible: { value, note }, effects (teksty „co się stanie”), danger, concurrency (1–4), done (callback po sukcesie) }.
   Pozycje pominięte są wymienione w oknie; błędy zostają w oknie, a ponowna próba wykonuje tylko pozycje, które się nie udały. Zwraca obietnicę prawdy po wykonaniu. */
export function bulkConfirm(spec) {
  const todo = spec.items.filter((item) => !item.skip);
  const skipped = spec.items.filter((item) => item.skip);
  if (!todo.length) { powiadom(skipped.length ? "Żadna z zaznaczonych pozycji nie pozwala na tę czynność: " + skipped[0].skip : "Nic nie zaznaczono.", "info"); return Promise.resolve(false); }
  const finished = new Set();
  const workers = Math.max(1, Math.min(spec.concurrency || 1, 4));
  const facts = [["Obejmie", bulkNamesList(todo.map((item) => item.label))]];
  if (spec.effects && spec.effects.length) facts.push(["Co się stanie", spec.effects.join(" ")]);
  if (skipped.length) facts.push(["Pominie (" + skipped.length + ")", bulkNamesList(skipped.map((item) => item.label + " — " + item.skip))]);
  const preview = todo.filter((item) => item.change).slice(0, BULK_PREVIEW_ROWS).map((item) => ({ id: item.id, label: item.label, before: item.change.before, after: item.change.after }));
  return confirmAction({
    verb: spec.verb, title: spec.title, target: todo.length + " " + (spec.noun || "pozycji"), facts, preview, danger: spec.danger,
    risk: spec.risk, reversible: spec.reversible,
    onConfirm: async () => {
      const queue = todo.filter((item) => !finished.has(item.id));
      const failures = [];
      const worker = async () => {
        while (queue.length) {
          const item = queue.shift();
          let result;
          try { result = await item.run(); } catch (error) { result = { ok: false, komunikat: errorReason(error) }; }
          if (result && result.ok) finished.add(item.id); else failures.push(item.label + " — " + ((result && result.komunikat) || "błąd"));
        }
      };
      await Promise.all(Array.from({ length: workers }, worker));
      if (failures.length) throw new Error("nieudane " + failures.length + " z " + (failures.length + finished.size) + ": " + failures.slice(0, 3).join("; ") + (failures.length > 3 ? " …" : ""));
    },
  }).then((ok) => {
    if (ok) {
      powiadom(spec.verb + ": " + todo.length + " " + (spec.noun || "pozycji") + ".", "ok");
      bulkAfter();
      if (spec.done) spec.done();
    }
    return ok;
  });
}
