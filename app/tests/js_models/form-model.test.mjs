// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy modelu formularza bez DOM: stan, walidacja przy opuszczeniu pola, licznik zmian, reset, zapis, podgląd zmian i ochrona przed utratą zmian (etap B3).
// Testy modelu formularza bez DOM: stan, walidacja przy opuszczeniu pola, licznik zmian, reset, zapis, podgląd zmian i ochrona przed utratą zmian (etap klocków widoków).
import { test } from "node:test";
import assert from "node:assert/strict";
import * as f from "../../template/common/form-model.js";
import * as guard from "../../template/common/leave-guard.js";
import { MESSAGES, pluralPl } from "../../template/common/labels.js";

const SECTIONS = () => [
  { id: "a", title: "Ogólne", fields: [
    { id: "name", type: "text", label: "Nazwa", required: true, maxLength: 10 },
    { id: "mail", type: "email", label: "E-mail" },
    { id: "port", type: "number", label: "Port", min: 1, max: 65535 },
    { id: "on", type: "switch", label: "Włączone" },
    { id: "mode", type: "select", label: "Tryb", options: [{ value: "a", label: "Tryb A" }, { value: "b", label: "Tryb B" }] },
    { id: "code", type: "text", label: "Kod", pattern: /^[A-Z]{3}$/, patternMessage: "Trzy wielkie litery." },
    { id: "own", type: "text", label: "Własne", validate: (v, all) => (v === all.name ? "Nie może być równe nazwie." : null) },
  ] },
];
const VALUES = { name: "alfa", mail: "", port: 587, on: true, mode: "a", code: "", own: "" };
const newForm = () => f.createForm("t", SECTIONS(), VALUES);

test("nowy formularz zna pola z sekcji, wartości zapisane i domyślne typu", () => {
  const form = f.createForm("t", SECTIONS(), { name: "x" });
  assert.deepEqual(f.formFieldList(form).map((x) => x.id), ["name", "mail", "port", "on", "mode", "code", "own"]);
  assert.deepEqual([form.values.name, form.values.port, form.values.on, form.values.mail], ["x", null, false, ""]);
  assert.equal(f.changeCount(form), 0);
});

test("licznik zmian liczy pola różne od zapisanych i znika po cofnięciu wpisu", () => {
  const form = newForm();
  f.inputField(form, "name", "beta");
  f.inputField(form, "port", 25);
  assert.deepEqual(f.changedIds(form), ["name", "port"]);
  assert.equal(f.changeCount(form), 2);
  f.inputField(form, "name", "alfa");
  assert.equal(f.changeCount(form), 1);
  assert.deepEqual(f.changedValues(form), { port: 25 });
  assert.equal(MESSAGES.changeCount(0), "Brak zmian");
  assert.deepEqual([1, 2, 4, 5, 12, 22, 25].map(MESSAGES.changeCount), ["1 zmiana", "2 zmiany", "4 zmiany", "5 zmian", "12 zmian", "22 zmiany", "25 zmian"]);
  assert.equal(pluralPl(112, "a", "b", "c"), "c");
});

test("walidacja: wymagane, e-mail, liczba z zakresem, długość, wzorzec i własna funkcja", () => {
  const form = newForm();
  f.inputField(form, "name", "  ");
  assert.equal(f.validateField(form, "name"), "To pole jest wymagane.");
  f.inputField(form, "name", "to jest za długa nazwa");
  assert.equal(f.validateField(form, "name"), "Najwyżej 10 znaków.");
  f.inputField(form, "mail", "to-nie-adres");
  assert.equal(f.validateField(form, "mail"), "Podaj poprawny adres e-mail.");
  f.inputField(form, "mail", "jan@danaco-group.pl");
  assert.equal(f.validateField(form, "mail"), null);
  f.inputField(form, "port", "abc");
  assert.equal(f.validateField(form, "port"), "Podaj liczbę.");
  f.inputField(form, "port", 0);
  assert.equal(f.validateField(form, "port"), "Wartość nie może być mniejsza niż 1.");
  f.inputField(form, "port", 70000);
  assert.equal(f.validateField(form, "port"), "Wartość nie może być większa niż 65535.");
  f.inputField(form, "code", "ab");
  assert.equal(f.validateField(form, "code"), "Trzy wielkie litery.");
  f.inputField(form, "code", "ABC");
  assert.equal(f.validateField(form, "code"), null);
  f.inputField(form, "name", "x");
  f.inputField(form, "own", "x");
  assert.equal(f.validateField(form, "own"), "Nie może być równe nazwie.");
  assert.equal(f.validateField(form, "nie-ma"), null);
});

test("błąd pojawia się dopiero po opuszczeniu pola, potem znika na bieżąco po poprawie", () => {
  const form = newForm();
  f.inputField(form, "name", "");
  assert.deepEqual(form.errors, {}, "przed opuszczeniem pola nie ma błędu");
  assert.equal(f.touchField(form, "name"), "To pole jest wymagane.");
  assert.equal(form.errors.name, "To pole jest wymagane.");
  f.inputField(form, "name", "ok");
  assert.deepEqual(form.errors, {}, "po odwiedzeniu pola poprawny wpis zdejmuje błąd od razu");
  assert.equal(f.errorCount(form), 0);
});

test("zapis: validateForm zwraca pierwsze błędne pole i oznacza wszystkie jako odwiedzone", () => {
  const form = newForm();
  f.inputField(form, "name", "");
  f.inputField(form, "mail", "zly");
  assert.equal(f.validateForm(form), "name");
  assert.equal(f.errorCount(form), 2);
  assert.equal(Object.keys(form.touched).length, 7);
  f.inputField(form, "name", "ok");
  f.inputField(form, "mail", "");
  assert.equal(f.validateForm(form), null);
  assert.equal(f.errorCount(form), 0);
});

