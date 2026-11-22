// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Powiadomienia (toast): scalanie identycznych, bez DOM (testy w Node) ----------
   Identyczne powiadomienie (ten sam tekst i ten sam rodzaj), które przychodzi w ciągu 5 s od poprzedniego, nie tworzy drugiego okienka: licznik rośnie („×2”, „×3”…),
   a czas wyświetlania liczy się od ostatniego zdarzenia. Np. Profil: „Wielkość tekstu zmieniona.” dwa razy pod rząd to jedno powiadomienie z „×2”. */
export const NOTICE_MERGE_WINDOW_MS = 5000;
export const NOTICE_DURATION_MS = { info: 7000, ok: 7000, blad: 12000 };

/* Rodzaj powiadomienia: „blad”, „ok” albo „info” (każda inna wartość to „info”). */
export function noticeKind(kind) {
  return kind === "blad" ? "blad" : (kind === "ok" ? "ok" : "info");
}

/* Czas wyświetlania w milisekundach dla rodzaju. */
export function noticeDuration(kind) {
  return NOTICE_DURATION_MS[noticeKind(kind)];
}

/* Znacznik licznika: pusty dla jednego zdarzenia, inaczej „×N”. */
export function noticeCountLabel(count) {
  return count > 1 ? "×" + count : "";
}

/* Zapisuje zdarzenie na liście aktywnych powiadomień (`entries`: { text, kind, count, firstAt, lastAt }). Zwraca { entry, merged }: `merged` jest prawdziwe, gdy zdarzenie
   dołączyło do istniejącego wpisu (ten sam tekst i rodzaj, ostatnie zdarzenie nie starsze niż okno scalania). Pusty tekst nie tworzy wpisu (zwraca null). */
export function registerNotice(entries, text, kind, now, windowMs = NOTICE_MERGE_WINDOW_MS) {
  const value = typeof text === "string" ? text : String(text === null || text === undefined ? "" : text);
  if (value.trim() === "") return null;
  const type = noticeKind(kind);
  const found = entries.find((entry) => entry.text === value && entry.kind === type && now - entry.lastAt <= windowMs);
  if (found) {
    found.count += 1;
    found.lastAt = now;
    return { entry: found, merged: true };
  }
  const entry = { text: value, kind: type, count: 1, firstAt: now, lastAt: now };
  entries.push(entry);
  return { entry, merged: false };
}

/* Usuwa wpis z listy aktywnych (po zniknięciu powiadomienia z ekranu). */
export function dropNotice(entries, entry) {
  const index = entries.indexOf(entry);
  if (index >= 0) entries.splice(index, 1);
}
