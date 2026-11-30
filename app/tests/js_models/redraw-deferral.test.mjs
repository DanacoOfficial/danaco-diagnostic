// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy bramki przerysowania bez DOM: żądania w trakcie wciśnięcia przycisku myszy czekają na zwolnienie i idą raz, po kliknięciu (D-1.1, błąd pierwszego kliknięcia „Zastosuj”).
// Testy bramki przerysowania bez DOM: żądania w trakcie wciśnięcia przycisku myszy czekają na zwolnienie i idą raz, po kliknięciu (naprawa błędu pierwszego kliknięcia „Zastosuj”).
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRedrawGate } from "../../template/common/redraw-deferral.js";

/* Zegar próbny: zadania uruchamiane ręcznie w kolejności czasu. */
function fakeClock() {
  const tasks = [];
  let now = 0;
  let next = 1;
  return {
    setTimer: (fn, ms) => { const id = next++; tasks.push({ id, at: now + ms, fn }); return id; },
    clearTimer: (id) => { const i = tasks.findIndex((t) => t.id === id); if (i >= 0) tasks.splice(i, 1); },
    advance(ms) {
      now += ms;
      for (;;) {
        const due = tasks.filter((t) => t.at <= now).sort((a, b) => a.at - b.at || a.id - b.id)[0];
        if (!due) break;
        tasks.splice(tasks.indexOf(due), 1);
        due.fn();
      }
    },
    pending: () => tasks.length,
  };
}

function setup(limitMs) {
  const clock = fakeClock();
  const calls = [];
  const gate = createRedrawGate({ redraw: () => calls.push("redraw"), setTimer: clock.setTimer, clearTimer: clock.clearTimer, limitMs });
  return { clock, calls, gate };
}

test("bez wciśniętego wskaźnika przerysowanie idzie od razu", () => {
  const { calls, gate } = setup();
  assert.equal(gate.request(), true);
  assert.equal(gate.request(), true);
  assert.deepEqual(calls, ["redraw", "redraw"]);
});

test("w trakcie wciśnięcia żądania czekają, a po zwolnieniu idzie jedno przerysowanie w osobnym zadaniu", () => {
  const { clock, calls, gate } = setup();
  gate.press();
  assert.equal(gate.request(), false);
  assert.equal(gate.request(), false);
  assert.equal(gate.hasPending(), true);
  assert.deepEqual(calls, []);
  gate.release();
  // Zwolnienie samo nie przerysowuje: najpierw musi przyjść zdarzenie „click” tego samego kliknięcia.
  assert.deepEqual(calls, []);
  clock.advance(0);
  assert.deepEqual(calls, ["redraw"]);
  assert.equal(gate.hasPending(), false);
});

test("przerysowanie zrobione w obsłudze kliknięcia obejmuje zaległe żądanie", () => {
  const { clock, calls, gate } = setup();
  gate.press();
  gate.request();
  gate.release();
  // Obsługa „click” woła przerysowanie, zanim ruszy zadanie odroczone.
  gate.request();
  assert.deepEqual(calls, ["redraw"]);
  clock.advance(0);
  assert.deepEqual(calls, ["redraw"]);
});

test("zwolnienie bez zaległych żądań niczego nie przerysowuje", () => {
  const { clock, calls, gate } = setup();
  gate.press();
  gate.release();
  clock.advance(10);
  assert.deepEqual(calls, []);
  assert.equal(clock.pending(), 0);
});

test("brak zwolnienia: po limicie czasu zaległe przerysowanie idzie samo", () => {
  const { clock, calls, gate } = setup(2000);
  gate.press();
  gate.request();
  clock.advance(1999);
  assert.deepEqual(calls, []);
  assert.equal(gate.isPressed(), true);
  clock.advance(1);
  assert.deepEqual(calls, ["redraw"]);
  assert.equal(gate.isPressed(), false);
  assert.equal(gate.request(), true);
});

test("zwolnienie bez wciśnięcia (np. zdarzenie spoza okna) jest ignorowane, a kolejne wciśnięcie zaczyna od nowa", () => {
  const { clock, calls, gate } = setup();
  gate.release();
  gate.press();
  gate.press();
  gate.request();
  gate.release();
  clock.advance(0);
  assert.deepEqual(calls, ["redraw"]);
  assert.equal(clock.pending(), 0);
});

test("bramka wymaga funkcji redraw", () => {
  assert.throws(() => createRedrawGate({}), /redraw/);
});
