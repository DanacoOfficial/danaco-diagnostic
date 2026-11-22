// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy czynności serwera: pętla przygotuj → wykonaj bez DOM (wspolne/server-action.js) oraz okno potwierdzenia `confirmServerAction` (wspolne/confirm-server-action.js)
// z podmienionymi klockami `confirm` i `powiadomienie` (zastępuje kopie z printer-actions.js i scanner-actions.js, zgłoszenie wspólnego klocka czynności serwera).
import { test } from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import { SERVER_ACTION_TEXTS, runServerAction, serverActionDetails, serverActionError, serverActionFacts, serverActionFromContext, serverActionList, serverActionNotice } from "../../template/common/server-action.js";
import { normalizeConfirm } from "../../template/common/confirm-model.js";
import { app } from "../../template/common/stale.js";

const ZASLEPKI = { okna: [], powiadomienia: [] };
globalThis.__zaslepkiAkcjiSerwera = ZASLEPKI;
const MODULY = {
  "../components/confirm/confirm.js": "export const confirmAction = (spec) => new Promise((rozwiaz) => globalThis.__zaslepkiAkcjiSerwera.okna.push({ spec, rozwiaz }));",
  "../components/notification/notification.js": "export const powiadom = (tekst, rodzaj) => globalThis.__zaslepkiAkcjiSerwera.powiadomienia.push([tekst, rodzaj]);",
};
registerHooks({
  resolve(specyfikator, kontekst, dalej) {
    if (/\/confirm-server-action\.js(\?|$)/.test(kontekst.parentURL || "") && MODULY[specyfikator]) {
      return { url: "data:text/javascript," + encodeURIComponent(MODULY[specyfikator]), shortCircuit: true };
    }
    return dalej(specyfikator, kontekst);
  },
});
const { confirmServerAction } = await import("../../template/common/confirm-server-action.js");

/* Klient z kolejką odpowiedzi; zapisuje wywołania. */
function klient({ prepare = [], execute = [] } = {}) {
  const wywolania = [];
  const kolejka = (lista, nazwa) => (arg) => {
    wywolania.push([nazwa, arg]);
    const odp = lista.length ? lista.shift() : (nazwa === "prepare" ? { ok: true, data: { token: "t" + wywolania.length } } : { ok: true, data: { komunikat: "Zrobione." } });
    return Promise.resolve(typeof odp === "function" ? odp(arg) : odp);
  };
  return { wywolania, actionPrepare: kolejka(prepare, "prepare"), actionExecute: kolejka(execute, "execute") };
}

test("runServerAction: przygotowanie, potem wykonanie z tokenem; zwraca odpowiedź wykonania", async () => {
  const c = klient({ execute: [{ ok: true, data: { komunikat: "Kopia zapisana.", szczegoly: { id: 7 } } }] });
  const wynik = await runServerAction(c, { akcja: "printer.backup.create", cel: {} });
  assert.deepEqual(wynik, { komunikat: "Kopia zapisana.", szczegoly: { id: 7 } });
  assert.deepEqual(c.wywolania.map((w) => w[0]), ["prepare", "execute"]);
  assert.deepEqual(c.wywolania[0][1], { akcja: "printer.backup.create", cel: {} });
  assert.equal(c.wywolania[1][1], "t1");
});

test("runServerAction: opcja server dokłada nazwę serwera do czynności, bez niej czynność idzie bez zmian", async () => {
  const c = klient();
  await runServerAction(c, { akcja: "a", cel: { x: 1 } }, { server: "danaco-server" });
  assert.deepEqual(c.wywolania[0][1], { serwer: "danaco-server", akcja: "a", cel: { x: 1 } });
});

test("runServerAction: błąd przygotowania — onError dostaje błąd usługi, wyjątek ma kod i tekst z tablicy errorTexts", async () => {
  const bledy = [];
  const c = klient({ prepare: [{ ok: false, error: { code: "sesja-wygasla", text: "Z usługi." } }] });
  await assert.rejects(runServerAction(c, { akcja: "a", cel: {} }, { onError: (e) => bledy.push(e), errorTexts: { "sesja-wygasla": "Sesja wygasła. Zaloguj się ponownie." } }),
    (e) => e.message === "Sesja wygasła. Zaloguj się ponownie." && e.code === "sesja-wygasla");
  assert.deepEqual(bledy, [{ code: "sesja-wygasla", text: "Z usługi." }]);
  assert.deepEqual(c.wywolania.map((w) => w[0]), ["prepare"]);
});

