// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Własny stos historii tras aplikacji (czysta logika bez DOM; testy w node) ----------
   Stos pamięta 20 ostatnich tras: numer wpisu historii przeglądarki (`nr`), adres, tytuł i przewinięcie. „Wstecz” w szkielecie strony wraca do poprzedniej trasy
   z tego stosu, a gdy jej nie ma (wejście z linku, powiadomienia push albo e-maila alarmowego) — do rodzica z rejestru tras. Przyciski „wstecz” i „dalej”
   przeglądarki ustawiają bieżący wpis po numerze, więc stos zgadza się z historią przeglądarki. */
export const ROUTE_HISTORY_LIMIT = 20;

export function createRouteHistory(limit) {
  return { entries: [], index: -1, limit: limit || ROUTE_HISTORY_LIMIT };
}

/* Wejście na trasę. Nowy numer (nowa nawigacja) obcina wpisy „do przodu” i dopisuje wpis; znany numer (wstecz, dalej) tylko ustawia bieżący wpis.
   Ten sam numer z nowym adresem (zmiana adresu bez nowego wpisu przeglądarki, np. karta w adresie) podmienia wpis. */
export function recordVisit(history, entry) {
  const known = history.entries.findIndex((e) => e.nr === entry.nr);
  if (known >= 0) {
    history.entries[known] = Object.assign({}, history.entries[known], entry, { scroll: history.entries[known].scroll });
    history.index = known;
    return history;
  }
  history.entries = history.entries.slice(0, history.index + 1);
  history.entries.push(Object.assign({ scroll: 0 }, entry));
  if (history.entries.length > history.limit) history.entries = history.entries.slice(history.entries.length - history.limit);
  history.index = history.entries.length - 1;
  return history;
}

/* Przewinięcie bieżącego wpisu (zapamiętywane przy opuszczaniu strony). */
export function recordScroll(history, scroll) {
  const current = history.entries[history.index];
  if (current) current.scroll = Math.max(0, Math.round(scroll) || 0);
  return history;
}

export function currentEntry(history) {
  return history.entries[history.index] || null;
}

/* Poprzednia trasa ze stosu; `null`, gdy bieżąca jest pierwszą. */
export function previousEntry(history) {
  return history.index > 0 ? history.entries[history.index - 1] : null;
}

/* Ostatnio odwiedzone trasy bez bieżącej, od najnowszej, bez powtórzeń adresu (paleta Ctrl+K i menu przy „Wstecz”). */
export function recentEntries(history, max) {
  const seen = new Set();
  const result = [];
  const current = currentEntry(history);
  if (current) seen.add(current.address);
  for (let i = history.entries.length - 1; i >= 0 && result.length < (max || ROUTE_HISTORY_LIMIT); i -= 1) {
    const entry = history.entries[i];
    if (seen.has(entry.address)) continue;
    seen.add(entry.address);
    result.push(entry);
  }
  return result;
}

/* Adres, do którego prowadzi „Wstecz”: poprzednia trasa ze stosu albo rodzic z rejestru. */
export function backTarget(history, parentAddress) {
  const previous = previousEntry(history);
  return previous ? { address: previous.address, title: previous.title, fromHistory: true, scroll: previous.scroll } : { address: parentAddress, title: null, fromHistory: false, scroll: 0 };
}
