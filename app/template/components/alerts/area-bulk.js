// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { cyklTeraz } from "../../common/communication.js";
import { pobierzObszarZarzadzania } from "../../common/management.js";
import { errorReason } from "../../common/resource-model.js";
import { confirmAction } from "../confirm/confirm.js";
import { powiadom } from "../notification/notification.js";

/* Działania zbiorcze w jednym oknie `confirm` (osobny moduł od `area-kit.js`, bo używa go wiele pakietów; tam jako `areaBulkConfirm`). */
const BULK_PREVIEW_ROWS = 8;

/* Nazwy do okna potwierdzenia: najwyżej 12, reszta jako „… i N kolejnych”. */
export function bulkNamesList(names) {
  return names.slice(0, 12).join(", ") + (names.length > 12 ? " … i " + (names.length - 12) + " kolejnych" : "");
}

/* Po czynności na serwerze: unieważnia odczyty obszaru i pobiera je od razu (to samo robi dawne okno naprawy), potem odświeża widok. */
export function bulkAfter() {
  for (const wpis of Object.values(app.zarzadzanie)) wpis.pobrano = 0;
  cyklTeraz();
  setTimeout(() => cyklTeraz(), 2000);
  try { pobierzObszarZarzadzania(app.trasa, true); } catch (_) { /* odczyt obszaru odświeży się przy następnym rysowaniu */ }
  odswiezWidok();
}

/* spec: { verb, title, noun (dopełniacz liczby mnogiej: „kont”), items: [{ id, label, skip (powód pominięcia albo null), change: { before, after }, run: () => Promise<{ ok, komunikat }> }],
   risk: { level, reason }, reversible: { value, note }, effects (teksty „co się stanie”), danger, concurrency (1–4), done (po sukcesie) }.
   Pominięte pozycje są w oknie; błędy zostają w oknie, a ponowienie wykonuje tylko nieudane. Zwraca obietnicę prawdy po wykonaniu. */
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
