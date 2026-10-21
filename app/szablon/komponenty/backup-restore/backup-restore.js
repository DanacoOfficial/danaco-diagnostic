import { CZAS, STREFA_CZASOWA, app } from "../../wspolne/stale.js";
import { bajty, dataGodzina, fDzien, ilosc, ms, tablica, tekstLub, wiekOd } from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { routeAddress } from "../../wspolne/route-registry.js";
import { zParametrami, zmienParametryAdresu } from "../../wspolne/trasy.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { bladPobierania, ladowanie } from "../../wspolne/elementy-config.js";
import { kolejnoscSerwerow, kontekstSerwera } from "../../wspolne/serwery.js";
import { blok } from "../blok/blok.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";
import { alarmyPosortowane, kartaAlarmu } from "../alarm/alarm.js";
import { zapytaniePlikow } from "../eksplorator/eksplorator.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { kontekstUruchomZadanie, nazwaZadania, zadaniaZStanu } from "../zadania/zadania.js";
import { nadtytulTrasy } from "../obszary/obszary-model.js";
import {
  BR_MATRIX_DAYS, BR_MODES, BR_PERIODS, BR_TAB_LABELS, BR_TABS, brBackupTasks, brCanBrowse, brCrumbs, brFilterEntries, brFilterPoints, brGroupByDay, brHistoryRow, brIsSelected,
  brJoinTasks, brLatestBySource, brMatrix, brNeedsOpening, brNewSelection, brParentPath, brPeriod, brPointLabel, brRestoreTarget, brResultLabel, brSearchGroups, brSearchValid,
  brSelectionLabel, brSourceName, brTab, brToggle, brToggleAll, brTotalBytes, brTypeLabel, brValidPath, brVeeamId,
} from "./backup-restore-model.js";

/* ---------- Przywracanie: strona `#/przywracanie` i bloki obszaru „Kopie zapasowe” ----------
   Pakiet na żądanie „backup-restore” (nazwy najwyższego poziomu mają przedrostek „br”). Dane: API `/api/backup-restore/*` (źródła, punkty, drzewo, podgląd, różnica, szukanie,
   historia), otwieranie punktów obrazu maszyny istniejącymi trasami `/api/kopie/punkt/*`, a przywracanie i uruchomienie kopii — akcjami z oknem potwierdzenia
   (`przywroc-z-kopii`, `uruchom-zadanie-teraz`). Stan widoku (serwer, karta, filtry, kopia, katalog) jest w adresie po „?”. */
const BR_TTL_MS = 60000;
const BR_HISTORY_TTL_MS = 30000;
const BR_MOUNT_LIMIT_MS = 400000;
const BR_DAY_LABEL = new Intl.DateTimeFormat("pl-PL", { timeZone: STREFA_CZASOWA, weekday: "long", day: "numeric", month: "long", year: "numeric" });
const BR_SHORT_DAY = new Intl.DateTimeFormat("pl-PL", { timeZone: STREFA_CZASOWA, day: "numeric", month: "numeric" });
const BR_PREVIEW_LINES = 400;
const BR_TASK_RESULTS = { sukces: ["ok", "Udany"], blad: ["krytyczne", "Błąd"], trwa: ["info", "Trwa teraz"], brak: ["neutralna", "Brak danych"] };
const BR_MODE_HELP = {
  obok: "Wersja z kopii trafia obok dawnego miejsca (albo do katalogu przywracania) pod nazwą z dopiskiem „.przywrocone-<data>”. Nic nie jest nadpisywane.",
  "na-miejsce": "Obecny wpis trafia do kosza serwera, a na jego miejsce wraca wersja z kopii. Wymaga znanego miejsca na serwerze.",
};

const brResources = new Map();
const brState = { selection: brNewSelection(), mode: "obok", directory: "", target: "", preview: null, notice: null, mounting: null, compareTarget: "" };

function brConnected() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

function brResource(key) {
  let resource = brResources.get(key);
  if (!resource) {
    resource = { data: null, error: null, loading: false, at: 0 };
    brResources.set(key, resource);
  }
  return resource;
}

function brOnRelevantPage() {
  const t = app.trasa;
  return !!t && (t.widok === "przywracanie" || (t.widok === "obszar" && t.obszar === "kopie"));
}

async function brLoad(key, path, body, options) {
  const o = options || {};
  const resource = brResource(key);
  if (resource.loading || !brConnected()) return resource;
  if (!o.force && resource.at && Date.now() - resource.at < (o.ttl || BR_TTL_MS)) return resource;
  resource.loading = true;
  const answer = await zapytaniePlikow(path, body, o.limit || CZAS.limitStan * 5);
  resource.loading = false;
  resource.at = Date.now();
  if (answer.ok) Object.assign(resource, { data: answer.dane, error: null });
  else Object.assign(resource, { error: { text: answer.blad || "Nie udało się pobrać danych z serwera.", code: answer.kod || null }, data: o.keepData ? resource.data : null });
  if (brOnRelevantPage()) odswiezWidok();
  return resource;
}

function brInvalidate(server) {
  for (const key of [...brResources.keys()]) if (key.split("|")[1] === server) brResources.delete(key);
}

function brServer(t) {
  const names = kolejnoscSerwerow();
  const wanted = t && t.parametry ? t.parametry.serwer : null;
  return names.includes(wanted) ? wanted : names[0] || null;
}

function brAddress(change) {
  const c = change || {};
  const params = { serwer: c.serwer || null, karta: c.karta && c.karta !== "kopie" ? c.karta : null, panel: c.panel || null, katalog: c.katalog && c.katalog !== "/" ? c.katalog : null, q: c.q || null, zrodlo: c.zrodlo && c.zrodlo !== "wszystkie" ? c.zrodlo : null, okres: c.okres && c.okres !== "wszystkie" ? c.okres : null, stan: c.stan || null };
  return zParametrami(routeAddress("backup-restore"), params);
}

function brDayOf(iso) {
  const t = ms(iso);
  return t === null ? "" : fDzien.format(t);
}

function brDayTitle(iso) {
  const t = ms(iso);
  return t === null ? "—" : BR_DAY_LABEL.format(t);
}

