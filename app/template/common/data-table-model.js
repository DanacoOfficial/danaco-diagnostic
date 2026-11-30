// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Tabela danych: sortowanie, zaznaczanie i ruch fokusu bez DOM (testy w node) ----------
   Kolumna: { id, label, priority (1 — zawsze widoczna; 2–4 chowane od najwęższych ekranów), sortable, value (wiersz → wartość do sortowania), render (wiersz → węzeł), main, numeric }.
   Wiersz: obiekt z `id`. Sortowanie: wartości liczbowe jako liczby, tekst po polsku (z liczbami naturalnie), puste na końcu; cykl kliknięć w nagłówek: rosnąco → malejąco → bez sortowania. */
const TABLE_COLLATOR = new Intl.Collator("pl", { sensitivity: "base", numeric: true });

function tableCompare(a, b) {
  const aEmpty = a === null || a === undefined || a === "";
  const bEmpty = b === null || b === undefined || b === "";
  if (aEmpty || bEmpty) return aEmpty === bEmpty ? 0 : (aEmpty ? 1 : -1);
  if (typeof a === "number" && typeof b === "number") return a - b;
  return TABLE_COLLATOR.compare(String(a), String(b));
}

/* Posortowana kopia wierszy (stabilnie). Puste wartości zostają na końcu także przy sortowaniu malejącym. */
export function sortRows(rows, column, descending) {
  if (!column || typeof column.value !== "function") return rows.slice();
  const indexed = rows.map((row, index) => ({ row, index, value: column.value(row) }));
  indexed.sort((x, y) => {
    const xEmpty = x.value === null || x.value === undefined || x.value === "";
    const yEmpty = y.value === null || y.value === undefined || y.value === "";
    if (xEmpty || yEmpty) return tableCompare(x.value, y.value) || x.index - y.index;
    return (descending ? -tableCompare(x.value, y.value) : tableCompare(x.value, y.value)) || x.index - y.index;
  });
  return indexed.map((entry) => entry.row);
}

/* Kolejny stan sortowania po kliknięciu nagłówka kolumny `clickedId`: inna kolumna → rosnąco; ta sama: rosnąco → malejąco → brak. */
export function nextSort(current, clickedId) {
  if (!current || current.key !== clickedId) return { key: clickedId, descending: false };
  if (!current.descending) return { key: clickedId, descending: true };
  return { key: null, descending: false };
}

export function ariaSortValue(columnId, current) {
  if (!current || current.key !== columnId) return "none";
  return current.descending ? "descending" : "ascending";
}

/* Zaznaczanie wierszy: zbiór identyfikatorów. „Wszystkie” dotyczy wierszy widocznych (po filtrach). */
export function toggleRowSelection(selected, id) {
  const next = new Set(selected);
  if (next.has(id)) next.delete(id); else next.add(id);
  return next;
}

export function toggleAllRows(selected, rows) {
  const ids = rows.map((row) => row.id);
  const all = ids.length > 0 && ids.every((id) => selected.has(id));
  const next = new Set(selected);
  for (const id of ids) if (all) next.delete(id); else next.add(id);
  return next;
}

export function selectionState(selected, rows) {
  const count = rows.filter((row) => selected.has(row.id)).length;
  return count === 0 ? "none" : (count === rows.length ? "all" : "some");
}

/* Zaznaczone wiersze, które nadal są na liście (po odświeżeniu danych część mogła zniknąć). */
export function selectedRows(selected, rows) {
  return rows.filter((row) => selected.has(row.id));
}

/* Ruch fokusu między wierszami (↑ ↓ j k Home End): indeks docelowy albo -1, gdy nie ma dokąd. */
export function moveRowFocus(index, key, count) {
  if (count === 0) return -1;
  if (key === "Home") return 0;
  if (key === "End") return count - 1;
  const step = key === "ArrowDown" || key === "j" ? 1 : (key === "ArrowUp" || key === "k" ? -1 : 0);
  if (step === 0) return -1;
  const target = index + step;
  return target < 0 || target >= count ? -1 : target;
}

/* Wiersz rozwijany z adresu (`?row=`): tylko istniejący wiersz, inaczej brak. */
export function expandedRowId(rows, rowParam) {
  return rowParam && rows.some((row) => row.id === rowParam) ? rowParam : null;
}
