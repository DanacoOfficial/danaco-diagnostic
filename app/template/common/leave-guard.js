// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Ochrona przed utratą zmian: rejestr niezapisanych formularzy (czysta logika bez DOM; testy w node) ----------
   Formularz rejestruje wpis ochrony (`dirty()` — czy ma niezapisane zmiany, `discard()` — odrzuć je). Zmiana strony przy niezapisanych zmianach pyta o potwierdzenie
   (zmiany adresu obsługuje `browser-history.js`, zamknięcie karty — `beforeunload`). Pytanie zadaje funkcja ustawiona przez klocek `form` (`setLeaveAsker`). */
const LEAVE_GUARDS = new Map();
let leaveAsker = (proceed) => proceed();

export function registerLeaveGuard(key, guard) {
  LEAVE_GUARDS.set(key, guard);
}

export function unregisterLeaveGuard(key) {
  LEAVE_GUARDS.delete(key);
}

export function hasUnsavedChanges() {
  for (const guard of LEAVE_GUARDS.values()) if (guard.dirty()) return true;
  return false;
}

export function discardUnsavedChanges() {
  for (const guard of LEAVE_GUARDS.values()) if (guard.dirty()) guard.discard();
}

export function setLeaveAsker(asker) {
  leaveAsker = asker;
}

/* Pyta o opuszczenie strony; `proceed` wywołuje się po zgodzie i odrzuceniu niezapisanych zmian (bez funkcji pytającej — od razu). */
export function askToLeave(proceed) {
  leaveAsker(() => { discardUnsavedChanges(); proceed(); });
}
