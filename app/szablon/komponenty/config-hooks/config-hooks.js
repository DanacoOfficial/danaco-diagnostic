import { h } from "../../wspolne/drzewo-dom.js";
import { ilosc, tablica } from "../../wspolne/formatowanie.js";
import { serweryRaportu, zadaniePodkartyZasobow } from "../../wspolne/config-model.js";
import { nawiguj } from "../../wspolne/historia-przegladarki.js";
import { ETYKIETY_RYZYKA } from "../../wspolne/dla-obszarow.js";
import { rozbierzRozniceZunifikowane } from "../../wspolne/roznice-model.js";
import { adresDanacoConfig, adresMiejscaConfig } from "../../wspolne/trasy.js";
import { podgladZasobu } from "../../wspolne/config-zasoby-dane.js";
import { kontekstZapisuZasobu } from "../../wspolne/config-zasoby-akcje.js";
import { bladPobierania, ladowanie } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import {
  REGULY_POZIOMY_AKCJI, REGULY_ZAKRESY_AGENTOW, REGULY_POLA_WARUNKOW, REGULY_OPERATORY_WARUNKOW, REGULY_POZIOMY_POWIADOMIEN, REGULY_TYPY_WZORCOW, REGULY_ZAKRESY_SERWEROW, REGULY_ETYKIETY_STANU,
  REGULY_POZIOMY_STANU, REGULY_SZABLONY, REGULY_WYNIKI_PROBY, regulyWpis, regulyPobierz, regulyPobierzZainstalowane, regulyWpisZainstalowanych, regulyPobierzDziennik, regulyPobierzZasieg, regulyWpisDziennika, regulyNowa, regulyOdczytajProbe24h, regulyOdswiezPoZmianie,
  regulyWpisZasiegu, regulyStartProby24h, regulyProbaZdarzenia, regulySprawdz,
} from "../../wspolne/config-hooks-data.js";
import { blok } from "../blok/blok.js";
import { komunikat } from "../komunikat/komunikat.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { widokRoznic } from "../roznice/roznice.js";

/* ---------- Karta „Hooki”: reguły hooków jako dane (hook-rules.json): lista z przełącznikami, formularz, podgląd różnic, próby, dziennik i wyłącznik awaryjny ---------- */
const REGULY_WAZNOSC_PODGLADU_MS = 30 * 60 * 1000;
const REGULY_ODPYTYWANIE_MS = 1500;
const REGULY_PROBY_ODPYTYWANIA = 40;
const REGULY_NADTYTUL = "Danaco Config";
const OCENY_RYZYKA_REGUL = { niskie: "ok", srednie: "uwaga", wysokie: "krytyczne" };
const stanRegul = {
  baza: null, wersja: 0, wybrana: null, regula: null, zmienione: false, sprawdzenie: null, podglad: null, podgladWygasaO: 0, trwa: false, blad: null,
  zakladkaPodgladu: "zapis", zakladkaProby: "zdarzenie", proba: { narzedzie: "Bash", tekst: "", konto: "", miejsce: "", agent: "main", trwa: false, wynik: null, blad: null },
  proba24: { trwa: false, wynik: null, blad: null },
  zainstalowane: { serwer: null, miejsce: "" },
};

function regulyKopiuj(x) {
  return JSON.parse(JSON.stringify(x));
}

function regulyIdentyfikator(text) {
  return String(text).toLowerCase().replace(/ł/g, "l").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 48);
}

/* Reguła w postaci zapisywanej: bez pustych sekcji i bez pól niezwiązanych z typem akcji. */
function regulyOczysc(rule) {
  const r = regulyKopiuj(rule);
  if (!r.description) delete r.description;
  r.tool = r.tool ? r.tool : null;
  if (!r.pattern || ((!r.pattern.values || !r.pattern.values.length) && !r.pattern.regex && r.pattern.type !== "input_field")) delete r.pattern;
  else {
    if (r.pattern.type === "regex_text") delete r.pattern.values; else delete r.pattern.regex;
    if (r.pattern.type !== "input_field") delete r.pattern.field;
    if (!r.pattern.negate) delete r.pattern.negate;
  }
  if (!r.release || !r.release.length) delete r.release;
  if (!r.conditions || !r.conditions.rows || !r.conditions.rows.length) delete r.conditions;
  const scope = r.scope || {};
  for (const k of ["servers", "places", "accounts", "projects", "subagent_types"]) if (!scope[k] || !scope[k].length) delete scope[k];
  if (Object.keys(scope).length) r.scope = scope; else delete r.scope;
  const a = r.action;
  const keep = { block: [], allow: [], ask: [], add_context: ["text"], run: ["command", "args", "background", "result_as_context"], notify: ["level", "min_interval_s"], log: [] }[a.type] || [];
  for (const k of Object.keys(a)) if (k !== "type" && k !== "timeout_s" && !keep.includes(k)) delete a[k];
  if (a.args && !a.args.length) delete a.args;
  if (!a.background) delete a.background;
  if (!a.result_as_context) delete a.result_as_context;
  if (!r.auto_disable || !Object.keys(r.auto_disable).length) delete r.auto_disable;
  return r;
}

function regulyZmieniono() {
  stanRegul.zmienione = true;
  Object.assign(stanRegul, { podglad: null, sprawdzenie: null, blad: null });
  odswiezWidok();
}

function regulyPrzebuduj() {
  stanRegul.wersja += 1;
  regulyZmieniono();
}

function regulyWybierz(rule) {
  Object.assign(stanRegul, { wybrana: rule ? rule.id : "", regula: rule ? regulyKopiuj(rule) : regulyNowa(), zmienione: false, sprawdzenie: null, podglad: null, blad: null, wersja: stanRegul.wersja + 1 });
  Object.assign(stanRegul.proba, { wynik: null, blad: null });
  Object.assign(stanRegul.proba24, { wynik: null, blad: null });
  odswiezWidok();
}

function regulyZSzablonu(template) {
  const rule = Object.assign(regulyNowa(), regulyKopiuj(template.rule), { id: template.id, name: template.name, description: template.opis, state: "log_only" });
  Object.assign(stanRegul, { wybrana: "", regula: rule, zmienione: true, sprawdzenie: null, podglad: null, blad: null, wersja: stanRegul.wersja + 1 });
  Object.assign(stanRegul.proba, { wynik: null, blad: null });
  Object.assign(stanRegul.proba24, { wynik: null, blad: null });
  odswiezWidok();
}

function regulyWyborSzablonu(key) {
  return h("div", { klasa: "pole config-hooks-szablon", klucz: "reguly|szablon-pole|" + key }, h("select", { klucz: "reguly|szablon|" + key + "|" + stanRegul.wersja, etykieta: "Nowa reguła z szablonu",
    opis: "Wypełnia formularz gotową regułą w trybie „Tylko dziennik”; zapis nadal wymaga podglądu i potwierdzenia.",
    onchange: (e) => { const t = REGULY_SZABLONY.find((x) => x.id === e.target.value); if (t) regulyZSzablonu(t); } },
  h("option", { value: "" }, "Z szablonu…"), REGULY_SZABLONY.map((t) => h("option", { value: t.id }, t.name))));
}