test("runServerAction: błąd wykonania bez tekstu w tablicy zachowuje tekst usługi", async () => {
  const c = klient({ execute: [{ ok: false, error: { code: "printer_unavailable", text: "Drukarka nie odpowiada." } }] });
  await assert.rejects(runServerAction(c, { akcja: "a", cel: {} }, { errorTexts: { inny: "x" } }), (e) => e.message === "Drukarka nie odpowiada." && e.code === "printer_unavailable");
});

test("runServerAction: brak tokenu, czynność z hasłem i zły klient to błędy z jednoznacznym tekstem; wykonanie nie rusza", async () => {
  const bezTokenu = klient({ prepare: [{ ok: true, data: {} }] });
  await assert.rejects(runServerAction(bezTokenu, { akcja: "a" }), { message: SERVER_ACTION_TEXTS.notPrepared });
  const zHaslem = klient({ prepare: [{ ok: true, data: { token: "t", wymaga_hasla: true } }] });
  await assert.rejects(runServerAction(zHaslem, { akcja: "a" }), { message: SERVER_ACTION_TEXTS.needsPassword });
  assert.equal(SERVER_ACTION_TEXTS.needsPassword, "Ta czynność dotyczy chronionego obszaru serwera i wymaga hasła Danaco Official. Wykonaj ją w oknie napraw.");
  await assert.rejects(runServerAction(klient({ prepare: [{ ok: true, data: { token: "t", wymaga_hasla: true } }] }), { akcja: "a" }), { message: "Ta czynność dotyczy chronionego obszaru serwera i wymaga hasła Danaco Official. Wykonaj ją w oknie napraw." });
  assert.deepEqual(bezTokenu.wywolania.concat(zHaslem.wywolania).map((w) => w[0]), ["prepare", "prepare"]);
  await assert.rejects(runServerAction({}, { akcja: "a" }), /actionPrepare/);
  await assert.rejects(runServerAction(null, { akcja: "a" }), /actionExecute/);
});

test("serverActionError: kod z prototypu nie podmienia tekstu, brak tekstu daje tekst domyślny", () => {
  assert.equal(serverActionError({ code: "constructor", text: "Własny." }, {}).message, "Własny.");
  assert.equal(serverActionError({ code: "x" }, {}).message, SERVER_ACTION_TEXTS.failed);
  assert.equal(serverActionError(null).message, SERVER_ACTION_TEXTS.failed);
  assert.equal(serverActionError({ code: "x", text: "T." }, { x: "Z tablicy." }).code, "x");
});

test("serverActionDetails: pola szczegoly wygrywają, brak obiektu daje pusty obiekt", () => {
  assert.deepEqual(serverActionDetails({ komunikat: "A", id: 1, szczegoly: { id: 2, b: 3 } }), { komunikat: "A", id: 2, b: 3, szczegoly: { id: 2, b: 3 } });
  assert.deepEqual(serverActionDetails({ komunikat: "A" }), { komunikat: "A" });
  assert.deepEqual(serverActionDetails({ szczegoly: [1] }), { szczegoly: [1] });
  assert.deepEqual(serverActionDetails(null), {});
  assert.deepEqual(serverActionDetails("tekst"), {});
});

test("serverActionList wymaga czynności; action i actions są równoważne", () => {
  assert.deepEqual(serverActionList({ action: { akcja: "a" } }), [{ akcja: "a" }]);
  assert.deepEqual(serverActionList({ actions: [{ akcja: "a" }, { akcja: "b" }] }), [{ akcja: "a" }, { akcja: "b" }]);
  assert.throws(() => serverActionList({}), /co najmniej jednej/);
  assert.throws(() => serverActionList({ actions: [] }), /co najmniej jednej/);
  assert.throws(() => serverActionList(null), /co najmniej jednej/);
});