test("pole tylko do odczytu i puste pole opcjonalne są poprawne", () => {
  const sections = [{ id: "s", title: "S", fields: [{ id: "ro", type: "text", label: "RO", required: true, readOnly: true }, { id: "opt", type: "email", label: "Opcja" }] }];
  const form = f.createForm("ro", sections, { ro: "", opt: "" });
  assert.equal(f.validateForm(form), null);
});

test("przywracanie cofa wartości, czyści błędy i zmienia generację pól", () => {
  const form = newForm();
  f.inputField(form, "name", "");
  f.touchField(form, "name");
  const generation = form.generation;
  f.resetForm(form);
  assert.deepEqual([form.values.name, form.errors, f.changeCount(form)], ["alfa", {}, 0]);
  assert.equal(form.generation, generation + 1);
});

test("zapis (commit) czyni bieżące wartości zapisanymi", () => {
  const form = newForm();
  f.inputField(form, "name", "beta");
  f.commitForm(form);
  assert.equal(f.changeCount(form), 0);
  assert.equal(form.initial.name, "beta");
  f.inputField(form, "name", "alfa");
  assert.deepEqual(f.changedValues(form), { name: "alfa" });
});

test("podgląd zmian: etykiety, opcje list i przełączniki; hasło ukryte", () => {
  const form = f.createForm("p", [{ id: "s", title: "S", fields: [{ id: "mode", type: "select", label: "Tryb", options: [{ value: "a", label: "Tryb A" }, { value: "b", label: "Tryb B" }] },
    { id: "on", type: "switch", label: "Włączone" }, { id: "pw", type: "password", label: "Hasło" }, { id: "n", type: "text", label: "Nazwa" }] }], { mode: "a", on: true, pw: "stare", n: "x" });
  f.inputField(form, "mode", "b");
  f.inputField(form, "on", false);
  f.inputField(form, "pw", "nowe");
  assert.deepEqual(f.formChangeRows(form).map((r) => [r.label, r.before, r.after]), [["Tryb", "Tryb A", "Tryb B"], ["Włączone", "włączone", "wyłączone"], ["Hasło", "••••••••", "••••••••"]]);
});

test("stan pamiętany między rysowaniami: wpisane wartości zostają, a bez zmian dane są odświeżane", () => {
  f.dropForm("sync");
  const form = f.ensureForm("sync", SECTIONS(), VALUES);
  assert.equal(f.ensureForm("sync", SECTIONS(), VALUES), form, "ten sam obiekt przy kolejnym rysowaniu");
  const generation = form.generation;
  f.ensureForm("sync", SECTIONS(), { ...VALUES, name: "z usługi" });
  assert.deepEqual([form.values.name, form.initial.name, form.generation], ["z usługi", "z usługi", generation + 1]);
  f.inputField(form, "name", "moje");
  f.ensureForm("sync", SECTIONS(), { ...VALUES, name: "znowu z usługi", port: 25 });
  assert.equal(form.values.name, "moje", "wpisana wartość nie jest nadpisywana");
  f.dropForm("sync");
});

test("ochrona przed utratą zmian: wpisy rejestru, pytanie i odrzucenie", () => {
  const form = newForm();
  guard.registerLeaveGuard("t", { dirty: () => f.changeCount(form) > 0, discard: () => f.resetForm(form) });
  assert.equal(guard.hasUnsavedChanges(), false);
  f.inputField(form, "name", "zmiana");
  assert.equal(guard.hasUnsavedChanges(), true);
  let asked = 0;
  let moved = 0;
  guard.setLeaveAsker((proceed) => { asked += 1; proceed(); });
  guard.askToLeave(() => { moved += 1; });
  assert.deepEqual([asked, moved, f.changeCount(form), guard.hasUnsavedChanges()], [1, 1, 0, false], "po zgodzie zmiany są odrzucone");
  f.inputField(form, "name", "znowu");
  guard.setLeaveAsker(() => {});
  guard.askToLeave(() => { moved += 1; });
  assert.deepEqual([moved, f.changeCount(form)], [1, 1], "bez zgody strona zostaje, zmiany zostają");
  guard.unregisterLeaveGuard("t");
  assert.equal(guard.hasUnsavedChanges(), false);
  guard.setLeaveAsker((proceed) => proceed());
});

test("opuszczenie pola przerysowuje formularz tylko wtedy, gdy zmienił się błąd pod polem", () => {
  const form = f.createForm("blur", SECTIONS(), { name: "Alfa", mail: "", port: 587 });
  // Poprawny wpis: błędu nie było i nie ma, więc ekran się nie zmienia (przycisk „Zastosuj” nie jest ruszany w połowie kliknięcia).
  f.inputField(form, "name", "Beta");
  assert.equal(f.touchChangesView(form, "name"), false);
  assert.equal(form.touched.name, true);
  // Wpis błędny w polu jeszcze nieodwiedzonym: błąd pojawia się dopiero przy opuszczeniu pola, więc przerysowanie jest potrzebne.
  f.inputField(form, "port", 99999);
  assert.equal(form.errors.port, undefined);
  assert.equal(f.touchChangesView(form, "port"), true);
  assert.ok(form.errors.port);
  // Ten sam błąd po ponownym opuszczeniu pola: bez zmiany.
  assert.equal(f.touchChangesView(form, "port"), false);
  // Pole odwiedzone ocenia się na bieżąco, więc poprawka zdejmuje błąd już przy wpisie, a opuszczenie pola nic nie zmienia.
  f.inputField(form, "port", 587);
  assert.equal(form.errors.port, undefined);
  assert.equal(f.touchChangesView(form, "port"), false);
});