function regulyStanPusty() {
  return h("div", { klasa: "config-hooks-pusto", klucz: "reguly|brak-regul" },
    h("p", { klasa: "config-hooks-pusto-tytul" }, "Nie ma jeszcze własnych reguł"),
    h("p", { klasa: "przyciszone" }, "Własna reguła działa od następnego zdarzenia, bez ponownego uruchamiania sesji. Szablon zaczyna w trybie „Tylko dziennik”: zapisuje w dzienniku, co by zrobił, i niczego nie blokuje, dopóki go nie włączysz."),
    h("div", { klasa: "config-hooks-rzad" }, h("button", { type: "button", klasa: "przycisk okno-przycisk", onclick: () => regulyWybierz(null), opis: "Otwiera pusty formularz nowej reguły." }, "Dodaj regułę"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", onclick: regulyIdzDoHistorii, opis: "Historia zapisów reguł: różnice każdej zmiany i cofnięcie przez okno potwierdzenia." }, "Historia i cofanie")),
    h("ul", { klasa: "config-hooks-szablony" }, REGULY_SZABLONY.map((t) => h("li", { klucz: "reguly|szablon|" + t.id },
      h("button", { type: "button", klasa: "config-hooks-szablon-przycisk", onclick: () => regulyZSzablonu(t), opis: "Wypełnia formularz tym szablonem w trybie „Tylko dziennik”." },
        h("span", { klasa: "config-hooks-nazwa" }, t.name), h("span", { klasa: "przyciszone" }, t.opis))))));
}

/* ---------- Zainstalowane hooki (polityka zarządzana i miejsca) oraz wywołania z 24 godzin; tylko odczyt, zmiany w edytorach polityki i miejsca ---------- */
function regulyIdzDoPolityki() {
  zadaniePodkartyZasobow.id = "polityka";
  nawiguj(adresDanacoConfig("zasoby"));
}

/* Historia zmian reguł (różnice każdego zapisu i cofnięcie przez okno potwierdzenia) w karcie „Instrukcje i polityka” › Historia z filtrem „Reguły hooków”. */
function regulyIdzDoHistorii() {
  zadaniePodkartyZasobow.id = "historia";
  zadaniePodkartyZasobow.rodzaj = "hook-rules";
  nawiguj(adresDanacoConfig("zasoby"));
}

function regulyWierszeZainstalowanych(hooks, place) {
  return h("table", { klasa: "config-hooks-tabela", klucz: "reguly|zainstalowane|" + (place || "polityka") },
    h("thead", null, h("tr", null, ["Zdarzenie", "Dopasowanie", "Polecenie", "Limit", "Źródło", "Stan", "Opis"].map((t, i) => h("th", { scope: "col", klasa: i === 3 ? "config-hooks-liczba" : null }, t)))),
    h("tbody", null, hooks.map((x, i) => h("tr", { klucz: "reguly|zainstalowany|" + i + "|" + x.polecenie },
      h("td", { opis: x.zdarzenie }, x.zdarzenie_opis),
      h("td", { klasa: "config-hooks-mono" }, x.matcher || "wszystko"),
      h("td", { klasa: "config-hooks-mono config-hooks-polecenie" }, x.polecenie),
      h("td", { klasa: "config-hooks-liczba" }, x.limit_s == null ? "—" : x.limit_s + " s"),
      h("td", null, x.zrodlo === "polityka" ? "Polityka serwera" : "Miejsce"),
      h("td", null, x.pominiety === "pelny" ? plakietka("neutralna", "Pominięty", "Miejsce wyłącza ten hook ustawieniem „pomijane” (zmienna DANACO_SKIPPED_HOOKS, plik hooki.json).")
        : x.pominiety === "czesciowy" ? plakietka("info", "Częściowo", "Miejsce wyłącza część zasad tego hooka ustawieniem „pomijane” (plik hooki.json).") : plakietka("ok", "Działa", null)),
      h("td", { klasa: "config-hooks-opis" }, x.opis)))));
}

function regulySekcjaZainstalowanych(server, data) {
  const s = data.serwery[server] || { polityka: [], miejsca: [] };
  const place = s.miejsca.find((m) => m.id === stanRegul.zainstalowane.miejsce) || null;
  const hooks = place ? place.hooki : s.polityka;
  const change = place
    ? h("a", { klasa: "przycisk przycisk-obrys przycisk-maly", href: adresMiejscaConfig(place.id, true), opis: "Hooki miejsca (pomijane i dodatkowe) zmienia edytor miejsca; zapis idzie zwykłym podglądem i potwierdzeniem." }, "Zmień w edytorze miejsca")
    : h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", onclick: regulyIdzDoPolityki, opis: "Hooki polityki serwera, ich limity czasu i wyłączenie zmienia karta „Polityka serwera”." }, "Zmień w polityce serwera");
  return [
    h("div", { klasa: "config-hooks-rzad", klucz: "reguly|zainstalowane-pasek" },
      h("div", { klasa: "config-hooks-segment", rola: "group", "aria-label": "Serwer", klucz: "reguly|zainstalowane-serwer" }, Object.keys(data.serwery).map((x) => h("button", {
        type: "button", "aria-pressed": x === server ? "true" : "false", klucz: "reguly|zainstalowane-serwer|" + x,
        onclick: () => { stanRegul.zainstalowane.serwer = x; stanRegul.zainstalowane.miejsce = ""; odswiezWidok(); } }, x))),
      h("div", { klasa: "pole config-hooks-pole-wyboru" }, h("label", { for: "config-hooks-miejsce" }, "Miejsce"),
        h("select", { id: "config-hooks-miejsce", klucz: "reguly|zainstalowane-miejsce|" + server,
          onchange: (e) => { stanRegul.zainstalowane.miejsce = e.target.value; odswiezWidok(); } },
        h("option", { value: "", selected: place ? null : "" }, "Polityka serwera — " + ilosc(s.polityka.length, "hook", "hooki", "hooków") + ", wszystkie sesje"),
        s.miejsca.map((m) => h("option", { value: m.id, selected: place && place.id === m.id ? "" : null }, m.id + " — " + ilosc(m.hooki.length, "hook", "hooki", "hooków") + (m.z_polityki ? "" : ", bez polityki serwera"))))),
      h("span", { klasa: "config-hooks-do-prawej" }, change)),
    s.blad_polityki ? komunikat("uwaga", "Nie udało się odczytać polityki serwera " + server + ": " + s.blad_polityki, null) : null,
    place && !place.z_polityki ? komunikat("info", "To miejsce nie przejmuje hooków polityki serwera; działają w nim tylko hooki dodatkowe miejsca.", null) : null,
    hooks.length ? regulyWierszeZainstalowanych(hooks, place && place.id) : h("p", { klasa: "przyciszone", klucz: "reguly|zainstalowane-brak" }, "Brak hooków w tym miejscu."),
  ];
}

function regulySekcjaStatystyk(server, data) {
  const st = (data.statystyki || {})[server];
  if (!st) return h("p", { klasa: "przyciszone", klucz: "reguly|wywolania-brak-serwera" }, "Serwer " + server + " nie przekazał wywołań hooków.");
  if (st.blad) return komunikat("uwaga", "Wywołania hooków z " + server + " są niedostępne: " + st.blad, null);
  const groups = tablica(st.grupy);
  return [
    h("p", { klasa: "przyciszone", klucz: "reguly|wywolania-opis" }, "Z zapisów rozmów z 24 godzin (" + st.pliki + " plików" + (st.czesciowe ? ", odczyt częściowy" : "") + "). Klient zapisuje wywołanie tylko wtedy, gdy hook coś zwrócił albo zablokował, więc liczby to dolna granica."),
    groups.length ? h("table", { klasa: "config-hooks-tabela", klucz: "reguly|wywolania|" + server },
      h("thead", null, h("tr", null, ["Program", "Zdarzenie", "Wywołania", "Blokady", "Błędy", "Średnio", "Najdłużej"].map((t, i) => h("th", { scope: "col", klasa: i >= 2 ? "config-hooks-liczba" : null }, t)))),
      h("tbody", null, groups.map((g) => h("tr", { klucz: "reguly|wywolanie|" + g.program + "|" + g.zdarzenie },
        h("td", { klasa: "config-hooks-mono" }, g.program), h("td", null, (data.zdarzenia || {})[g.zdarzenie] || g.zdarzenie),
        h("td", { klasa: "config-hooks-liczba" }, String(g.wywolania)),
        h("td", { klasa: "config-hooks-liczba" }, g.blokady ? plakietka("uwaga", String(g.blokady), "Hook zablokował narzędzie albo polecenie dla modelu.") : "0"),
        h("td", { klasa: "config-hooks-liczba" }, g.bledy ? plakietka("krytyczne", String(g.bledy), "Hook zakończył się błędem (kod wyjścia inny niż 0 i 2).") : "0"),
        h("td", { klasa: "config-hooks-liczba" }, g.czas_ms_sredni == null ? "—" : g.czas_ms_sredni + " ms"),
        h("td", { klasa: "config-hooks-liczba" }, g.czas_ms_maks ? g.czas_ms_maks + " ms" : "—"))))) : h("p", { klasa: "przyciszone", klucz: "reguly|wywolania-puste" }, "Brak zapisanych wywołań hooków w ostatnich 24 godzinach."),
  ];
}

function regulyZainstalowane() {
  const entry = regulyWpisZainstalowanych();
  regulyPobierzZainstalowane(false);
  if (!entry.dane) {
    return blok({ klucz: "config-hooks-zainstalowane", tytul: "Zainstalowane hooki", klasaTytulu: "k-tytul-karty" },
      entry.blad ? bladPobierania(entry.blad, () => regulyPobierzZainstalowane(true), "reguly|zainstalowane-blad") : ladowanie("Wczytuję zainstalowane hooki i wywołania z 24 godzin…", "reguly|zainstalowane-ladowanie"));
  }
  const data = entry.dane;
  const servers = Object.keys(data.serwery);
  const server = servers.includes(stanRegul.zainstalowane.serwer) ? stanRegul.zainstalowane.serwer : (servers.includes(data.serwer) ? data.serwer : servers[0]);
  return [
    blok({ klucz: "config-hooks-zainstalowane", tytul: "Zainstalowane hooki", klasaTytulu: "k-tytul-karty",
      podtytul: "Hooki — skrypty uruchamiane przez Code CLI przy zdarzeniach — wbudowane w polityce zarządzanej serwera i w miejscach Code CLI: zdarzenie, dopasowanie, polecenie, limit czasu i źródło.",
    },
    regulySekcjaZainstalowanych(server, data)),
    blok({ klucz: "config-hooks-wywolania", tytul: "Wywołania w 24 h · " + server, klasaTytulu: "k-tytul-karty" }, regulySekcjaStatystyk(server, data)),
  ];
}

function regulySynchronizuj(data) {
  if (stanRegul.baza === data.baza) return;
  const first = stanRegul.baza === null;
  stanRegul.baza = data.baza;
  stanRegul.wersja += 1;
  if (stanRegul.zmienione && !first) return;
  const current = stanRegul.wybrana ? tablica(data.dokument.rules).find((r) => r.id === stanRegul.wybrana) : null;
  if (current) stanRegul.regula = regulyKopiuj(current);
  else if (stanRegul.wybrana !== "") Object.assign(stanRegul, { wybrana: null, regula: null });
}

/* ---------- Pola formularza ---------- */
function regulyKlucz(name) {
  return "reguly|" + name + "|" + stanRegul.wersja;
}

function regulyPoleTekstu(label, id, value, onInput, extra) {
  const o = extra || {};
  return h("div", { klasa: "pole", klucz: regulyKlucz("pole|" + id) },
    h("label", { for: id }, label),
    h("input", { type: o.type || "text", id, klucz: regulyKlucz("in|" + id), wartosc: value === undefined || value === null ? "" : String(value), placeholder: o.placeholder || null, min: o.min || null, max: o.max || null,
      readonly: o.readonly ? true : null, klasa: o.mono ? "config-hooks-mono" : null, oninput: (e) => { onInput(e.target.value); if (!o.cicho) regulyZmieniono(); } }));
}

function regulyPoleWyboru(label, id, options, value, onChange) {
  return h("div", { klasa: "pole", klucz: regulyKlucz("pole|" + id) },
    h("label", { for: id }, label),
    h("select", { id, klucz: regulyKlucz("sel|" + id), onchange: (e) => { onChange(e.target.value); regulyPrzebuduj(); } },
      options.map(([v, t]) => h("option", { value: v, selected: v === value ? true : null, klucz: regulyKlucz("opt|" + id + "|" + v) }, t))));
}

function regulySegment(label, items, value, onPick) {
  return h("div", { klasa: "config-hooks-segment", rola: "group", "aria-label": label, klucz: regulyKlucz("seg|" + label) },
    items.map(([v, t]) => h("button", { type: "button", "aria-pressed": v === value ? "true" : "false", klucz: regulyKlucz("seg|" + label + "|" + v), onclick: () => { onPick(v); regulyPrzebuduj(); } }, t)));
}

function regulyZnaczniki(values, onRemove, name) {
  return h("div", { klasa: "config-hooks-chipy", klucz: regulyKlucz("chipy|" + name) }, values.map((v, i) => h("span", { klasa: "config-hooks-chip", klucz: regulyKlucz("chip|" + name + "|" + i) },
    v, h("button", { type: "button", klasa: "config-hooks-chip-usun", etykieta: "Usuń " + v, onclick: () => { onRemove(i); regulyPrzebuduj(); } }, "×"))));
}

function regulyPoleListy(label, id, list, onChange) {
  return regulyPoleTekstu(label, id, tablica(list).join(", "), (v) => onChange(v.split(/[\s,]+/).filter(Boolean)), { placeholder: "po przecinku", mono: true });
}

/* ---------- Sekcje formularza ---------- */
function regulyTozsamosc(data) {
  const r = stanRegul.regula;
  return h("fieldset", { klasa: "config-hooks-sekcja", klucz: regulyKlucz("sek|tozsamosc") }, h("legend", null, "Tożsamość"),
    h("div", { klasa: "config-hooks-siatka" },
      regulyPoleTekstu("Nazwa", "config-hooks-nazwa", r.name, (v) => { r.name = v; if (!stanRegul.wybrana) r.id = regulyIdentyfikator(v); }),
      regulyPoleTekstu("Identyfikator", "config-hooks-identyfikator", r.id, (v) => { r.id = v; }, { mono: true, readonly: !!stanRegul.wybrana })),
    regulyPoleTekstu("Etykieta", "config-hooks-etykieta", r.label, (v) => { r.label = v; }),
    h("div", { klasa: "config-hooks-chipy", "aria-label": "Zmienne etykiety", klucz: regulyKlucz("zmienne") }, tablica(data.zmienne).map((z) => h("button", { type: "button", klasa: "config-hooks-chip config-hooks-chip-zmienna",
      klucz: regulyKlucz("zmienna|" + z), opis: "Dopisuje zmienną do etykiety.", onclick: () => { r.label = (r.label || "") + "{" + z + "}"; regulyPrzebuduj(); } }, "{" + z + "}"))),
    regulyPoleTekstu("Opis (powód reguły)", "config-hooks-opis", r.description, (v) => { r.description = v; }));
}

function regulyWarunek(data) {
  const r = stanRegul.regula;
  const events = tablica(data.zdarzenia);
  const p = r.pattern || (r.pattern = { type: "program", values: [] });
  const idSzkicu = "config-hooks-wartosc-szkic";
  const dodajWartosc = () => {
    const pole = document.getElementById(idSzkicu);
    const v = pole ? pole.value.trim() : "";
    if (!v) return;
    p.values = tablica(p.values).concat(v);
    regulyPrzebuduj();
  };
  return h("fieldset", { klasa: "config-hooks-sekcja", klucz: regulyKlucz("sek|warunek") }, h("legend", null, "Warunek"),
    h("div", { klasa: "config-hooks-siatka" },
      regulyPoleWyboru("Zdarzenie", "config-hooks-zdarzenie", events.map((e) => [e.nazwa, e.nazwa + (e.zarejestrowane ? "" : " (bez hooka)")]), r.event, (v) => {
        r.event = v;
        const dozwolone = (events.find((e) => e.nazwa === v) || { akcje: [] }).akcje;
        if (dozwolone.length && !dozwolone.includes(r.action.type)) r.action.type = dozwolone.includes("log") ? "log" : dozwolone[0];
      }),
      regulyPoleTekstu("Narzędzie (dokładnie albo wyrażenie)", "config-hooks-narzedzie", r.tool, (v) => { r.tool = v; }, { mono: true, placeholder: "każde" }),
      regulyPoleWyboru("Wzorzec", "config-hooks-wzorzec", REGULY_TYPY_WZORCOW, p.type, (v) => { p.type = v; })),
    p.type === "regex_text" ? regulyPoleTekstu("Wyrażenie regularne", "config-hooks-wyrazenie", p.regex, (v) => { p.regex = v; }, { mono: true })
      : [regulyZnaczniki(tablica(p.values), (i) => { p.values = p.values.filter((_, j) => j !== i); }, "wartosci"),
        h("div", { klasa: "config-hooks-rzad", klucz: regulyKlucz("nowa-wartosc") },
          h("input", { type: "text", id: idSzkicu, klucz: regulyKlucz("in|" + idSzkicu), etykieta: "Nowa wartość wzorca", klasa: "config-hooks-mono", placeholder: "wartość wzorca",
            onkeydown: (e) => { if (e.key === "Enter") { e.preventDefault(); dodajWartosc(); } } }),
          h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", klucz: regulyKlucz("dodaj-wartosc"), onclick: dodajWartosc }, "Dodaj"))],
    p.type === "input_field" ? regulyPoleTekstu("Pole wejścia narzędzia", "config-hooks-pole", p.field, (v) => { p.field = v; }, { mono: true }) : null,
    h("label", { klasa: "config-hooks-rzad", klucz: regulyKlucz("negacja") }, h("input", { type: "checkbox", checked: p.negate ? true : null, klucz: regulyKlucz("in|negacja"),
      onchange: (e) => { p.negate = e.target.checked; regulyZmieniono(); } }), "Negacja (reguła działa, gdy wzorzec nie pasuje)"));
}

function regulyWartoscZwolnienia(r, type, key) {
  const wpis = tablica(r.release).find((x) => x.type === type);
  return wpis ? (key ? wpis[key] : true) : undefined;
}

function regulyUstawZwolnienie(r, type, wpis) {
  r.release = tablica(r.release).filter((x) => x.type !== type).concat(wpis ? [wpis] : []);
}

function regulyZwolnienie() {
  const r = stanRegul.regula;
  const minutes = regulyWartoscZwolnienia(r, "time", "minutes");
  return h("fieldset", { klasa: "config-hooks-sekcja", klucz: regulyKlucz("sek|zwolnienie") }, h("legend", null, "Zwolnienie"),
    h("div", { klasa: "config-hooks-siatka" },
      regulyPoleTekstu("Polecenie zwalniające", "config-hooks-zwolnienie-polecenie", regulyWartoscZwolnienia(r, "command", "command"), (v) => regulyUstawZwolnienie(r, "command", v.trim() ? { type: "command", command: v.trim() } : null), { mono: true, placeholder: "/blokada-web-on" }),
      regulyPoleTekstu("Czas zwolnienia (min)", "config-hooks-zwolnienie-czas", minutes, (v) => regulyUstawZwolnienie(r, "time", Number(v) > 0 ? { type: "time", minutes: Number(v) } : null), { type: "number", min: "1", max: "10080", placeholder: "brak" }),
      regulyPoleWyboru("Hasło", "config-hooks-zwolnienie-haslo", [["nie", "Nie zwalnia"], ["tak", "Zwalnia po /haslo"]], regulyWartoscZwolnienia(r, "password") ? "tak" : "nie", (v) => regulyUstawZwolnienie(r, "password", v === "tak" ? { type: "password" } : null))));
}

function regulyWartoscWarunku(row, text) {
  if (row.operator === "in_list") return text.split(",").map((x) => x.trim()).filter(Boolean);
  return /^-?\d+$/.test(text.trim()) && ["hour", "weekday", "order"].includes(row.field) ? Number(text) : text;
}

function regulyWarunkiDodatkowe() {
  const r = stanRegul.regula;
  const c = r.conditions || (r.conditions = { join: "and", rows: [] });
  const rows = tablica(c.rows);
  return h("fieldset", { klasa: "config-hooks-sekcja", klucz: regulyKlucz("sek|warunki") }, h("legend", null, "Warunki dodatkowe"),
    rows.map((row, i) => h("div", { klasa: "config-hooks-warunek", klucz: regulyKlucz("warunek|" + i) },
      regulyPoleWyboru("Pole", "config-hooks-warunek-pole-" + i, REGULY_POLA_WARUNKOW.concat(REGULY_POLA_WARUNKOW.some(([f]) => f === row.field) ? [] : [[row.field, row.field]]), row.field, (v) => { row.field = v; }),
      regulyPoleWyboru("Operator", "config-hooks-warunek-operator-" + i, REGULY_OPERATORY_WARUNKOW, row.operator, (v) => { row.operator = v; }),
      regulyPoleTekstu("Wartość", "config-hooks-warunek-wartosc-" + i, Array.isArray(row.value) ? row.value.join(", ") : row.value, (v) => { row.value = regulyWartoscWarunku(row, v); }),
      h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", etykieta: "Usuń warunek", klucz: regulyKlucz("warunek-usun|" + i), onclick: () => { c.rows = rows.filter((_, j) => j !== i); regulyPrzebuduj(); } }, "×"))),
    h("div", { klasa: "config-hooks-rzad", klucz: regulyKlucz("warunki-sterowanie") },
      regulySegment("Łączenie warunków", [["and", "I"], ["or", "LUB"]], c.join || "and", (v) => { c.join = v; }),
      h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", disabled: rows.length >= 12 ? true : null, klucz: regulyKlucz("warunek-dodaj"),
        onclick: () => { c.rows = rows.concat({ field: "agent", operator: "equals", value: "main" }); regulyPrzebuduj(); } }, "+ Warunek")));
}

function regulyDotknieteMiejsca(scope) {
  const entry = regulyWpisZasiegu();
  if (!entry.dane) return null;
  const p = tablica(entry.dane.miejsca);
  return p.filter((m) => (!tablica(scope.servers).length || m.serwery.some((s) => scope.servers.includes(s)))
    && (!tablica(scope.places).length || scope.places.includes(m.id)) && (!tablica(scope.projects).length || scope.projects.includes(m.id.split("/")[0]))).length;
}

function regulyZasieg() {
  const r = stanRegul.regula;
  const s = r.scope || (r.scope = { servers: [], agents: "all" });
  const touched = regulyDotknieteMiejsca(s);
  return h("fieldset", { klasa: "config-hooks-sekcja", klucz: regulyKlucz("sek|zakres") }, h("legend", null, "Zakres"),
    h("div", { klasa: "config-hooks-siatka" },
      regulyPoleWyboru("Serwer", "config-hooks-zakres-serwer", REGULY_ZAKRESY_SERWEROW, tablica(s.servers).length === 1 ? s.servers[0] : "", (v) => { s.servers = v ? [v] : []; }),
      regulyPoleWyboru("Agent", "config-hooks-zakres-agenci", REGULY_ZAKRESY_AGENTOW, s.agents || "all", (v) => { s.agents = v; }),
      regulyPoleListy("Miejsca (projekt/miejsce)", "config-hooks-zakres-miejsca", s.places, (v) => { s.places = v; }),
      regulyPoleListy("Konta", "config-hooks-zakres-konta", s.accounts, (v) => { s.accounts = v; }),
      regulyPoleListy("Projekty", "config-hooks-zakres-projekty", s.projects, (v) => { s.projects = v; })),
    plakietka("info", touched === null ? "Zasięg: liczę miejsca…" : "Dotknie " + touched + " miejsc", "Liczba miejsc nowego układu objętych serwerem, miejscem i projektem wybranymi powyżej.", regulyKlucz("zasieg")));
}

function regulyAkcja(data) {
  const r = stanRegul.regula;
  const a = r.action;
  const event = tablica(data.zdarzenia).find((e) => e.nazwa === r.event) || { akcje: [] };
  const labels = Object.fromEntries(tablica(data.akcje).map((x) => [x.id, x.etykieta]));
  const options = (event.akcje.length ? event.akcje : Object.keys(labels)).map((x) => [x, labels[x] || x]);
  return h("fieldset", { klasa: "config-hooks-sekcja", klucz: regulyKlucz("sek|akcja") }, h("legend", null, "Akcja"),
    h("div", { klasa: "config-hooks-siatka" },
      regulyPoleWyboru("Akcja", "config-hooks-akcja", options, a.type, (v) => { a.type = v; }),
      regulyPoleTekstu("Limit czasu (s)", "config-hooks-limit-czasu", a.timeout_s, (v) => { a.timeout_s = Number(v); }, { type: "number", min: "1", max: "60" }),
      regulyPoleTekstu("Kolejność", "config-hooks-kolejnosc", r.order, (v) => { r.order = Number(v); }, { type: "number", min: "1", max: "999" })),
    a.type === "add_context" ? regulyPoleTekstu("Tekst kontekstu", "config-hooks-tekst", a.text, (v) => { a.text = v; }) : null,
    a.type === "run" ? h("div", { klasa: "config-hooks-siatka", klucz: regulyKlucz("run") },
      regulyPoleTekstu("Polecenie (/usr/local/sbin/…)", "config-hooks-polecenie", a.command, (v) => { a.command = v; }, { mono: true }),
      regulyPoleTekstu("Argumenty", "config-hooks-argumenty", tablica(a.args).join(" "), (v) => { a.args = v.split(/\s+/).filter(Boolean); }, { mono: true }),
      regulyPoleWyboru("Tło", "config-hooks-w-tle", [["nie", "Czeka na wynik"], ["tak", "W tle"]], a.background ? "tak" : "nie", (v) => { a.background = v === "tak"; }),
      regulyPoleWyboru("Wynik jako kontekst", "config-hooks-kontekst-wyniku", [["nie", "Nie"], ["tak", "Tak"]], a.result_as_context ? "tak" : "nie", (v) => { a.result_as_context = v === "tak"; })) : null,
    a.type === "notify" ? h("div", { klasa: "config-hooks-siatka", klucz: regulyKlucz("notify") },
      regulyPoleWyboru("Poziom", "config-hooks-poziom", REGULY_POZIOMY_POWIADOMIEN, a.level || "warning", (v) => { a.level = v; }),
      regulyPoleTekstu("Najkrótszy odstęp (s)", "config-hooks-odstep", a.min_interval_s, (v) => { a.min_interval_s = Number(v); }, { type: "number", min: "0", max: "86400" })) : null,
    regulySegment("Stan reguły", Object.entries(REGULY_ETYKIETY_STANU), r.state, (v) => { r.state = v; }),
    r.action.type === "block" && r.state === "enabled" && !stanRegul.wybrana ? komunikat("info", "Nowa reguła blokująca zaczyna najlepiej od stanu „Tylko dziennik”: zapisuje, co by zablokowała, ale niczego nie blokuje.", null) : null);
}

function regulyZabezpieczenia() {
  const r = stanRegul.regula;
  const d = r.auto_disable || (r.auto_disable = {});
  return h("fieldset", { klasa: "config-hooks-sekcja", klucz: regulyKlucz("sek|zabezpieczenia") }, h("legend", null, "Zabezpieczenia"),
    h("div", { klasa: "config-hooks-siatka" },
      regulyPoleWyboru("Krytyczność", "config-hooks-waga", [["normal", "Zwykła"], ["guard", "Straż krytyczna (wymaga hasła)"]], r.criticality || "normal", (v) => { r.criticality = v; }),
      regulyPoleTekstu("Autowyłączenie: błędy", "config-hooks-auto-bledy", d.errors, (v) => { if (v) d.errors = Number(v); else delete d.errors; }, { type: "number", min: "1", max: "100", placeholder: "5" }),
      regulyPoleTekstu("Autowyłączenie: przekroczenia czasu", "config-hooks-auto-limity", d.timeouts, (v) => { if (v) d.timeouts = Number(v); else delete d.timeouts; }, { type: "number", min: "1", max: "100", placeholder: "3" }),
      regulyPoleTekstu("Okno autowyłączenia (min)", "config-hooks-auto-okno", d.window_min, (v) => { if (v) d.window_min = Number(v); else delete d.window_min; }, { type: "number", min: "1", max: "1440", placeholder: "60" })));
}

/* ---------- Zapis, podgląd, zmiany szybkie ---------- */
function regulyOtworzZapis(raport, podglad, zachowajZmiany) {
  otworzOknoAkcji(kontekstZapisuZasobu(raport.serwer_zapisu, podglad, () => {
    Object.assign(stanRegul, zachowajZmiany ? { baza: null } : { zmienione: false, podglad: null, sprawdzenie: null, baza: null });
    regulyOdswiezPoZmianie();
  }));
}

async function regulyPodglad(data, raport, otworzPoPodgladzie, operations) {
  const body = { baza: data.baza, operations };
  Object.assign(stanRegul, { trwa: true, blad: null });
  odswiezWidok();
  const v = await regulySprawdz(body);
  if (!v.ok) { Object.assign(stanRegul, { trwa: false, blad: v }); odswiezWidok(); return; }
  stanRegul.sprawdzenie = v.dane;
  if (!v.dane.ok) { stanRegul.trwa = false; odswiezWidok(); return; }
  const p = await podgladZasobu({ rodzaj: "hook-rules", autor: "wlasciciel", ...body });
  stanRegul.trwa = false;
  if (!p.ok) { stanRegul.blad = p; odswiezWidok(); return; }
  stanRegul.podglad = p.dane;
  stanRegul.podgladWygasaO = Date.now() + (p.dane.wygasa_s ? p.dane.wygasa_s * 1000 : REGULY_WAZNOSC_PODGLADU_MS);
  odswiezWidok();
  if (otworzPoPodgladzie) regulyOtworzZapis(raport, p.dane);
}

async function regulySzybkaZmiana(data, raport, operations) {
  Object.assign(stanRegul, { trwa: true, blad: null });
  odswiezWidok();
  const p = await podgladZasobu({ rodzaj: "hook-rules", autor: "wlasciciel", baza: data.baza, operations });
  stanRegul.trwa = false;
  if (!p.ok) { stanRegul.blad = p; odswiezWidok(); return; }
  odswiezWidok();
  regulyOtworzZapis(raport, p.dane, true);
}

function regulyPrzelacz(data, raport, rule) {
  const next = rule.state === "enabled" ? "disabled" : "enabled";
  regulySzybkaZmiana(data, raport, [{ op: "state", id: rule.id, state: next }]);
}

/* ---------- Wyłącznik awaryjny i wznowienie reguły ---------- */
function regulyPozostaleSerwery(raport) {
  return serweryRaportu(raport).filter((s) => s !== raport.serwer_zapisu);
}

function regulyKontekstWylacznika(raport, server, on) {
  return {
    serwer: server, akcja: "rules-kill-switch", cel: { stan: on ? "on" : "off" }, kicker: REGULY_NADTYTUL, tytul: on ? "Wyłączyć wszystkie reguły hooków?" : "Wznowić reguły hooków?",
    przycisk: on ? "Wyłącz reguły" : "Wznów reguły", tytulSukcesu: on ? "Reguły wyłączone" : "Reguły wznowione", tytulBledu: "Nie wykonano zmiany", fakty: [["Serwer", server]],
    coSieStanie: [on ? "Reguły z edytora przestaną być oceniane; stałe zabezpieczenia działają dalej." : "Reguły z edytora znów będą oceniane."],
    ryzyko: { poziom: "srednie", powod: "Wyłącznik zmienia działanie wszystkich reguł na tym serwerze." }, cofniecie: "Tak: ten sam przycisk zmienia stan z powrotem.", ostrzezenia: [],
    poSukcesie: regulyOdswiezPoZmianie,
    nastepne: () => regulyPozostaleSerwery(raport).map((s) => ({ tekst: (on ? "Wyłącz reguły na " : "Wznów reguły na ") + s, opis: "Pokazuje okno potwierdzenia dla serwera " + s + ".", dziala: () => otworzOknoAkcji(regulyKontekstWylacznika(raport, s, on)) })),
  };
}

function regulyKontekstWznowienia(server, rule) {
  return {
    serwer: server, akcja: "rule-resume", cel: { regula: rule }, kicker: REGULY_NADTYTUL, tytul: "Wznowić regułę?", przycisk: "Wznów regułę", tytulSukcesu: "Reguła wznowiona", tytulBledu: "Nie wykonano zmiany",
    fakty: [["Serwer", server], ["Reguła", rule]], coSieStanie: ["Reguła wyłączona samoczynnie po błędach znów będzie oceniana, od następnego zdarzenia."],
    ryzyko: { poziom: "niskie", powod: "Wznowienie usuwa tylko znacznik samoczynnego wyłączenia." }, cofniecie: "Reguła wyłączy się sama, gdy błędy się powtórzą.", ostrzezenia: [], poSukcesie: regulyOdswiezPoZmianie,
  };
}

/* ---------- Próby ---------- */
function regulyRegulaProby() {
  return stanRegul.wybrana && !stanRegul.zmienione ? { rule_id: stanRegul.wybrana } : { rule: regulyOczysc(stanRegul.regula) };
}

async function regulyUruchomProbe() {
  const p = stanRegul.proba;
  const r = stanRegul.regula;
  const zdarzenie = { hook_event_name: r.event, agent: p.agent };
  if (p.narzedzie) zdarzenie.tool_name = p.narzedzie;
  if (p.tekst) {
    if (r.event === "UserPromptSubmit") zdarzenie.prompt = p.tekst;
    else if (/^(Write|Edit|MultiEdit|NotebookEdit)$/.test(p.narzedzie)) zdarzenie.tool_input = { file_path: p.tekst };
    else zdarzenie.tool_input = { command: p.tekst };
  }
  if (p.konto) zdarzenie.account = p.konto;
  if (p.miejsce) zdarzenie.place = p.miejsce;
  Object.assign(p, { trwa: true, blad: null, wynik: null });
  odswiezWidok();
  const odp = await regulyProbaZdarzenia({ ...regulyRegulaProby(), event: zdarzenie });
  Object.assign(p, { trwa: false, wynik: odp.ok ? odp.dane : null, blad: odp.ok ? null : odp });
  odswiezWidok();
}

async function regulyUruchomProbe24h() {
  const p = stanRegul.proba24;
  Object.assign(p, { trwa: true, blad: null, wynik: null });
  odswiezWidok();
  const start = await regulyStartProby24h(regulyRegulaProby());
  if (!start.ok) { Object.assign(p, { trwa: false, blad: start }); odswiezWidok(); return; }
  for (let i = 0; i < REGULY_PROBY_ODPYTYWANIA; i += 1) {
    await new Promise((resolve) => setTimeout(resolve, REGULY_ODPYTYWANIE_MS));
    const odp = await regulyOdczytajProbe24h(start.dane.id);
    if (!odp.ok) { Object.assign(p, { trwa: false, blad: odp }); odswiezWidok(); return; }
    if (odp.dane.done) { Object.assign(p, { trwa: false, wynik: odp.dane }); odswiezWidok(); return; }
  }
  Object.assign(p, { trwa: false, blad: { blad: "Próba na zapisach rozmów nie skończyła się w limicie czasu." } });
  odswiezWidok();
}

function regulyBlokProby() {
  const p = stanRegul.proba;
  const w = p.wynik;
  const pole = (etykieta, id, klucz, dodatki) => regulyPoleTekstu(etykieta, id, p[klucz], (v) => { p[klucz] = v; }, { ...dodatki, cicho: true });
  const zakladkaZdarzenia = [
    h("div", { klasa: "config-hooks-siatka", klucz: regulyKlucz("proba|pola") },
      pole("Narzędzie", "config-hooks-proba-narzedzie", "narzedzie", { mono: true }), pole("Polecenie, ścieżka albo polecenie dla modelu", "config-hooks-proba-tekst", "tekst", { mono: true }),
      pole("Konto", "config-hooks-proba-konto", "konto", { mono: true }), pole("Miejsce", "config-hooks-proba-miejsce", "miejsce", { mono: true }),
      h("div", { klasa: "pole", klucz: regulyKlucz("pole|config-hooks-proba-agent") }, h("label", { for: "config-hooks-proba-agent" }, "Agent"),
        h("select", { id: "config-hooks-proba-agent", klucz: regulyKlucz("sel|config-hooks-proba-agent"), onchange: (e) => { p.agent = e.target.value; } },
          [["main", "Główny"], ["subagent", "Podagent"]].map(([v, tekst]) => h("option", { value: v, selected: v === p.agent ? true : null, klucz: regulyKlucz("opt|proba-agent|" + v) }, tekst))))),
    h("div", { klasa: "config-hooks-rzad", klucz: regulyKlucz("proba|sprawdz") },
      h("button", { type: "button", klasa: "przycisk przycisk-maly", disabled: p.trwa ? true : null, onclick: regulyUruchomProbe }, p.trwa ? "Sprawdzam…" : "Sprawdź")),
    p.blad ? komunikat("krytyczne", p.blad.blad, null) : null,
    w ? h("div", { klasa: "config-hooks-wynik", klucz: regulyKlucz("proba|wynik") },
      plakietka(w.matches ? (REGULY_WYNIKI_PROBY[w.decision] || REGULY_WYNIKI_PROBY.none)[0] : "neutralna", w.matches ? (REGULY_WYNIKI_PROBY[w.decision] || REGULY_WYNIKI_PROBY.none)[1] : "Nie dopasuje", null),
      w.label ? h("pre", { klasa: "config-hooks-kod" }, w.label) : null,
      w.context ? h("pre", { klasa: "config-hooks-kod" }, w.context) : null,
      h("ul", { klasa: "config-hooks-powody" }, tablica(w.reasons).map((r, i) => h("li", { klucz: "powod|" + i }, (r.matched ? "Pasuje: " : "Nie pasuje: ") + r.condition + (r.detail ? " (" + r.detail + ")" : "")))),
      tablica(w.uncertain).length ? komunikat("uwaga", "Niepewne w tej próbie: " + w.uncertain.join(", ") + ".", null) : null) : null,
  ];
  return [h("div", { klasa: "config-hooks-zakladki", rola: "tablist", klucz: "reguly|proba|zakladki" },
    [["zdarzenie", "Zdarzenie"], ["zapisy", "Zapisy rozmów z 24 h"]].map(([k, tekst]) => h("button", { type: "button", rola: "tab", "aria-selected": stanRegul.zakladkaProby === k ? "true" : "false", klucz: "reguly|proba|zakladka|" + k,
      onclick: () => { stanRegul.zakladkaProby = k; odswiezWidok(); } }, tekst))),
  stanRegul.zakladkaProby === "zdarzenie" ? zakladkaZdarzenia : regulyBlokProby24h()];
}

function regulyBlokProby24h() {
  const p = stanRegul.proba24;
  const w = p.wynik;
  return [
    h("div", { klasa: "config-hooks-rzad", klucz: regulyKlucz("proba24|start") },
      h("button", { type: "button", klasa: "przycisk przycisk-maly", disabled: p.trwa ? true : null, onclick: regulyUruchomProbe24h }, p.trwa ? "Przeglądam zapisy rozmów…" : "Przejrzyj 24 h"),
      w ? [plakietka("neutralna", w.files + " plików · " + w.calls + " wywołań", null), plakietka(w.hits ? "krytyczne" : "ok", w.hits + " trafień", null),
        w.uncertain ? plakietka("uwaga", w.uncertain + " niepewnych", null) : null, w.truncated ? plakietka("uwaga", "Przerwano na limicie", null) : null] : null),
    p.blad ? komunikat("krytyczne", p.blad.blad, null) : null,
    w && tablica(w.items).length ? h("table", { klasa: "config-hooks-tabela", klucz: regulyKlucz("proba24|tabela") }, h("thead", null, h("tr", null, h("th", { scope: "col" }, "Czas"), h("th", { scope: "col" }, "Sesja"), h("th", { scope: "col" }, "Wywołanie"))),
      h("tbody", null, w.items.map((x, i) => h("tr", { klucz: "reguly|proba24|" + i }, h("td", null, x.time || ""), h("td", { klasa: "config-hooks-mono" }, x.session || ""), h("td", { klasa: "config-hooks-mono" }, x.fragment || ""))))) : null,
  ];
}

/* ---------- Podgląd: zapis reguły i różnice ---------- */
function regulyBlokPodgladu() {
  const v = stanRegul.sprawdzenie;
  const zakladka = stanRegul.zakladkaPodgladu;
  const roznice = v ? (rozbierzRozniceZunifikowane("diff --git a/hook-rules.json b/hook-rules.json\n" + ((v.diff || {})["hook-rules.json"] || ""))[0] || { wiersze: [] }).wiersze : [];
  return [
    h("div", { klasa: "config-hooks-zakladki", rola: "tablist", klucz: "reguly|podglad|zakladki" },
      [["zapis", "Zapis reguły"], ["roznice", "Różnice"]].map(([k, tekst]) => h("button", { type: "button", rola: "tab", "aria-selected": zakladka === k ? "true" : "false", klucz: "reguly|podglad|zakladka|" + k,
        onclick: () => { stanRegul.zakladkaPodgladu = k; odswiezWidok(); } }, tekst))),
    zakladka === "zapis" ? h("pre", { klasa: "config-hooks-kod", id: "config-hooks-zapis", tabindex: "0", klucz: "reguly|zapis" }, JSON.stringify(regulyOczysc(stanRegul.regula), null, 2))
      : (v ? widokRoznic({ klucz: "reguly-roznice", etykieta: "Różnice w pliku reguł (hook-rules.json)", wiersze: roznice, pusty: "Plik reguł się nie zmieni." })
        : h("p", { klasa: "przyciszone", klucz: "reguly|brak-roznic" }, "Różnice pojawią się po kliknięciu „Podgląd”.")),
    h("div", { id: "config-hooks-wyniki-sprawdzenia", klucz: "reguly|sprawdzenie", hidden: v ? null : true }, v ? [
      h("div", { klasa: "config-hooks-rzad" }, plakietka(v.ok ? "ok" : "krytyczne", v.ok ? "Sprawdzenie poprawne" : "Błędy sprawdzenia: " + tablica(v.bledy).length, null),
        plakietka(OCENY_RYZYKA_REGUL[v.ryzyko.poziom] || "uwaga", "Ryzyko: " + (ETYKIETY_RYZYKA[v.ryzyko.poziom] || "nieznane"), v.ryzyko.powod),
        v.engine && !v.engine.dostepny ? plakietka("uwaga", "Ocena reguł niedostępna", v.engine.powod) : null, v.wymaga_hasla ? plakietka("uwaga", "Wymaga hasła", "Zmiana dotyka straży krytycznej.") : null),
      tablica(v.bledy).length ? h("ul", { klasa: "config-hooks-powody" }, v.bledy.map((b, i) => h("li", { klucz: "blad|" + i }, (b.path ? b.path + ": " : "") + b.message))) : null,
      tablica(v.ostrzezenia).length ? h("ul", { klasa: "config-hooks-powody" }, v.ostrzezenia.map((b, i) => h("li", { klucz: "ostrzezenie|" + i }, b))) : null] : null),
  ];
}

/* ---------- Lista, statystyki, dziennik ---------- */
function regulyPlakietkaAkcji(rule, labels) {
  return plakietka(REGULY_POZIOMY_AKCJI[rule.action.type] || "neutralna", labels[rule.action.type] || rule.action.type, null);
}

function regulyLista(data, raport) {
  const labels = Object.fromEntries(tablica(data.akcje).map((x) => [x.id, x.etykieta]));
  const rules = tablica(data.dokument.rules);
  const auto = data.stan.auto_disabled || {};
  const counters = data.stan.counters || {};
  return blok({ klucz: "config-hooks-lista", tytul: "Własne reguły", klasaTytulu: "k-tytul-karty",
    akcja: rules.length ? h("div", { klasa: "config-hooks-rzad" }, regulyWyborSzablonu("lista"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-maly", onclick: () => regulyWybierz(null), opis: "Otwiera pusty formularz nowej reguły." }, "Nowa reguła")) : null },
  rules.length ? h("table", { klasa: "config-hooks-tabela", klucz: "reguly|tabela" },
    h("thead", null, h("tr", null, ["Stan", "Nazwa", "Zdarzenie", "Akcja", "24 h"].map((t, i) => h("th", { scope: "col", klasa: i === 4 ? "config-hooks-liczba" : null }, t)))),
    h("tbody", null, rules.map((r) => {
      const logOnly = r.state === "log_only";
      return h("tr", { klasa: "config-hooks-wiersz", klucz: "reguly|wiersz|" + r.id, "aria-current": stanRegul.wybrana === r.id ? "true" : null, tabindex: "0", onclick: () => regulyWybierz(r),
        onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); regulyWybierz(r); } } },
      h("td", null, h("button", { type: "button", klasa: "config-hooks-przelacznik", rola: "switch", "aria-checked": r.state === "enabled" ? "true" : "false", "data-tryb": logOnly ? "dziennik" : null,
        etykieta: (logOnly ? "Tryb dziennika: " : (r.state === "enabled" ? "Wyłącz regułę " : "Włącz regułę ")) + r.name, disabled: stanRegul.trwa ? true : null, klucz: "reguly|przelacznik|" + r.id,
        onclick: (e) => { e.stopPropagation(); regulyPrzelacz(data, raport, r); } })),
      h("td", { klasa: "config-hooks-nazwa" }, r.name, " ", auto[r.id] ? plakietka("uwaga", "auto", "Wyłączona samoczynnie po błędach albo przekroczeniach czasu.") : null,
        auto[r.id] ? h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", onclick: (e) => { e.stopPropagation(); otworzOknoAkcji(regulyKontekstWznowienia(raport.serwer_zapisu, r.id)); } }, "Wznów") : null),
      h("td", null, r.event), h("td", null, regulyPlakietkaAkcji(r, labels)), h("td", { klasa: "config-hooks-liczba" }, String((counters[r.id] || {}).hits_24h || 0)));
    }))) : regulyStanPusty(),
  h("h3", { klasa: "k-etykieta", klucz: "reguly|stale-tytul" }, "Stałe"),
  h("ul", { klasa: "config-hooks-stale", klucz: "reguly|stale" }, tablica(data.stale).map((s) => h("li", { klucz: "reguly|stala|" + s.id }, plakietka("neutralna", "Kod", "Zabezpieczenie w kodzie hooków; poza edytorem."), s.nazwa))));
}

function regulyStatystyki(data) {
  const rules = tablica(data.dokument.rules);
  const count = (s) => rules.filter((r) => r.state === s).length;
  const hits = rules.reduce((sum, r) => sum + Number(((data.stan.counters || {})[r.id] || {}).hits_24h || 0), 0);
  const scope = regulyWpisZasiegu().dane;
  const items = [["Reguły", rules.length], ["Włączone", count("enabled")], ["Tylko dziennik", count("log_only")], ["Wyłączone", count("disabled")], ["Trafienia 24 h", hits]]
    .concat(scope ? Object.entries(scope.serwery || {}).map(([s, n]) => ["Miejsca " + s.replace("danaco-", ""), n]) : []);
  return h("dl", { klasa: "config-hooks-statystyki", klucz: "reguly|statystyki" }, items.map(([l, v]) => h("div", { klasa: "config-hooks-stat", klucz: "reguly|stat|" + l }, h("dt", null, l), h("dd", null, String(v)))));
}

function regulyDziennik() {
  if (!stanRegul.wybrana) return null;
  regulyPobierzDziennik(stanRegul.wybrana, false);
  const entry = regulyWpisDziennika(stanRegul.wybrana);
  const items = entry.dane ? tablica(entry.dane.wpisy) : [];
  return blok({ klucz: "config-hooks-dziennik", tytul: "Dziennik prób", klasaTytulu: "k-tytul-karty", podtytul: "Ostatnie trafienia reguły zapisane przez program reguł (w trybie „Tylko dziennik” jako „zablokowałaby”)." },
    entry.blad ? komunikat("uwaga", entry.blad, null) : (items.length ? h("table", { klasa: "config-hooks-tabela", klucz: "reguly|dziennik" },
      h("thead", null, h("tr", null, ["Czas", "Konto", "Wynik", "Szczegóły"].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", null, items.slice(0, 50).map((x, i) => h("tr", { klucz: "reguly|dziennik|" + i }, h("td", null, x.time || ""), h("td", null, x.account || ""), h("td", null, x.result || x.decision || ""),
        h("td", { klasa: "config-hooks-mono" }, String(x.command || x.fragment || x.text || "").slice(0, 160)))))) : h("p", { klasa: "przyciszone", klucz: "reguly|dziennik-pusty" }, "Brak wpisów dla tej reguły.")));
}

function regulyPasekWylacznika(data, raport) {
  const ks = data.stan.kill_switch || {};
  return ks.active ? komunikat("krytyczne", "Wyłącznik awaryjny jest aktywny od " + (ks.since || "?") + ": reguły z edytora nie działają na serwerze " + data.serwer + ". Stałe zabezpieczenia działają.",
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-maly", onclick: () => otworzOknoAkcji(regulyKontekstWylacznika(raport, raport.serwer_zapisu || data.serwer, false)) }, "Wznów reguły")) : null;
}

function regulyFormularz(data, raport) {
  const rule = stanRegul.regula;
  const disabled = stanRegul.trwa ? true : null;
  const operations = () => [{ op: "upsert", rule: regulyOczysc(rule) }];
  const expired = stanRegul.podglad && Date.now() > stanRegul.podgladWygasaO;
  return [
    h("div", { klasa: "config-hooks-uklad", klucz: "reguly|uklad" },
      regulyLista(data, raport),
      blok({ klucz: "config-hooks-formularz", tytul: stanRegul.wybrana ? "Reguła · " + (rule ? rule.name : "") : "Nowa reguła", klasaTytulu: "k-tytul-karty",
        akcja: rule ? plakietka(REGULY_POZIOMY_STANU[rule.state] || "neutralna", REGULY_ETYKIETY_STANU[rule.state] || rule.state, null) : null },
      rule ? h("form", { klasa: "config-hooks-formularz", novalidate: "", autocomplete: "off", onsubmit: (e) => e.preventDefault(), klucz: regulyKlucz("formularz") },
        regulyTozsamosc(data), regulyWarunek(data), regulyZwolnienie(), regulyWarunkiDodatkowe(), regulyZasieg(), regulyAkcja(data), regulyZabezpieczenia())
        : h("p", { klasa: "przyciszone", klucz: "reguly|wybierz" }, "Wybierz regułę z listy, dodaj nową albo zacznij od szablonu."))),
    rule ? h("div", { klasa: "config-hooks-dwa", klucz: "reguly|dwa" },
      blok({ klucz: "config-hooks-podglad", tytul: "Podgląd", klasaTytulu: "k-tytul-karty" }, regulyBlokPodgladu()),
      blok({ klucz: "config-hooks-proba", tytul: "Próba", klasaTytulu: "k-tytul-karty" }, regulyBlokProby())) : null,
    rule ? regulyDziennik() : null,
    stanRegul.blad ? komunikat("krytyczne", stanRegul.blad.blad, null) : null,
    expired ? komunikat("uwaga", "Podgląd wygasł po 30 minutach. Przygotuj go jeszcze raz.", null) : null,
    rule ? h("div", { klasa: "config-hooks-pasek", rola: "region", "aria-label": "Zapis reguły", klucz: "reguly|pasek" },
      h("span", { klasa: "config-hooks-niezapisane", id: "config-hooks-niezapisane", hidden: stanRegul.zmienione ? null : true }, "Niezapisane zmiany"),
      h("div", { klasa: "config-hooks-rzad config-hooks-do-prawej" },
        stanRegul.wybrana ? h("button", { type: "button", klasa: "przycisk przycisk-obrys", disabled, onclick: () => regulySzybkaZmiana(data, raport, [{ op: "delete", id: stanRegul.wybrana }]) }, "Usuń…") : null,
        h("button", { type: "button", klasa: "przycisk przycisk-obrys", disabled, onclick: () => regulyPodglad(data, raport, false, operations()) }, stanRegul.trwa ? "Sprawdzam…" : "Podgląd"),
        h("button", { type: "button", klasa: "przycisk", disabled,
          onclick: () => (stanRegul.podglad && !expired ? regulyOtworzZapis(raport, stanRegul.podglad) : regulyPodglad(data, raport, true, operations())) }, "Zapisz…"))) : null,
  ];
}

export function trescRegul(raport) {
  const entry = regulyWpis();
  regulyPobierz(false);
  regulyPobierzZasieg(false);
  if (!entry.dane) return [regulyZainstalowane(), entry.blad ? bladPobierania(entry.blad, () => regulyPobierz(true), "reguly|blad") : ladowanie("Wczytuję reguły hooków…", "reguly|ladowanie")];
  const data = entry.dane;
  regulySynchronizuj(data);
  return [h("div", { klasa: "config-hooks", klucz: "reguly|korzen" },
    regulyZainstalowane(),
    komunikat("info", "Własne reguły to dane w pliku hook-rules.json: program reguł czyta je przy każdym zdarzeniu, więc zapisana zmiana działa od następnego zdarzenia bez ponownego uruchamiania sesji. Stałe zabezpieczenia w kodzie hooków zostają poza edytorem.", null),
    regulyPasekWylacznika(data, raport),
    regulyStatystyki(data),
    h("div", { klasa: "config-hooks-rzad", klucz: "reguly|narzedzia" },
      !data.engine.dostepny ? plakietka("uwaga", "Ocena reguł niedostępna", data.engine.powod) : null,
      tablica(data.potrzeby && Object.keys(data.potrzeby.events || {})).length ? plakietka("uwaga", "Brakuje rejestracji hooka dla: " + Object.keys(data.potrzeby.events).join(", "), "Plik potrzeb prosi o rejestrację zdarzeń, których nie obsługuje zarejestrowany hook.") : null,
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly config-hooks-do-prawej", onclick: () => otworzOknoAkcji(regulyKontekstWylacznika(raport, raport.serwer_zapisu || data.serwer, true)),
        opis: "Wyłącza wszystkie reguły z edytora na wskazanym serwerze; stałe zabezpieczenia działają dalej." }, "Wyłącz wszystkie")),
    regulyFormularz(data, raport))];
}
