/* ---------- Przywracanie z kopii: model widoku (czysta logika bez DOM; testy w node: testy/modele_js/backup-restore-model.test.mjs) ----------
   Pakiet na żądanie „backup-restore”: moduły są sklejane w jeden skrypt, więc każda nazwa najwyższego poziomu ma przedrostek „br”.
   Dane pochodzą z operacji `kopie-*` (API `/api/backup-restore/*`): źródła, punkty (data, rozmiar, zawartość), drzewo punktu, podgląd, różnica, wyszukiwanie. */

export const BR_TABS = ["kopie", "przegladanie", "szukanie", "historia"];
export const BR_TAB_LABELS = { kopie: "Kopie", przegladanie: "Przeglądanie", szukanie: "Szukanie", historia: "Historia" };
export const BR_PERIODS = [{ id: "wszystkie", label: "Cały okres", days: null }, { id: "7", label: "7 dni", days: 7 }, { id: "14", label: "14 dni", days: 14 }, { id: "30", label: "30 dni", days: 30 }];
export const BR_MODES = [{ id: "obok", label: "Obok" }, { id: "na-miejsce", label: "Na miejsce" }];
export const BR_DAY_MS = 86400000;
export const BR_MATRIX_DAYS = 14;
export const BR_MIN_SEARCH_LENGTH = 2;
export const BR_MAX_SELECTION = 200;
export const BR_VEEAM = "veeam";

export function brTab(value) {
  return BR_TABS.includes(value) ? value : "kopie";
}

export function brPeriod(value) {
  return BR_PERIODS.find((p) => p.id === value) || BR_PERIODS[0];
}

export function brTimeMs(iso) {
  const t = Date.parse(iso || "");
  return Number.isFinite(t) ? t : null;
}

export function brSourceName(sources, id) {
  const found = (sources || []).find((s) => s && s.id === id);
  return found ? found.name : id || "—";
}

/* Filtr listy punktów: źródło, okres (dni wstecz od `nowMs`), tylko uszkodzone, tekst w nazwie źródła, zawartości, dacie albo identyfikatorze. */
export function brFilterPoints(points, filter, sources, nowMs) {
  const f = filter || {};
  const days = brPeriod(f.period).days;
  const text = String(f.text || "").trim().toLowerCase();
  return (points || []).filter((p) => {
    if (f.source && f.source !== "wszystkie" && p.source !== f.source) return false;
    if (f.corrupt && !p.corrupt) return false;
    if (days !== null) {
      const t = brTimeMs(p.created);
      if (t === null || nowMs - t > days * BR_DAY_MS) return false;
    }
    if (!text) return true;
    return [brSourceName(sources, p.source), p.content, p.created, p.id, ...(p.names || [])].some((x) => String(x || "").toLowerCase().includes(text));
  });
}

/* Punkty pogrupowane w dni (od najnowszego); `dayOf(iso)` zwraca klucz dnia w strefie strony (domyślnie dzień UTC). */
export function brGroupByDay(points, dayOf) {
  const day = dayOf || ((iso) => String(iso || "").slice(0, 10));
  const groups = [];
  for (const point of [...(points || [])].sort((a, b) => String(b.created).localeCompare(String(a.created)))) {
    const key = day(point.created);
    const last = groups[groups.length - 1];
    if (last && last.day === key) last.points.push(point);
    else groups.push({ day: key, points: [point] });
  }
  return groups;
}

/* Macierz obecności kopii: wiersze to źródła, kolumny ostatnie `count` dni (najstarszy po lewej); komórka to liczba punktów z tego dnia. */
export function brMatrix(points, sources, nowMs, dayOf, count) {
  const n = count || BR_MATRIX_DAYS;
  const day = dayOf || ((iso) => String(iso || "").slice(0, 10));
  const days = [];
  for (let i = n - 1; i >= 0; i -= 1) days.push(day(new Date(nowMs - i * BR_DAY_MS).toISOString()));
  const rows = (sources || []).map((s) => ({ id: s.id, name: s.name, cells: days.map((d) => ({ day: d, count: 0 })) }));
  for (const p of points || []) {
    const row = rows.find((r) => r.id === p.source);
    const cell = row ? row.cells.find((c) => c.day === day(p.created)) : null;
    if (cell) cell.count += 1;
  }
  return { days, rows: rows.map((r) => ({ ...r, missing: r.cells.filter((c) => c.count === 0).length })) };
}

/* Źródła z danymi zadania systemd (timer): ostatni przebieg, następny, harmonogram i to, czy można je uruchomić teraz. */
export function brJoinTasks(sources, tasks) {
  return (sources || []).map((s) => {
    const task = s.timer ? (tasks || []).find((t) => t && t.zadanie === s.timer) || null : null;
    return { ...s, task };
  });
}

export function brBackupTasks(tasks) {
  return (tasks || []).filter((t) => t && t.kopia === true);
}

/* Najnowszy punkt każdego źródła (do podsumowania „ostatnia kopia”). */
export function brLatestBySource(points) {
  const result = {};
  for (const p of points || []) if (!result[p.source] || p.created > result[p.source].created) result[p.source] = p;
  return result;
}

export function brTotalBytes(points) {
  return (points || []).reduce((sum, p) => sum + (Number.isFinite(p.size_bytes) ? p.size_bytes : 0), 0);
}

/* ---------- Ścieżki w kopii ---------- */
export function brSplitPath(path) {
  return String(path || "/").split("/").filter((x) => x !== "");
}

export function brJoinPath(directory, name) {
  return (directory === "/" || !directory ? "" : directory.replace(/\/+$/, "")) + "/" + name;
}