function brTime(iso) {
  const t = ms(iso);
  return t === null ? "—" : new Intl.DateTimeFormat("pl-PL", { timeZone: STREFA_CZASOWA, hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(t);
}

function brSizeText(point) {
  if (Number.isFinite(point.size_bytes) && Number.isFinite(point.processed_bytes)) return "przesłano " + bajty(point.size_bytes) + " z " + bajty(point.processed_bytes);
  return Number.isFinite(point.size_bytes) ? bajty(point.size_bytes) : "—";
}

function brErrorBlock(resource, key, retry) {
  return bladPobierania(resource.error.text, retry, key + "|blad");
}

function brSources(server) {
  const sources = brResource("sources|" + server);
  return { resource: sources, list: sources.data ? tablica(sources.data.sources) : [] };
}

function brPoints(server) {
  const points = brResource("points|" + server);
  return { resource: points, list: points.data ? tablica(points.data.points) : [], errors: points.data ? tablica(points.data.errors) : [] };
}

function brNotice() {
  const n = brState.notice;
  if (!n) return null;
  if (n.loading) return h("p", { klasa: "ladowanie", rola: "status", klucz: "br|komunikat" }, h("span", { klasa: "ladowanie-kolko" }), n.text);
  return h("div", { klucz: "br|komunikat|" + n.text }, komunikat(n.tone === "ok" ? "info" : n.tone === "blad" ? "krytyczne" : "info", n.text,
    h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", klucz: "br|komunikat-zamknij", onclick: () => { brState.notice = null; odswiezWidok(); } }, "Ukryj")));
}

/* ---------- Wybór serwera i karty ---------- */
function brServerPicker(server, tab, extra) {
  const names = kolejnoscSerwerow();
  if (names.length < 2) return null;
  return h("nav", { klasa: "backup-restore-serwery", "aria-label": "Serwer, którego kopie pokazuje strona", klucz: "br|serwery" },
    names.map((n) => h("a", { klasa: ["przycisk przycisk-maly", n === server ? null : "przycisk-obrys"], href: brAddress({ karta: tab, serwer: n, ...(extra || {}) }), "aria-current": n === server ? "page" : null, klucz: "br|serwer|" + n }, n)));
}

function brTabs(tab, server, panel) {
  return {
    label: "Karty strony Przywracanie", active: tab,
    items: BR_TABS.map((id) => ({ id, label: BR_TAB_LABELS[id], address: brAddress({ karta: id, serwer: server, panel: id === "przegladanie" ? panel : null }) })),
  };
}

/* ---------- Zadania kopii (timery systemd) z „Uruchom kopię teraz” ---------- */
function brTaskResult(z) {
  const m = BR_TASK_RESULTS[z.wynik] || ["neutralna", String(z.wynik)];
  return [plakietka(m[0], m[1], z.wynik === "blad" ? tekstLub(z.komunikat, "Zadanie zakończyło się błędem.") : null), z.zalegle ? plakietka("uwaga", "Spóźnione") : null];
}

function brRunButton(z, ctx, key) {
  if (z.dziala_teraz) return h("span", { klasa: "k-maly", klucz: key + "|trwa" }, "Trwa teraz…");
  const blocked = ctx.blokada || (z.uruchom_mozliwe ? null : "To zadanie nie ma usługi, którą można uruchomić z tej strony.");
  return przyciskAkcji({
    klucz: key + "|uruchom", tekst: "Uruchom kopię teraz", maly: true, dostepna: !blocked, powodBlokady: blocked, etykietaDostepna: "Uruchom teraz kopię: " + nazwaZadania(z),
    opis: blocked ? "Niedostępne: " + blocked : "Uruchamia zadanie kopii od razu, poza harmonogramem; przechodzi przez okno potwierdzenia.",
    dziala: () => otworzOknoAkcji(Object.assign(kontekstUruchomZadanie(z, ctx.nazwa), { kicker: "Kopie zapasowe", poSukcesie: () => brInvalidate(ctx.nazwa) })),
  });
}

function brTasksBlock(ctx) {
  const tasks = brBackupTasks(zadaniaZStanu(ctx.st));
  if (!tasks.length) return blok({ klucz: "br-zadania", tytul: "Zadania kopii", klasaTytulu: "k-tytul-karty" }, pustyKomunikat("Na tym serwerze nie ma zadań kopii w harmonogramie systemu.", "info"));
  return blok({ klucz: "br-zadania", tytul: "Zadania kopii", klasaTytulu: "k-tytul-karty", podtytul: "Zadania systemu o nazwie „kopia” albo „backup”: harmonogram, ostatni przebieg i uruchomienie od razu. Obraz maszyny Veeam prowadzi portal kopii, więc go tu nie uruchomisz." },
    h("div", { klasa: "tabela-plikow-ramka", tabindex: "0", rola: "group", "aria-label": "Zadania kopii", klucz: "br|zadania-tabela" }, h("table", { klasa: "tabela-plikow backup-restore-tabela" },
      h("thead", null, h("tr", null, ["Zadanie", "Harmonogram", "Ostatni przebieg", "Następny", "Działania"].map((c, i) => h("th", { scope: "col", klasa: i === 4 ? "tabela-plikow-kol-akcje" : null }, i === 4 ? h("span", { klasa: "tylko-czytnik" }, c) : c)))),
      h("tbody", null, tasks.map((z) => h("tr", { klucz: "br|zadanie|" + z.zadanie },
        h("td", null, h("strong", null, nazwaZadania(z)), z.opis ? h("span", { klasa: "k-maly backup-restore-druga-linia" }, z.opis) : null),
        h("td", null, tekstLub(z.harmonogram, "—")),
        h("td", null, brTaskResult(z), z.ostatnie ? h("span", { klasa: "k-maly backup-restore-druga-linia" }, dataGodzina(z.ostatnie)) : null, z.wynik === "blad" && z.komunikat ? h("span", { klasa: "k-maly backup-restore-druga-linia" }, z.komunikat) : null),
        h("td", { klasa: "tabela-plikow-kol-data" }, z.nastepne ? dataGodzina(z.nastepne) : "—"),
        h("td", { klasa: "tabela-plikow-kol-akcje" }, brRunButton(z, ctx, "br|zadanie|" + z.zadanie))))))));
}

/* ---------- Źródła kopii ---------- */
function brSourcesBlock(ctx, server, tab) {
  const { resource, list } = brSources(server);
  const points = brPoints(server);
  brLoad("sources|" + server, "/api/backup-restore/zrodla", { serwer: server });
  brLoad("points|" + server, "/api/backup-restore/punkty", { serwer: server });
  const head = { klucz: "br-zrodla", tytul: "Gdzie leżą kopie", klasaTytulu: "k-tytul-karty", podtytul: "Obraz maszyny z chmury OVHcloud i kopie plikowe zadań systemu (zrzuty baz, config.php). Format, retencja i ostatnia kopia każdego źródła." };
  if (!resource.data) {
    return blok(head, resource.error ? brErrorBlock(resource, "br|zrodla", () => { brInvalidate(server); odswiezWidok(); }) : ladowanie("Wczytuję źródła kopii…", "br|zrodla|ladowanie"));
  }
  const joined = brJoinTasks(list, zadaniaZStanu(ctx.st));
  const latest = brLatestBySource(points.list);
  return blok(head, h("ul", { klasa: "backup-restore-zrodla", klucz: "br|zrodla-lista" }, joined.map((s) => {
    const last = latest[s.id];
    const task = s.task;
    return h("li", { klasa: "backup-restore-zrodlo", klucz: "br|zrodlo|" + s.id },
      h("div", { klasa: "backup-restore-zrodlo-glowa" }, h("strong", null, s.name), s.error ? plakietka("krytyczne", "Błąd odczytu", s.error) : (s.points ? plakietka("ok", ilosc(s.points, "kopia", "kopie", "kopii")) : plakietka("uwaga", "Brak kopii"))),
      h("p", { klasa: "k-maly" }, s.description),
      h("dl", { klasa: "backup-restore-fakty" },
        h("div", null, h("dt", null, "Format"), h("dd", null, s.format)),
        h("div", null, h("dt", null, "Retencja"), h("dd", null, s.retention)),
        h("div", null, h("dt", null, "Ostatnia kopia"), h("dd", null, s.latest ? dataGodzina(s.latest) + " (" + wiekOd(s.latest) + " temu)" : "—")),
        h("div", null, h("dt", null, "Zajęte"), h("dd", null, bajty(s.size_bytes || 0))),
        task ? h("div", null, h("dt", null, "Harmonogram"), h("dd", null, tekstLub(task.harmonogram, "—"))) : null,
        task ? h("div", null, h("dt", null, "Ostatni przebieg"), h("dd", null, brTaskResult(task))) : null),
      h("div", { klasa: "backup-restore-zrodlo-akcje" },
        last ? h("a", { klasa: "przycisk przycisk-maly przycisk-obrys", href: brAddress({ karta: "przegladanie", serwer: server, panel: last.id }), klucz: "br|zrodlo|" + s.id + "|przegladaj" }, "Przeglądaj ostatnią") : null,
        h("a", { klasa: "przycisk przycisk-maly przycisk-obrys", href: brAddress({ karta: "kopie", serwer: server, zrodlo: s.id }), klucz: "br|zrodlo|" + s.id + "|os" }, "Pokaż na osi czasu"),
        task ? brRunButton(task, ctx, "br|zrodlo|" + s.id) : (s.id === "veeam" ? h("span", { klasa: "k-maly" }, "Zadaniem zarządza portal kopii (tylko odczyt).") : null)));
  })));
}

/* ---------- Oś czasu: macierz dni i lista punktów z filtrami ---------- */
function brMatrixBlock(points, sources) {
  const matrix = brMatrix(points, sources, Date.now(), brDayOf, BR_MATRIX_DAYS);
  return h("div", { klasa: "tabela-plikow-ramka", tabindex: "0", rola: "group", "aria-label": "Kopie z ostatnich " + BR_MATRIX_DAYS + " dni według źródła", klucz: "br|macierz" },
    h("table", { klasa: "backup-restore-macierz" },
      h("thead", null, h("tr", null, h("th", { scope: "col" }, "Źródło"), matrix.days.map((d) => h("th", { scope: "col", klucz: "br|m|" + d, title: d }, BR_SHORT_DAY.format(Date.parse(d + "T12:00:00Z")))))),
      h("tbody", null, matrix.rows.map((row) => h("tr", { klucz: "br|m|" + row.id },
        h("th", { scope: "row" }, row.name),
        row.cells.map((c) => h("td", { klucz: "br|m|" + row.id + "|" + c.day, klasa: c.count ? "backup-restore-jest" : "backup-restore-brak", "aria-label": row.name + ", " + c.day + ": " + (c.count ? ilosc(c.count, "kopia", "kopie", "kopii") : "brak kopii") }, c.count ? "●" : "–")))))));
}

function brPointRow(point, server, sources) {
  const open = brNeedsOpening(point);
  return h("li", { klasa: ["backup-restore-punkt", point.corrupt ? "backup-restore-punkt-uszkodzony" : null], klucz: "br|punkt|" + point.id },
    h("span", { klasa: "backup-restore-godzina" }, brTime(point.created)),
    h("div", { klasa: "backup-restore-punkt-tresc" },
      h("p", null, h("strong", null, brPointLabel(point, sources)), " ", plakietka("neutralna", brTypeLabel(point)), point.corrupt ? plakietka("krytyczne", "Uszkodzony") : null, point.mounted ? plakietka("info", "Otwarty") : null),
      h("p", { klasa: "k-maly" }, point.content, " · ", brSizeText(point))),
    h("div", { klasa: "backup-restore-punkt-akcje" },
      !brCanBrowse(point) ? h("span", { klasa: "k-maly" }, "Nie do przeglądania")
        : open ? h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", disabled: brState.mounting ? true : null, klucz: "br|punkt|" + point.id + "|otworz", opis: "Otwiera obraz maszyny tylko do odczytu; łączenie z chmurą trwa kilka minut.", onclick: () => brMount(server, point) }, brState.mounting === point.id ? "Otwieram…" : "Otwórz")
          : h("a", { klasa: "przycisk przycisk-maly przycisk-obrys", href: brAddress({ karta: "przegladanie", serwer: server, panel: point.id }), klucz: "br|punkt|" + point.id + "|przegladaj" }, "Przeglądaj")));
}

function brFilterBar(params, server, sources) {
  const f = { source: params.zrodlo || "wszystkie", period: params.okres || "wszystkie", text: params.q || "", corrupt: params.stan === "uszkodzone" };
  const change = (patch) => { zmienParametryAdresu(patch); odswiezWidok(); };
  return h("div", { klasa: "backup-restore-filtry", rola: "search", "aria-label": "Filtry kopii", klucz: "br|filtry" },
    h("label", { klasa: "backup-restore-pole" }, h("span", null, "Szukaj w kopiach"), h("input", { type: "search", klucz: "br|filtr|q", wartosc: f.text, placeholder: "Nazwa pliku, źródło, data", autocomplete: "off", oninput: (e) => change({ q: e.target.value || null }) })),
    h("label", { klasa: "backup-restore-pole" }, h("span", null, "Źródło"), h("select", { klucz: "br|filtr|zrodlo", onchange: (e) => change({ zrodlo: e.target.value === "wszystkie" ? null : e.target.value }) },
      [{ id: "wszystkie", name: "Wszystkie źródła" }, ...sources].map((s) => h("option", { value: s.id, selected: s.id === f.source ? true : null }, s.name)))),
    h("label", { klasa: "backup-restore-pole" }, h("span", null, "Okres"), h("select", { klucz: "br|filtr|okres", onchange: (e) => change({ okres: e.target.value === "wszystkie" ? null : e.target.value }) },
      BR_PERIODS.map((p) => h("option", { value: p.id, selected: p.id === brPeriod(f.period).id ? true : null }, p.label)))),
    h("label", { klasa: "backup-restore-pole backup-restore-pole-wybor" }, h("input", { type: "checkbox", klucz: "br|filtr|uszkodzone", checked: f.corrupt ? true : null, onchange: (e) => change({ stan: e.target.checked ? "uszkodzone" : null }) }), h("span", null, "Tylko uszkodzone")),
    f.text || f.corrupt || f.source !== "wszystkie" || f.period !== "wszystkie" ? h("a", { klasa: "link-strzalka", href: brAddress({ karta: "kopie", serwer: server }), klucz: "br|filtr|wyczysc" }, "Wyczyść filtry") : null);
}

function brTimelineBlock(server, params) {
  const sourcesState = brSources(server);
  const pointsState = brPoints(server);
  const head = { klucz: "br-os-czasu", tytul: "Oś czasu kopii", klasaTytulu: "k-tytul-karty", podtytul: "Wszystkie punkty kopii od najnowszego, z filtrami; macierz pokazuje dni, w których kopii zabrakło." };
  if (!pointsState.resource.data) {
    return blok(head, pointsState.resource.error ? brErrorBlock(pointsState.resource, "br|os", () => { brInvalidate(server); odswiezWidok(); }) : ladowanie("Wczytuję punkty kopii…", "br|os|ladowanie"));
  }
  const sources = sourcesState.list;
  const f = { source: params.zrodlo || "wszystkie", period: params.okres || "wszystkie", text: params.q || "", corrupt: params.stan === "uszkodzone" };
  const visible = brFilterPoints(pointsState.list, f, sources, Date.now());
  const groups = brGroupByDay(visible, brDayOf);
  return blok(head,
    pointsState.errors.length ? komunikat("uwaga", pointsState.errors.map((e) => brSourceName(sources, e.source) + ": " + e.message).join(" ")) : null,
    brMatrixBlock(pointsState.list, sources), brFilterBar(params, server, sources),
    visible.length ? h("p", { klasa: "k-maly", klucz: "br|os|licznik", rola: "status" }, "Pokazano " + visible.length + " z " + ilosc(pointsState.list.length, "kopii", "kopii", "kopii") + ".") : null,
    groups.length ? h("ol", { klasa: "backup-restore-os", klucz: "br|os|lista" }, groups.map((g) => h("li", { klasa: "backup-restore-dzien", klucz: "br|dzien|" + g.day },
      h("h3", { klasa: "backup-restore-dzien-tytul" }, brDayTitle(g.points[0].created)),
      h("ul", { klasa: "backup-restore-punkty" }, g.points.map((p) => brPointRow(p, server, sources))))))
      : pustyKomunikat(pointsState.list.length ? "Żadna kopia nie pasuje do filtrów." : "Na tym serwerze nie ma jeszcze żadnej kopii.", "info"));
}

function brAlarmsBlock(ctx) {
  const alarms = alarmyPosortowane(ctx.st).filter((a) => a.obszar === "kopie" || (a.obszar === "zadanie" && /kopia zapasowa/i.test(String(a.tekst || ""))));
  if (!alarms.length) return null;
  return h("ul", { klasa: "alarmy", klucz: "br|alarmy" }, alarms.map((a, i) => kartaAlarmu(a, ctx.nazwa, ctx.st, { pozycja: i })));
}

function brStats(server, ctx) {
  const points = brPoints(server);
  const sources = brSources(server);
  const latest = points.list.length ? points.list.reduce((a, b) => (a.created > b.created ? a : b)) : null;
  const tasks = brBackupTasks(zadaniaZStanu(ctx.st));
  const failing = tasks.filter((z) => z.wynik === "blad" && z.wlaczone).length;
  return [
    { etykieta: "Punkty kopii", wartosc: points.resource.data ? points.list.length : "…", kontekst: sources.resource.data ? ilosc(sources.list.length, "źródło", "źródła", "źródeł") : null },
    { etykieta: "Ostatnia kopia", wartosc: latest ? wiekOd(latest.created) + " temu" : "Brak", slowna: true, kontekst: latest ? dataGodzina(latest.created) : null },
    { etykieta: "Zajęte miejsce", wartosc: points.resource.data ? bajty(brTotalBytes(points.list)) : "…", slowna: true },
    { etykieta: "Zadania z błędem", wartosc: failing, kontekst: failing ? "kopii nie wykonano" : "wszystkie zadania w porządku" },
  ];
}

/* Bloki dla obszaru „Kopie zapasowe” (`#/serwer/<serwer>/kopie`): zadania z uruchomieniem, źródła, oś czasu i wejście na stronę Przywracanie. */
export function blokiKopii(ctx) {
  const server = ctx.nazwa;
  const params = (app.trasa && app.trasa.parametry) || {};
  return [
    brTasksBlock(ctx),
    brSourcesBlock(ctx, server, "kopie"),
    brTimelineBlock(server, params),
    blok({ klucz: "br-wejscie", tytul: "Przywracanie plików", klasaTytulu: "k-tytul-karty", podtytul: "Przeglądaj kopie, porównaj plik z obecnym, wyszukaj go we wszystkich kopiach i przywróć kilka plików jednym oknem." },
      h("a", { klasa: "przycisk", href: brAddress({ karta: "kopie", serwer: server }), klucz: "br|wejscie|link" }, "Otwórz Przywracanie")),
  ];
}

/* ---------- Otwieranie punktu obrazu maszyny (istniejące trasy montowania) ---------- */
async function brMount(server, point) {
  if (brState.mounting) return;
  const id = brVeeamId(point.id);
  if (!id) return;
  brState.mounting = point.id;
  brState.notice = { tone: "info", loading: true, text: "Otwieram kopię z " + dataGodzina(point.created) + " tylko do odczytu. Łączenie z repozytorium w chmurze może potrwać kilka minut." };
  odswiezWidok();
  const answer = await zapytaniePlikow("/api/kopie/punkt/montuj", { serwer: server, id }, BR_MOUNT_LIMIT_MS);
  brState.mounting = null;
  brInvalidate(server);
  if (!answer.ok) {
    brState.notice = { tone: "blad", text: answer.blad || "Nie udało się otworzyć kopii." };
    odswiezWidok();
    return;
  }
  brState.notice = { tone: "ok", text: "Kopia z " + dataGodzina(point.created) + " jest otwarta tylko do odczytu. Odmontuje się sama po 15 minutach bez czynności." };
  brState.selection = brNewSelection();
  location.hash = brAddress({ karta: "przegladanie", serwer: server, panel: point.id });
  odswiezWidok();
}

async function brUnmount(server) {
  if (brState.mounting) return;
  brState.mounting = "odmontuj";
  odswiezWidok();
  const answer = await zapytaniePlikow("/api/kopie/punkt/odmontuj", { serwer: server }, CZAS.limitAkcja);
  brState.mounting = null;
  brInvalidate(server);
  brState.selection = brNewSelection();
  brState.preview = null;
  brState.notice = answer.ok ? { tone: "ok", text: "Kopia została odmontowana." } : { tone: "blad", text: answer.blad || "Nie udało się odmontować kopii." };
  odswiezWidok();
}

/* ---------- Przeglądanie kopii ---------- */
function brEntryIcon(entry) {
  return ikona(entry.type === "directory" ? "katalog" : "plik");
}

function brOpenPreview(kind, server, pointId, path, target) {
  const key = [kind, server, pointId, path, target || ""].join("|");
  brState.preview = { key, kind, server, point: pointId, path, loading: true, error: null, data: null };
  odswiezWidok();
  const body = { serwer: server, point: pointId, path };
  if (kind === "porownanie" && target) body.target = target;
  zapytaniePlikow(kind === "podglad" ? "/api/backup-restore/podglad" : "/api/backup-restore/porownaj", body, CZAS.limitStan * 5).then((answer) => {
    if (!brState.preview || brState.preview.key !== key) return;
    brState.preview.loading = false;
    if (answer.ok) brState.preview.data = answer.dane;
    else brState.preview.error = { text: answer.blad || "Nie udało się odczytać pliku z kopii.", code: answer.kod || null };
    odswiezWidok();
  });
}

function brDiffLines(text) {
  return String(text || "").split("\n").slice(0, BR_PREVIEW_LINES * 4).map((line, i) => {
    const kind = line.startsWith("+++") || line.startsWith("---") ? "naglowek" : line.startsWith("@@") ? "blok" : line.startsWith("+") ? "dodano" : line.startsWith("-") ? "usunieto" : null;
    return h("div", { klasa: ["backup-restore-roznica-wiersz", kind ? "backup-restore-roznica-" + kind : null], klucz: "br|diff|" + i }, line || " ");
  });
}

function brPreviewBlock() {
  const p = brState.preview;
  if (!p) return null;
  const head = { klucz: "br-podglad", tytul: (p.kind === "podglad" ? "Podgląd: " : "Porównanie: ") + p.path, klasaTytulu: "k-tytul-karty", akcja: h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", klucz: "br|podglad|zamknij", onclick: () => { brState.preview = null; odswiezWidok(); } }, "Zamknij") };
  if (p.loading) return blok(head, ladowanie(p.kind === "podglad" ? "Wczytuję plik z kopii…" : "Porównuję z obecnym plikiem…", "br|podglad|ladowanie"));
  if (p.error) {
    const needsTarget = p.kind === "porownanie" && p.error.code === "brak-celu";
    return blok(head, komunikat("uwaga", p.error.text), needsTarget ? h("form", { klasa: "backup-restore-formularz", klucz: "br|podglad|cel", onsubmit: (e) => { e.preventDefault(); const v = brState.compareTarget.trim(); if (brValidPath(v)) brOpenPreview("porownanie", p.server, p.point, p.path, v); } },
      h("label", { klasa: "backup-restore-pole" }, h("span", null, "Porównaj z plikiem na serwerze"), h("input", { type: "text", klucz: "br|podglad|cel-pole", wartosc: brState.compareTarget, placeholder: "/ścieżka/do/pliku", autocomplete: "off", oninput: (e) => { brState.compareTarget = e.target.value; } })),
      h("button", { type: "submit", klasa: "przycisk przycisk-maly" }, "Porównaj")) : null);
  }
  const d = p.data;
  if (p.kind === "podglad") {
    return blok(head,
      h("dl", { klasa: "backup-restore-fakty", klucz: "br|podglad|fakty" },
        h("div", null, h("dt", null, "Rozmiar"), h("dd", null, bajty(d.size_bytes))), h("div", null, h("dt", null, "Zmieniono"), h("dd", null, dataGodzina(d.modified))),
        d.format ? h("div", null, h("dt", null, "Rodzaj"), h("dd", null, d.format)) : null,
        d.sha256 ? h("div", null, h("dt", null, "SHA-256"), h("dd", { klasa: "mono" }, d.sha256)) : null),
      d.binary ? komunikat("info", "To nie jest plik tekstowy, więc nie pokazuję jego treści. Możesz go przywrócić albo sprawdzić sumę kontrolną.")
        : [d.masked ? komunikat("info", ilosc(d.masked, "wartość", "wartości", "wartości") + " wyglądających na hasła albo sekrety jest ukryte w podglądzie; przywrócenie kopiuje plik w całości.") : null,
          h("pre", { klasa: "backup-restore-podglad mono", tabindex: "0", "aria-label": "Treść pliku z kopii", klucz: "br|podglad|tresc" }, String(d.content || "").split("\n").slice(0, BR_PREVIEW_LINES).join("\n")),
          d.truncated || String(d.content || "").split("\n").length > BR_PREVIEW_LINES ? h("p", { klasa: "k-maly" }, "Pokazano początek pliku.") : null]);
  }
  if (!d.target_exists) return blok(head, komunikat("info", "Obecnie nie ma pliku " + d.target + ". Przywrócenie utworzy go z wersji z kopii."));
  if (d.binary) return blok(head, komunikat("info", d.differs ? "Pliki różnią się (porównano sumy kontrolne SHA-256; to nie jest plik tekstowy)." : "Pliki są identyczne (suma kontrolna SHA-256)."));
  if (!d.differs) return blok(head, komunikat("info", "Obecny plik " + d.target + " jest taki sam jak w kopii."));
  return blok(head,
    h("p", { klucz: "br|roznica|opis" }, "Obecny plik " + d.target + " różni się od kopii: " + ilosc(d.removed, "wiersz", "wiersze", "wierszy") + " z kopii, których nie ma teraz (−), i " + ilosc(d.added, "wiersz", "wiersze", "wierszy") + " dopisanych od tamtej pory (+). Przywrócenie cofnie te zmiany."),
    d.masked ? komunikat("info", "Wartości haseł i sekretów są ukryte także w różnicy.") : null,
    h("pre", { klasa: "backup-restore-roznica", tabindex: "0", "aria-label": "Różnica między kopią a obecnym plikiem", klucz: "br|roznica" }, brDiffLines(d.diff)),
    d.truncated ? h("p", { klasa: "k-maly" }, "Pokazano początek różnicy.") : null);
}

function brEntryRow(entry, server, point, directory) {
  const selected = brIsSelected(brState.selection, point.id, entry.path);
  const isDir = entry.type === "directory";
  return h("tr", { klucz: "br|wpis|" + entry.path, klasa: selected ? "tabela-plikow-zaznaczony" : null },
    h("td", { klasa: "tabela-plikow-kol-wybor" }, entry.type === "other" ? null : h("input", { type: "checkbox", klucz: "br|wybor|" + entry.path, checked: selected ? true : null, "aria-label": "Zaznacz do przywrócenia: " + entry.name, onchange: () => { brState.selection = brToggle(brState.selection, point.id, entry.path); odswiezWidok(); } })),
    h("td", { klasa: "tabela-plikow-kol-nazwa" }, isDir
      ? h("a", { klasa: "tabela-plikow-nazwa", href: brAddress({ karta: "przegladanie", serwer: server, panel: point.id, katalog: entry.path }) }, brEntryIcon(entry), h("span", null, entry.name))
      : h("span", { klasa: "tabela-plikow-nazwa" }, brEntryIcon(entry), h("span", null, entry.name)),
      entry.target ? h("span", { klasa: "tabela-plikow-cel-dowiazania" }, "→ " + entry.target) : null),
    h("td", { klasa: "tabela-plikow-kol-liczba" }, Number.isFinite(entry.size_bytes) ? bajty(entry.size_bytes) : "—"),
    h("td", { klasa: "tabela-plikow-kol-data" }, entry.modified ? dataGodzina(entry.modified) : "—"),
    h("td", { klasa: "tabela-plikow-kol-akcje" }, h("span", { klasa: "tabela-plikow-akcje" },
      entry.type === "file" ? h("button", { type: "button", klasa: "link-akcji", klucz: "br|podglad|" + entry.path, "aria-label": "Podgląd pliku " + entry.name, onclick: () => brOpenPreview("podglad", server, point.id, entry.path) }, "Podgląd") : null,
      entry.type === "file" ? h("button", { type: "button", klasa: "link-akcji", klucz: "br|porownaj|" + entry.path, "aria-label": "Porównaj plik " + entry.name + " z obecnym", onclick: () => brOpenPreview("porownanie", server, point.id, entry.path, "") }, "Porównaj") : null,
      entry.type === "other" ? null : h("button", { type: "button", klasa: "link-akcji", klucz: "br|przywroc|" + entry.path, "aria-label": "Przywróć " + entry.name, onclick: () => { brState.selection = { point: point.id, paths: [entry.path] }; brOpenRestore(server, point); } }, "Przywróć"))));
}

function brSelectionBar(server, point) {
  const sel = brState.selection;
  if (sel.point !== point.id || !sel.paths.length) return null;
  const single = sel.paths.length === 1;
  const needsTarget = brState.mode === "na-miejsce" && point.kind !== "image";
  return h("div", { klasa: "backup-restore-wybor", rola: "region", "aria-label": "Zaznaczone do przywrócenia", klucz: "br|wybor-pasek" },
    h("p", { klasa: "backup-restore-wybor-licznik", rola: "status" }, h("strong", null, "Zaznaczono " + brSelectionLabel(sel.paths.length))),
    h("fieldset", { klasa: "backup-restore-tryb" }, h("legend", { klasa: "tylko-czytnik" }, "Sposób przywrócenia"),
      BR_MODES.map((m) => h("label", { klasa: "backup-restore-opcja", klucz: "br|tryb|" + m.id }, h("input", { type: "radio", name: "br-tryb", value: m.id, checked: brState.mode === m.id ? true : null, onchange: () => { brState.mode = m.id; odswiezWidok(); } }), h("span", null, h("strong", null, m.label), h("span", { klasa: "k-maly" }, BR_MODE_HELP[m.id]))))),
    brState.mode === "obok" ? h("label", { klasa: "backup-restore-pole" }, h("span", null, "Miejsce przywrócenia"), h("input", { type: "text", klucz: "br|katalog-docelowy", wartosc: brState.directory, placeholder: "/ścieżka/do/katalogu", autocomplete: "off", "aria-describedby": "br-katalog-podpowiedz", oninput: (e) => { brState.directory = e.target.value; } }),
      h("span", { id: "br-katalog-podpowiedz", klasa: "k-maly backup-restore-podpowiedz" }, "Opcjonalnie. Domyślnie obok dawnego miejsca albo w katalogu przywracania.")) : null,
    needsTarget && single ? h("label", { klasa: "backup-restore-pole" }, h("span", null, "Miejsce na serwerze, które ma zastąpić kopia"), h("input", { type: "text", klucz: "br|miejsce-docelowe", wartosc: brState.target, placeholder: "/ścieżka/do/pliku", autocomplete: "off", oninput: (e) => { brState.target = e.target.value; } })) : null,
    needsTarget && !single ? komunikat("info", "Przywracanie na miejsce kilku plików z kopii plikowej wymaga znanego odpowiednika każdego z nich; wybierz tryb „Obok” albo zaznacz jeden plik.") : null,
    h("div", { klasa: "backup-restore-wybor-akcje" },
      h("button", { type: "button", klasa: "przycisk", klucz: "br|przywroc-zaznaczone", onclick: () => brOpenRestore(server, point) }, "Przywróć zaznaczone…"),
      h("button", { type: "button", klasa: "przycisk przycisk-obrys", klucz: "br|wyczysc-wybor", onclick: () => { brState.selection = brNewSelection(); odswiezWidok(); } }, "Wyczyść zaznaczenie")));
}

function brOpenRestore(server, point) {
  const live = {};
  const sel = brState.selection;
  if (brState.mode === "na-miejsce" && sel.paths.length === 1 && brValidPath(brState.target.trim())) live[sel.paths[0]] = brState.target.trim();
  const target = brRestoreTarget(sel, brState.mode, brState.directory, live);
  if (!target) { powiadom("Zaznacz plik albo katalog w kopii.", "info"); return; }
  const onSpot = target.mode === "na-miejsce";
  otworzOknoAkcji({
    serwer: server, akcja: "przywroc-z-kopii", cel: target, kicker: "Przywracanie z kopii", tytul: "Przywrócić z kopii?", przycisk: "Przywróć",
    fakty: [["Serwer", server], ["Kopia z", dataGodzina(point.created)], ["Wpisy", brSelectionLabel(target.paths.length)], ["Tryb", onSpot ? "na miejsce, obecna wersja do kosza" : "obok, bez nadpisywania"]],
    coSieStanie: [onSpot ? "Obecne wersje trafią do kosza serwera, a na ich miejsce wróci wersja z kopii." : "Wersja z kopii trafi obok dawnego miejsca pod nazwą z dopiskiem „.przywrocone-<data>”.", "Po skopiowaniu liczona jest suma kontrolna SHA-256 źródła i kopii."],
    ryzyko: { poziom: onSpot ? "srednie" : "niskie", powod: onSpot ? "Obecne wersje zostaną zastąpione wersjami z kopii." : "Nic nie jest nadpisywane." },
    cofniecie: onSpot ? "Poprzednia wersja jest w koszu serwera." : "Przywróconą kopię można usunąć w eksploratorze plików.", ostrzezenia: [],
    poSukcesie: () => { brState.selection = brNewSelection(); brInvalidate(server); },
  });
}

function brBrowseView(server, params, ctx) {
  const pointId = params.panel || null;
  const pointsState = brPoints(server);
  brLoad("points|" + server, "/api/backup-restore/punkty", { serwer: server });
  brLoad("sources|" + server, "/api/backup-restore/zrodla", { serwer: server });
  if (!pointId) {
    const recent = pointsState.list.filter((p) => brCanBrowse(p)).slice(0, 8);
    return [brServerPicker(server, "przegladanie"), blok({ klucz: "br-wybierz", tytul: "Wybierz kopię do przeglądania", klasaTytulu: "k-tytul-karty", podtytul: "Kopie są na karcie Kopie; tu najnowsze z każdego źródła." },
      pointsState.resource.data ? (recent.length ? h("ul", { klasa: "backup-restore-punkty", klucz: "br|ostatnie" }, recent.map((p) => brPointRow(p, server, brSources(server).list))) : pustyKomunikat("Brak kopii do przeglądania.", "info"))
        : ladowanie("Wczytuję punkty kopii…", "br|ostatnie|ladowanie"))];
  }
  if (!pointsState.resource.data) return [brServerPicker(server, "przegladanie"), pointsState.resource.error ? brErrorBlock(pointsState.resource, "br|przegladanie", () => { brInvalidate(server); odswiezWidok(); }) : ladowanie("Wczytuję punkty kopii…", "br|przegladanie|ladowanie")];
  const point = pointsState.list.find((p) => p.id === pointId);
  if (!point) return [brServerPicker(server, "przegladanie"), komunikat("uwaga", "Tej kopii nie ma już na liście (pliki mogły zostać nadpisane przez kolejny przebieg). Wybierz inną na karcie Kopie.")];
  const sources = brSources(server).list;
  const head = blok({ klucz: "br-punkt", tytul: brPointLabel(point, sources) + " · " + dataGodzina(point.created), klasaTytulu: "k-tytul-karty", podtytul: point.content + " · " + brSizeText(point) },
    h("p", null, plakietka("neutralna", brTypeLabel(point)), point.corrupt ? plakietka("krytyczne", "Uszkodzony") : null, point.mounted ? plakietka("info", "Otwarty tylko do odczytu") : null),
    point.mounted ? h("p", null, h("button", { type: "button", klasa: "przycisk przycisk-maly przycisk-obrys", disabled: brState.mounting ? true : null, klucz: "br|odmontuj", onclick: () => brUnmount(server) }, brState.mounting === "odmontuj" ? "Odmontowuję…" : "Odmontuj kopię")) : null);
  if (!brCanBrowse(point)) return [brServerPicker(server, "przegladanie", { panel: pointId }), brNotice(), head, komunikat("krytyczne", "Ta kopia jest oznaczona jako uszkodzona, więc nie można jej przeglądać ani z niej przywracać.")];
  if (brNeedsOpening(point)) {
    return [brServerPicker(server, "przegladanie", { panel: pointId }), brNotice(), head, komunikat("info", "To obraz całej maszyny. Żeby przeglądać pliki, trzeba go otworzyć tylko do odczytu; łączenie z repozytorium w chmurze trwa kilka minut, a otwarty może być jeden punkt naraz.",
      h("button", { type: "button", klasa: "przycisk", disabled: brState.mounting ? true : null, klucz: "br|otworz-punkt", onclick: () => brMount(server, point) }, brState.mounting === point.id ? "Otwieram…" : "Otwórz kopię"))];
  }
  const directory = params.katalog && brValidPath(params.katalog) ? params.katalog : "/";
  const treeKey = ["tree", server, point.id, directory].join("|");
  const tree = brResource(treeKey);
  brLoad(treeKey, "/api/backup-restore/drzewo", { serwer: server, point: point.id, path: directory }, { ttl: BR_TTL_MS });
  const entries = tree.data ? brFilterEntries(tablica(tree.data.entries), params.q) : [];
  const crumbs = h("nav", { klasa: "backup-restore-okruszki", "aria-label": "Ścieżka w kopii", klucz: "br|okruszki" }, h("ol", null, brCrumbs(directory).map((c, i, all) => h("li", { klucz: "br|okruszek|" + c.path },
    i === all.length - 1 ? h("span", { "aria-current": "page" }, c.name) : h("a", { href: brAddress({ karta: "przegladanie", serwer: server, panel: point.id, katalog: c.path }) }, c.name)))));
  const table = !tree.data ? (tree.error ? brErrorBlock(tree, "br|drzewo", () => { brResources.delete(treeKey); odswiezWidok(); }) : ladowanie("Wczytuję zawartość kopii…", "br|drzewo|ladowanie"))
    : [h("div", { klasa: "backup-restore-pasek-wpisow", klucz: "br|pasek-wpisow" },
      h("label", { klasa: "backup-restore-pole" }, h("span", null, "Filtruj nazwy w tym katalogu"), h("input", { type: "search", klucz: "br|filtr-wpisow", wartosc: params.q || "", autocomplete: "off", oninput: (e) => { zmienParametryAdresu({ q: e.target.value || null }); odswiezWidok(); } })),
      directory !== "/" ? h("a", { klasa: "przycisk przycisk-maly przycisk-obrys", href: brAddress({ karta: "przegladanie", serwer: server, panel: point.id, katalog: brParentPath(directory) }), klucz: "br|w-gore" }, "W górę") : null),
    entries.length ? h("div", { klasa: "tabela-plikow-ramka", tabindex: "0", rola: "group", "aria-label": "Zawartość kopii: " + directory, klucz: "br|wpisy-tabela" }, h("table", { klasa: "tabela-plikow backup-restore-tabela" },
      h("thead", null, h("tr", null,
        h("th", { scope: "col", klasa: "tabela-plikow-kol-wybor" }, h("input", { type: "checkbox", klucz: "br|wybor-wszystkich", "aria-label": "Zaznacz wszystkie wpisy w tym katalogu", checked: brState.selection.point === point.id && entries.length > 0 && entries.filter((e) => e.type !== "other").every((e) => brState.selection.paths.includes(e.path)) ? true : null,
          onchange: () => { brState.selection = brToggleAll(brState.selection, point.id, entries); odswiezWidok(); } })),
        h("th", { scope: "col" }, "Nazwa"), h("th", { scope: "col", klasa: "tabela-plikow-kol-liczba" }, "Rozmiar"), h("th", { scope: "col", klasa: "tabela-plikow-kol-data" }, "Zmieniono"), h("th", { scope: "col", klasa: "tabela-plikow-kol-akcje" }, h("span", { klasa: "tylko-czytnik" }, "Działania")))),
      h("tbody", null, entries.map((e) => brEntryRow(e, server, point, directory)))))
      : pustyKomunikat(params.q ? "Żaden wpis nie pasuje do filtra." : "Ten katalog jest pusty.", "info"),
    tree.data && tree.data.truncated ? komunikat("info", "Pokazano pierwsze " + tablica(tree.data.entries).length + " z " + tree.data.total + " wpisów. Zawęź listę filtrem nazw.") : null];
  return [brServerPicker(server, "przegladanie", { panel: pointId }), brNotice(), head,
    blok({ klucz: "br-zawartosc", tytul: "Zawartość kopii", klasaTytulu: "k-tytul-karty", podtytul: "Kopia jest tylko do odczytu. Zaznacz kilka plików albo katalogów i przywróć je jednym oknem potwierdzenia." }, crumbs, table, brSelectionBar(server, point)),
    brPreviewBlock()];
}

/* ---------- Szukanie pliku we wszystkich kopiach ---------- */
function brRunSearch(server, pattern, source) {
  zmienParametryAdresu({ q: pattern, zrodlo: source === "wszystkie" ? null : source });
  brResources.delete(["search", server, pattern, source].join("|"));
  odswiezWidok();
}

function brSearchView(server, params) {
  const sources = brSources(server).list;
  brLoad("sources|" + server, "/api/backup-restore/zrodla", { serwer: server });
  brLoad("points|" + server, "/api/backup-restore/punkty", { serwer: server });
  const pattern = (params.q || "").trim();
  const source = params.zrodlo || "wszystkie";
  const key = ["search", server, pattern, source].join("|");
  const resource = brResource(key);
  if (brSearchValid(pattern) && !resource.at && !resource.loading) brLoad(key, "/api/backup-restore/szukaj", { serwer: server, pattern, ...(source !== "wszystkie" ? { source } : {}) }, { limit: 120000 });
  const form = h("form", { klasa: "backup-restore-formularz backup-restore-szukaj", rola: "search", "aria-label": "Szukanie pliku we wszystkich kopiach", klucz: "br|szukaj-formularz",
    onsubmit: (e) => {
      e.preventDefault();
      const data = new FormData(e.target);
      const value = String(data.get("wzor") || "").trim();
      if (brSearchValid(value)) brRunSearch(server, value, String(data.get("zrodlo") || "wszystkie"));
    } },
  h("label", { klasa: "backup-restore-pole" }, h("span", null, "Nazwa pliku (część nazwy albo wzór z * i ?)"), h("input", { type: "search", name: "wzor", klucz: "br|szukaj-pole", wartosc: params.q || "", placeholder: "np. config albo *.dump", autocomplete: "off" })),
  h("label", { klasa: "backup-restore-pole" }, h("span", null, "Źródło"), h("select", { name: "zrodlo", klucz: "br|szukaj-zrodlo" },
    [{ id: "wszystkie", name: "Wszystkie źródła" }, ...sources].map((s) => h("option", { value: s.id, selected: s.id === source ? true : null }, s.name)))),
  h("button", { type: "submit", klasa: "przycisk", klucz: "br|szukaj-przycisk" }, "Szukaj"));
  let results;
  if (!brSearchValid(pattern)) results = pustyKomunikat("Wpisz co najmniej dwa znaki nazwy pliku.", "info");
  else if (resource.loading || (!resource.data && !resource.error)) results = ladowanie("Przeszukuję kopie…", "br|szukaj|ladowanie");
  else if (resource.error) results = brErrorBlock(resource, "br|szukaj", () => { brResources.delete(key); odswiezWidok(); });
  else results = brSearchResults(server, resource.data, sources);
  return [brServerPicker(server, "szukanie"), brNotice(), blok({ klucz: "br-szukanie", tytul: "Szukanie pliku", klasaTytulu: "k-tytul-karty", podtytul: "Szukam nazwy we wszystkich kopiach plikowych i w otwartym punkcie obrazu maszyny (otwarty może być jeden naraz)." }, form, results)];
}

function brSearchResults(server, data, sources) {
  const groups = brSearchGroups(tablica(data.results));
  const notes = tablica(data.skipped).map((s) => komunikat("info", brSourceName(sources, s.source) + ": " + s.message));
  const summary = h("p", { klasa: "k-maly", rola: "status", klucz: "br|szukaj|podsumowanie" }, "Przeszukano " + ilosc(data.scanned_points, "kopię", "kopie", "kopii") + ", " + ilosc(data.scanned_entries, "wpis", "wpisy", "wpisów") + "; znaleziono " + ilosc(tablica(data.results).length, "wpis", "wpisy", "wpisów") + (data.truncated ? " (wynik obcięto — zawęź wzór)." : "."));
  if (!groups.length) return [notes, summary, pustyKomunikat("Nie znaleziono pliku o takiej nazwie w żadnej kopii.", "info")];
  return [notes, summary, groups.map((g) => {
    const point = { id: g.point, created: g.created, source: g.source, kind: g.point.startsWith("veeam:") ? "image" : "files" };
    const selected = brState.selection.point === g.point ? brState.selection.paths.length : 0;
    return h("section", { klasa: "backup-restore-grupa", klucz: "br|grupa|" + g.point, "aria-label": brSourceName(sources, g.source) + ", " + dataGodzina(g.created) },
      h("div", { klasa: "backup-restore-grupa-glowa" }, h("h3", { klasa: "backup-restore-grupa-tytul" }, brSourceName(sources, g.source) + " · " + dataGodzina(g.created)),
        h("span", { klasa: "backup-restore-grupa-akcje" },
          h("a", { klasa: "przycisk przycisk-maly przycisk-obrys", href: brAddress({ karta: "przegladanie", serwer: server, panel: g.point }), klucz: "br|grupa|" + g.point + "|przegladaj" }, "Przeglądaj kopię"),
          selected ? h("button", { type: "button", klasa: "przycisk przycisk-maly", klucz: "br|grupa|" + g.point + "|przywroc", onclick: () => brOpenRestore(server, point) }, "Przywróć zaznaczone (" + selected + ")…") : null)),
      h("div", { klasa: "tabela-plikow-ramka", tabindex: "0", rola: "group", "aria-label": "Wyniki w kopii z " + dataGodzina(g.created), klucz: "br|grupa|" + g.point + "|tabela" }, h("table", { klasa: "tabela-plikow backup-restore-tabela" },
        h("thead", null, h("tr", null, h("th", { scope: "col", klasa: "tabela-plikow-kol-wybor" }, h("span", { klasa: "tylko-czytnik" }, "Wybór")), h("th", { scope: "col" }, "Ścieżka w kopii"), h("th", { scope: "col", klasa: "tabela-plikow-kol-liczba" }, "Rozmiar"), h("th", { scope: "col", klasa: "tabela-plikow-kol-data" }, "Zmieniono"))),
        h("tbody", null, g.results.map((r) => h("tr", { klucz: "br|wynik|" + g.point + "|" + r.path, klasa: brIsSelected(brState.selection, g.point, r.path) ? "tabela-plikow-zaznaczony" : null },
          h("td", { klasa: "tabela-plikow-kol-wybor" }, h("input", { type: "checkbox", klucz: "br|wynik-wybor|" + g.point + "|" + r.path, checked: brIsSelected(brState.selection, g.point, r.path) ? true : null, "aria-label": "Zaznacz do przywrócenia: " + r.path, onchange: () => { brState.selection = brToggle(brState.selection, g.point, r.path); odswiezWidok(); } })),
          h("td", { klasa: "tabela-plikow-kol-nazwa" }, h("a", { klasa: "tabela-plikow-nazwa", href: brAddress({ karta: "przegladanie", serwer: server, panel: g.point, katalog: r.type === "directory" ? r.path : brParentPath(r.path) }) }, ikona(r.type === "directory" ? "katalog" : "plik"), h("span", null, r.path))),
          h("td", { klasa: "tabela-plikow-kol-liczba" }, Number.isFinite(r.size_bytes) ? bajty(r.size_bytes) : "—"),
          h("td", { klasa: "tabela-plikow-kol-data" }, r.modified ? dataGodzina(r.modified) : "—")))))));
  })];
}

/* ---------- Historia przywracań ---------- */
function brHistoryView(server) {
  const key = "history|" + server;
  brLoad(key, "/api/backup-restore/historia", { serwer: server }, { ttl: BR_HISTORY_TTL_MS });
  const resource = brResource(key);
  let content;
  if (!resource.data) content = resource.error ? brErrorBlock(resource, "br|historia", () => { brResources.delete(key); odswiezWidok(); }) : ladowanie("Wczytuję historię…", "br|historia|ladowanie");
  else {
    const rows = tablica(resource.data.wpisy).map(brHistoryRow);
    content = rows.length ? h("div", { klasa: "tabela-plikow-ramka", tabindex: "0", rola: "group", "aria-label": "Historia przywracania", klucz: "br|historia-tabela" }, h("table", { klasa: "tabela-plikow backup-restore-tabela" },
      h("thead", null, h("tr", null, ["Kiedy", "Wynik", "Tryb", "Wpisy", "Opis"].map((c) => h("th", { scope: "col" }, c)))),
      h("tbody", null, rows.map((r, i) => h("tr", { klucz: "br|historia|" + i + "|" + r.time },
        h("td", { klasa: "tabela-plikow-kol-data" }, dataGodzina(r.time)), h("td", null, plakietka(r.ok ? "ok" : "krytyczne", brResultLabel(r.result))), h("td", null, r.mode), h("td", null, String(r.count)),
        h("td", null, r.message, r.paths.length ? h("span", { klasa: "k-maly backup-restore-druga-linia" }, r.paths.slice(0, 5).join(", ") + (r.count > 5 ? "…" : "")) : null))))))
      : pustyKomunikat("Nie przywrócono jeszcze niczego ze strony Przywracanie.", "info");
  }
  return [brServerPicker(server, "historia"), blok({ klucz: "br-historia", tytul: "Historia przywracania", klasaTytulu: "k-tytul-karty", podtytul: "Każde przywrócenie to akcja z oknem potwierdzenia i wpisem w dzienniku; tu wykonania i odmowy dla tego serwera." }, content)];
}

/* ---------- Strona ---------- */
function brReload(server, tab) {
  for (const key of [...brResources.keys()]) {
    const parts = key.split("|");
    if (parts[1] === server && (tab !== "historia" || parts[0] === "history")) brResources.delete(key);
  }
  odswiezWidok();
}

export function widokPrzywracania(t) {
  const params = (t && t.parametry) || {};
  const tab = brTab(params.karta);
  const server = brServer(t);
  const base = {
    tytul: "Przywracanie · " + BR_TAB_LABELS[tab] + (server ? " · " + server : ""), kicker: nadtytulTrasy("backup-restore"), h1: "Przywracanie",
    lead: "Kopie zapasowe obu serwerów: oś czasu, przeglądanie zawartości, porównanie pliku z obecnym, szukanie we wszystkich kopiach i przywrócenie kilku plików jednym oknem.",
    tabs: brTabs(tab, server, params.panel),
  };
  if (!brConnected()) return Object.assign(base, { tresc: [komunikat("info", "Przywracanie jest dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  if (!server) return Object.assign(base, { tresc: [komunikat("uwaga", "Strona nie zna żadnego serwera.")] });
  const ctx = kontekstSerwera(server);
  const points = brResource("points|" + server);
  Object.assign(base, { refresh: () => brReload(server, tab), freshness: { at: points.at || null, source: "manual", connected: brConnected() } });
  if (tab === "kopie") {
    brLoad("sources|" + server, "/api/backup-restore/zrodla", { serwer: server });
    brLoad("points|" + server, "/api/backup-restore/punkty", { serwer: server });
    return Object.assign(base, { statystyki: brStats(server, ctx), tresc: [brServerPicker(server, "kopie"), brNotice(), brAlarmsBlock(ctx), brTasksBlock(ctx), brSourcesBlock(ctx, server, "kopie"), brTimelineBlock(server, params)] });
  }
  if (tab === "przegladanie") return Object.assign(base, { tresc: brBrowseView(server, params, ctx) });
  if (tab === "szukanie") return Object.assign(base, { tresc: brSearchView(server, params) });
  return Object.assign(base, { tresc: brHistoryView(server) });
}