test("serverActionFacts dokłada „Co się stanie” i „Uwaga” po faktach, nie zmieniając listy wejściowej", () => {
  const fakty = [["Plik", "a.pdf", "mono"]];
  const wynik = serverActionFacts({ facts: fakty, effects: ["Jedno.", "Drugie."], warnings: ["Uwaga."] });
  assert.deepEqual(wynik, [["Plik", "a.pdf", "mono"], ["Co się stanie", "Jedno. Drugie."], ["Uwaga", "Uwaga."]]);
  assert.equal(fakty.length, 1);
  assert.deepEqual(serverActionFacts({}), []);
  assert.deepEqual(serverActionFacts({ effects: [], warnings: [] }), []);
});

test("serverActionNotice: komunikat usługi tylko przy jednej czynności, inaczej tekst sukcesu, inaczej domyślny", () => {
  assert.equal(serverActionNotice({ successMessage: "Gotowe" }, [{ komunikat: "Z usługi." }]), "Z usługi.");
  assert.equal(serverActionNotice({ successMessage: "Gotowe" }, [{ komunikat: "A." }, { komunikat: "B." }]), "Gotowe");
  assert.equal(serverActionNotice({ successMessage: "Gotowe" }, [{}]), "Gotowe");
  assert.equal(serverActionNotice({}, [{ komunikat: "" }]), SERVER_ACTION_TEXTS.done);
  assert.equal(serverActionNotice({}, [null]), SERVER_ACTION_TEXTS.done);
});

test("serverActionFromContext przenosi stary kontekst kart Drukarka i Skaner na opis okna", () => {
  const opis = serverActionFromContext({
    tytul: "Wydrukować plik?", przycisk: "Drukuj", tytulSukcesu: "Zlecenie wysłane", poSukcesie: () => {}, cel_opis: "plik.pdf",
    fakty: [["Plik", "plik.pdf"]], coSieStanie: ["Wyśle."], ostrzezenia: ["Papier."], ryzyko: { poziom: "niskie", powod: "bez zmian." }, odwracalne: "partly", cofniecie: "Anuluj zlecenie.",
    podglad: [{ label: "x", before: "1", after: "2" }], danger: true, akcja: "printer.print", cel: { file_id: "f" },
  });
  assert.deepEqual(opis.actions, [{ akcja: "printer.print", cel: { file_id: "f" } }]);
  assert.deepEqual([opis.verb, opis.title, opis.target, opis.successMessage, opis.danger], ["Drukuj", "Wydrukować plik?", "plik.pdf", "Zlecenie wysłane", true]);
  assert.deepEqual(opis.risk, { level: "niskie", reason: "bez zmian." });
  assert.deepEqual(opis.reversible, { value: "partly", note: "Anuluj zlecenie." });
  assert.deepEqual([opis.facts, opis.effects, opis.warnings], [[["Plik", "plik.pdf"]], ["Wyśle."], ["Papier."]]);
  assert.equal(typeof opis.onSuccess, "function");
  const zbiorczy = serverActionFromContext({ przycisk: "Usuń", akcje: [{ akcja: "a", cel: 1 }, { akcja: "a", cel: 2 }] });
  assert.equal(zbiorczy.actions.length, 2);
  assert.equal(zbiorczy.risk, undefined);
  assert.equal(zbiorczy.danger, false);
  // Opis przechodzi walidację klocka `confirm`.
  assert.equal(normalizeConfirm(Object.assign({}, zbiorczy, { facts: serverActionFacts(zbiorczy) })).verb, "Usuń");
});

/* ---- confirmServerAction ---- */
function otworz(spec) {
  ZASLEPKI.okna.length = 0;
  ZASLEPKI.powiadomienia.length = 0;
  const obietnica = confirmServerAction(spec);
  return { obietnica, okno: ZASLEPKI.okna[0] };
}

test("confirmServerAction nie woła usługi przed zgodą, a po anulowaniu zwraca false bez powiadomienia", async () => {
  const c = klient();
  const { obietnica, okno } = otworz({ client: c, action: { akcja: "a", cel: {} }, verb: "Zrób", title: "Zrobić?" });
  assert.equal(c.wywolania.length, 0);
  assert.equal(okno.spec.verb, "Zrób");
  okno.rozwiaz(false);
  assert.equal(await obietnica, false);
  assert.equal(ZASLEPKI.powiadomienia.length, 0);
  assert.equal(c.wywolania.length, 0);
});

