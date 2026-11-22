// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Edycja pliku konfiguracji: podgląd zmian do okna potwierdzenia (czysta logika bez DOM; testy w node) ----------
   Różnica wierszy dwóch treści (wspólny początek i koniec przycinane, środek porównywany najdłuższym wspólnym podciągiem wierszy) daje bloki zmian;
   z bloków powstają wiersze podglądu „było → będzie” dla `confirmAction` (`preview`) oraz krótkie podsumowanie „+N −M”. */
export const EDIT_PREVIEW_MAX_ROWS = 8;
export const EDIT_PREVIEW_MAX_TEXT = 240;
const EDIT_LCS_MAX_CELLS = 1000000;

export function editSplitLines(text) {
  const normalized = String(text === null || text === undefined ? "" : text).replace(/\r\n/g, "\n");
  if (normalized === "") return [];
  const lines = normalized.split("\n");
  if (lines[lines.length - 1] === "") lines.pop();
  return lines;
}

/* Bloki zmian: [{ oldStart, newStart (numery wierszy od 1), removed: [wiersze], added: [wiersze] }] w kolejności pliku. */
export function editLineChanges(before, after) {
  const a = editSplitLines(before);
  const b = editSplitLines(after);
  let head = 0;
  while (head < a.length && head < b.length && a[head] === b[head]) head += 1;
  let tail = 0;
  while (tail < a.length - head && tail < b.length - head && a[a.length - 1 - tail] === b[b.length - 1 - tail]) tail += 1;
  const middleA = a.slice(head, a.length - tail);
  const middleB = b.slice(head, b.length - tail);
  if (!middleA.length && !middleB.length) return [];
  if (middleA.length * middleB.length > EDIT_LCS_MAX_CELLS || !middleA.length || !middleB.length) {
    return [{ oldStart: head + 1, newStart: head + 1, removed: middleA, added: middleB }];
  }
  const n = middleA.length;
  const m = middleB.length;
  const width = m + 1;
  const table = new Int32Array((n + 1) * width);
  for (let i = n - 1; i >= 0; i -= 1) {
    for (let j = m - 1; j >= 0; j -= 1) {
      table[i * width + j] = middleA[i] === middleB[j] ? table[(i + 1) * width + j + 1] + 1 : Math.max(table[(i + 1) * width + j], table[i * width + j + 1]);
    }
  }
  const blocks = [];
  let current = null;
  let i = 0;
  let j = 0;
  const flush = () => { if (current) { blocks.push(current); current = null; } };
  while (i < n || j < m) {
    if (i < n && j < m && middleA[i] === middleB[j]) { flush(); i += 1; j += 1; continue; }
    if (!current) current = { oldStart: head + i + 1, newStart: head + j + 1, removed: [], added: [] };
    if (j >= m || (i < n && table[(i + 1) * width + j] >= table[i * width + j + 1])) { current.removed.push(middleA[i]); i += 1; } else { current.added.push(middleB[j]); j += 1; }
  }
  flush();
  return blocks;
}

export function editSummary(before, after) {
  const blocks = editLineChanges(before, after);
  let added = 0;
  let removed = 0;
  for (const block of blocks) { added += block.added.length; removed += block.removed.length; }
  return { added, removed, blocks: blocks.length };
}

function editClip(lines) {
  if (!lines.length) return "(brak wierszy)";
  const text = lines.join("\n");
  return text.length > EDIT_PREVIEW_MAX_TEXT ? text.slice(0, EDIT_PREVIEW_MAX_TEXT) + "…" : text;
}

function editBlockLabel(block) {
  if (!block.added.length) return block.removed.length === 1 ? "Usunięto wiersz " + block.oldStart : "Usunięto wiersze " + block.oldStart + "–" + (block.oldStart + block.removed.length - 1);
  return block.added.length === 1 ? "Wiersz " + block.newStart : "Wiersze " + block.newStart + "–" + (block.newStart + block.added.length - 1);
}

/* Wiersze podglądu dla okna potwierdzenia: jeden na blok zmian (najwyżej `max`), na końcu wiersz z liczbą pominiętych bloków. */
export function editPreviewRows(before, after, max) {
  const limit = Number.isFinite(max) ? max : EDIT_PREVIEW_MAX_ROWS;
  const blocks = editLineChanges(before, after);
  const rows = blocks.slice(0, limit).map((block, index) => ({ id: "blok-" + index, label: editBlockLabel(block), before: editClip(block.removed), after: editClip(block.added) }));
  if (blocks.length > limit) rows.push({ id: "pozostale", label: "Pozostałe zmiany", before: "—", after: (blocks.length - limit) + " bloków" });
  return rows;
}

/* Opis zmian dla czytnika i podpowiedzi pod polem: „+3 −1 w 2 miejscach”. */
export function editSummaryText(summary) {
  if (!summary.blocks) return "Bez zmian względem odczytu.";
  const places = summary.blocks === 1 ? "1 miejscu" : summary.blocks + " miejscach";
  return "+" + summary.added + " −" + summary.removed + " w " + places;
}