export function brParentPath(path) {
  const parts = brSplitPath(path);
  parts.pop();
  return "/" + parts.join("/");
}

export function brCrumbs(path) {
  const parts = brSplitPath(path);
  return [{ name: "Korzeń kopii", path: "/" }, ...parts.map((name, i) => ({ name, path: "/" + parts.slice(0, i + 1).join("/") }))];
}

export function brValidPath(value) {
  return typeof value === "string" && value.startsWith("/") && value.length <= 4096 && !/[\u0000-\u001f\u007f]/.test(value) && !brSplitPath(value).includes("..");
}

export function brFilterEntries(entries, text) {
  const t = String(text || "").trim().toLowerCase();
  return (entries || []).filter((e) => !t || String(e.name || "").toLowerCase().includes(t));
}

/* ---------- Zaznaczanie wielu wpisów do jednego przywracania (jeden punkt naraz) ---------- */
export function brNewSelection() {
  return { point: null, paths: [] };
}

export function brToggle(selection, point, path) {
  const same = selection.point === point;
  const paths = same ? selection.paths : [];
  const next = paths.includes(path) ? paths.filter((p) => p !== path) : [...paths, path].slice(0, BR_MAX_SELECTION);
  return { point: next.length ? point : null, paths: next };
}

export function brToggleAll(selection, point, entries) {
  const paths = (entries || []).filter((e) => e.type !== "other").map((e) => e.path);
  const allSelected = paths.length > 0 && selection.point === point && paths.every((p) => selection.paths.includes(p));
  return allSelected ? { point: null, paths: [] } : { point, paths: paths.slice(0, BR_MAX_SELECTION) };
}

export function brIsSelected(selection, point, path) {
  return selection.point === point && selection.paths.includes(path);
}

/* Cel akcji `przywroc-z-kopii` (kształt sprawdza usługa): punkt, ścieżki, tryb i opcjonalnie katalog (tylko tryb „obok”) oraz odpowiedniki. */
export function brRestoreTarget(selection, mode, directory, targets) {
  if (!selection.point || !selection.paths.length) return null;
  const target = { point: selection.point, paths: [...selection.paths], mode: mode === "na-miejsce" ? "na-miejsce" : "obok" };
  const dir = String(directory || "").trim();
  if (dir && target.mode === "obok" && brValidPath(dir)) target.directory = dir;
  const live = {};
  for (const path of target.paths) if (targets && typeof targets[path] === "string" && targets[path].startsWith("/")) live[path] = targets[path];
  if (Object.keys(live).length) target.targets = live;
  return target;
}

export function brSelectionLabel(count) {
  if (count === 1) return "1 wpis";
  return count + (count % 10 >= 2 && count % 10 <= 4 && !(count % 100 >= 12 && count % 100 <= 14) ? " wpisy" : " wpisów");
}

/* Punkt Veeam wymaga otwarcia (montowania) przed przeglądaniem; punkty plikowe są dostępne od razu. */
export function brNeedsOpening(point) {
  return !!point && point.kind === "image" && point.mounted !== true;
}

export function brCanBrowse(point) {
  return !!point && point.corrupt !== true;
}

export function brPointLabel(point, sources) {
  if (!point) return "—";
  return brSourceName(sources, point.source);
}

export function brTypeLabel(point) {
  const labels = { full: "pełna", increment: "przyrostowa", incremental: "przyrostowa", reverseincrement: "przyrostowa" };
  if (!point) return "";
  if (point.kind === "image") return labels[point.type] || point.type || "obraz";
  return point.kind === "directory" ? "katalog" : "pliki";
}

/* ---------- Wyszukiwanie we wszystkich kopiach ---------- */
export function brSearchValid(pattern) {
  return String(pattern || "").trim().length >= BR_MIN_SEARCH_LENGTH;
}

/* Wyniki pogrupowane według punktu (od najnowszej kopii): wpisy jednej kopii można przywrócić jednym oknem. */
export function brSearchGroups(results) {
  const groups = [];
  for (const r of [...(results || [])].sort((a, b) => String(b.created).localeCompare(String(a.created)) || String(a.path).localeCompare(String(b.path)))) {
    let group = groups.find((g) => g.point === r.point);
    if (!group) { group = { point: r.point, source: r.source, created: r.created, results: [] }; groups.push(group); }
    group.results.push(r);
  }
  return groups;
}

/* ---------- Historia przywracań (wpisy dziennika akcji) ---------- */
export function brHistoryRow(entry) {
  const ok = entry && entry.result === "ok";
  return {
    time: entry.time, ok, mode: entry.mode === "na-miejsce" ? "na miejsce" : "obok", count: Number.isFinite(entry.count) ? entry.count : 0,
    point: entry.point || null, paths: Array.isArray(entry.paths) ? entry.paths : [], message: entry.message || (ok ? "Przywrócono." : "Nie przywrócono."),
    result: entry.result,
  };
}

/* Skrót kodu odmowy w historii: „odmowa:blad-wykonania” → „blad-wykonania”. */
export function brResultLabel(result) {
  return result === "ok" ? "Przywrócono" : "Nie udało się";
}

export function brPointFromId(id) {
  const index = String(id || "").indexOf(":");
  return index > 0 ? { source: id.slice(0, index), key: id.slice(index + 1) } : null;
}

/* Identyfikator punktu Veeam dla istniejących tras montowania (`/api/kopie/punkt/montuj` przyjmuje sam identyfikator restore pointu). */
export function brVeeamId(pointId) {
  const p = brPointFromId(pointId);
  return p && p.source === BR_VEEAM ? p.key : null;
}