test("confirmServerAction: po zgodzie jedna czynność, powiadomienie z komunikatem usługi, onSuccess z odpowiedzią i zerowanie pobrania dziennika", async () => {
  const c = klient({ execute: [{ ok: true, data: { komunikat: "Kopia zapisana." } }] });
  const odebrane = [];
  app.dziennik.pobrano = 123;
  const { obietnica, okno } = otworz({ client: c, action: { akcja: "a", cel: {} }, verb: "Zrób", successMessage: "Gotowe", onSuccess: (r) => odebrane.push(r) });
  await okno.spec.onConfirm();
  okno.rozwiaz(true);
  assert.equal(await obietnica, true);
  assert.deepEqual(ZASLEPKI.powiadomienia, [["Kopia zapisana.", "ok"]]);
  assert.deepEqual(odebrane, [{ komunikat: "Kopia zapisana." }]);
  assert.equal(app.dziennik.pobrano, 0);
});

test("confirmServerAction: fakty okna zawierają „Co się stanie” i „Uwaga”, ryzyko i cofnięcie przechodzą do klocka", async () => {
  const { obietnica, okno } = otworz({
    client: klient(), action: { akcja: "a", cel: {} }, verb: "Zrób", target: "cel", facts: [["A", "b"]], effects: ["Skutek."], warnings: ["Ostrzeżenie."],
    risk: { level: "wysokie", reason: "Powód." }, reversible: { value: "partly", note: "Częściowo." }, preview: [{ label: "x", before: "1", after: "2" }],
  });
  const opis = normalizeConfirm(okno.spec);
  assert.deepEqual(opis.facts, [["A", "b"], ["Co się stanie", "Skutek."], ["Uwaga", "Ostrzeżenie."]]);
  assert.deepEqual([opis.risk.level, opis.risk.reason, opis.danger], ["wysokie", "Powód.", true]);
  assert.deepEqual([opis.reversible.value, opis.reversible.note, opis.target, opis.preview.length], ["partly", "Częściowo.", "cel", 1]);
  okno.rozwiaz(false);
  await obietnica;
});

test("confirmServerAction: kilka czynności w jednym oknie, wynik zbiorczy i tekst sukcesu; po błędzie ponowienie wykonuje tylko niewykonane", async () => {
  let wykonania = 0;
  const c = klient({ execute: [{ ok: true, data: { n: 1 } }, { ok: false, error: { code: "blad", text: "Chwilowy błąd." } }, { ok: true, data: { n: 2 } }, { ok: true, data: { n: 3 } }] });
  c.actionExecute = ((oryginal) => (token) => { wykonania += 1; return oryginal(token); })(c.actionExecute);
  const odebrane = [];
  const { obietnica, okno } = otworz({ client: c, actions: [{ akcja: "a", cel: 1 }, { akcja: "a", cel: 2 }, { akcja: "a", cel: 3 }], verb: "Usuń", successMessage: "Usunięte", onSuccess: (r) => odebrane.push(r) });
  await assert.rejects(okno.spec.onConfirm(), { message: "Chwilowy błąd." });
  assert.equal(wykonania, 2);
  await okno.spec.onConfirm();
  assert.equal(wykonania, 4);
  const celeWykonanych = c.wywolania.filter((w) => w[0] === "prepare").map((w) => w[1].cel);
  assert.deepEqual(celeWykonanych, [1, 2, 2, 3]);
  okno.rozwiaz(true);
  assert.equal(await obietnica, true);
  assert.deepEqual(ZASLEPKI.powiadomienia, [["Usunięte", "ok"]]);
  assert.deepEqual(odebrane, [[{ n: 1 }, { n: 2 }, { n: 3 }]]);
});

test("confirmServerAction: onError i errorTexts są przekazywane do pętli, a opis bez czynności jest błędem", async () => {
  const bledy = [];
  const c = klient({ prepare: [{ ok: false, error: { code: "k", text: "Z usługi." } }] });
  const { obietnica, okno } = otworz({ client: c, action: { akcja: "a" }, verb: "Zrób", onError: (e) => bledy.push(e.code), errorTexts: { k: "Z tablicy." } });
  await assert.rejects(okno.spec.onConfirm(), { message: "Z tablicy." });
  assert.deepEqual(bledy, ["k"]);
  okno.rozwiaz(false);
  await obietnica;
  assert.throws(() => confirmServerAction({ client: klient(), verb: "Zrób" }), /co najmniej jednej/);
});
