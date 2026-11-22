// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { dataGodzina, tablica, tekstLub, wiek } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresObszaru, sciezkaPoprawna } from "../../common/routes.js";
import { elementSciezki } from "../path-element/path-element.js";
import { plakietka } from "../badge/badge.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { przyciskAkcji } from "../button/button.js";
import { factList } from "../fact-list/fact-list.js";
import { formularzZarzadzania, poleWyboru } from "../../common/management.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { section } from "../section/section.js";
import { queryTabs } from "../page-tabs/page-tabs.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { kontekstDostepu, pobierzDostepGdyPotrzebny, wpisDostepu } from "./access.js";
import { areaBulkConfirm, areaEntryView, areaGuard, areaRunAction, areaSafeId } from "../alerts/area-kit.js";

/* ---------- Dostęp (pakiet „obszary”): klucze SSH, ustawienia SSH i tunel; konteksty okien, odczyt i ocena kafla w `access.js` ----------
   Karty w `?karta=`: Stan (fakty i działania na całym dostępie), Klucze (tabela z filtrami, panelem `?panel=` i usuwaniem obcych kluczy w jednym oknie), SSH, Tunel, Nowy klucz. */
const ACCESS_LEVELS = { ok: "W porządku", uwaga: "Uwaga", krytyczne: "Do naprawy", info: "Informacja" };
const ACCESS_KEY_STATES = { ok: ["ok", "W porządku"], brakuje: ["krytyczne", "Brakuje"], obcy: ["uwaga", "Obcy"], zmienione: ["krytyczne", "Zmienione opcje"], "bez-wzorca": ["neutralna", "Bez wzorca"] };
const ACCESS_FILE_STATES = { ok: ["ok", "Zgodny"], brakuje: ["krytyczne", "Brakuje"], zmieniony: ["uwaga", "Zmieniony"], "spoza-wzorca": ["info", "Spoza wzorca"], "bez-wzorca": ["neutralna", "Bez wzorca"] };
const ACCESS_TUNNEL_STATES = { ok: ["ok", "Działa"], stare: ["uwaga", "Stare"], brak: ["krytyczne", "Brak"] };
const ACCESS_PARTS = { klucze: "klucze logowania", sshd: "ustawienia SSH", tunel: "tunel" };
const ACCESS_TABS = [{ id: "stan", label: "Stan" }, { id: "klucze", label: "Klucze" }, { id: "ssh", label: "SSH" }, { id: "tunel", label: "Tunel" }, { id: "nowy", label: "Nowy klucz" }];
const ACCESS_NEW_KEY_FORM = { konto: "", klucz: "" };
const ACCESS_PUBLIC_KEY = /(?:^|\s)(?:ssh-|ecdsa-|sk-)[a-z0-9@.-]+\s+[A-Za-z0-9+/]{20,}={0,3}(?:\s|$)/;

function accessShort(fingerprint) {
  const t = String(fingerprint || "");
  return t.length > 24 ? t.slice(0, 14) + "…" + t.slice(-6) : t;
}

/* ---------- Karta „Stan” ---------- */
function accessStateCard(ctx, w, d) {
  const wzorzec = !!(d.wzorzec && d.wzorzec.jest);
  const doNaprawy = tablica(d.do_naprawy);
  const wiersze = tablica(d.wiersze);
  let powodPrzywracania = ctx.blokada;
  if (!powodPrzywracania && !wzorzec) powodPrzywracania = "Najpierw zapamiętaj obecny dostęp jako wzorzec.";
  if (!powodPrzywracania && !doNaprawy.length) powodPrzywracania = "Dostęp zgadza się ze wzorcem — nie ma czego przywracać.";
  return [
    w.blad ? komunikat("uwaga", w.blad) : null,
    factList({ key: "dostep-stan", label: "Stan dostępu serwera " + ctx.nazwa, items: wiersze.map((x) => ({ id: x.id, label: x.nazwa, value: x.tekst, state: { level: x.poziom, text: ACCESS_LEVELS[x.poziom] || "Informacja" } })) }),
    doNaprawy.length ? h("p", { klasa: "area-kit-note", klucz: "dostep|do-naprawy" }, "Do przywrócenia: " + doNaprawy.map((c) => ACCESS_PARTS[c] || c).join(", ") + ".") : null,
    d.sprawdzono ? h("p", { klasa: "area-kit-note", klucz: "dostep|sprawdzono" }, "Sprawdzono " + dataGodzina(d.sprawdzono)) : null,
    h("div", { klasa: "dostep-przyciski", klucz: "dostep|przyciski" },
      przyciskAkcji({
        klucz: "dostep|przywroc", tekst: "Przywróć dostęp", maly: false, wariant: "przycisk-duzy", dostepna: !powodPrzywracania, powodBlokady: powodPrzywracania,
        opis: powodPrzywracania ? "Niedostępne: " + powodPrzywracania : OPISY.przyciski.dostepPrzywroc, etykietaDostepna: "Przywróć dostęp na serwerze " + ctx.nazwa,
        dziala: () => otworzOknoAkcji(kontekstDostepu("przywroc-dostep", ctx.nazwa)),
      }),
      przyciskAkcji({
        klucz: "dostep|sprawdz", tekst: w.trwa ? "Sprawdzam…" : "Sprawdź dostęp", maly: false, wariant: "przycisk-obrys", dostepna: !w.trwa && !ctx.niedostepny,
        powodBlokady: w.trwa ? "Sprawdzanie już trwa." : ctx.blokada, opis: OPISY.przyciski.dostepSprawdz, etykietaDostepna: "Sprawdź dostęp serwera " + ctx.nazwa,
        dziala: () => { pobierzDostepGdyPotrzebny(app.trasa, true); odswiezWidok(); },
      }),
      przyciskAkcji({
        klucz: "dostep|zapamietaj", tekst: "Zapamiętaj wzorzec", maly: false, wariant: "przycisk-obrys", dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
        opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.przyciski.dostepZapamietaj, etykietaDostepna: "Zapamiętaj obecny dostęp serwera " + ctx.nazwa + " jako wzorzec",
        dziala: () => otworzOknoAkcji(kontekstDostepu("zapamietaj-wzorzec-dostepu", ctx.nazwa)),
      })),
  ];
}

/* ---------- Karta „Klucze” ---------- */
function accessKeyRows(konta) {
  const used = new Set();
  return konta.flatMap((konto) => tablica(konto.klucze).map((k) => ({
    id: areaSafeId(konto.konto + ":" + k.odcisk, used), account: konto.konto, accountData: konto, k, state: ACCESS_KEY_STATES[k.stan] ? k.stan : "bez-wzorca",
    label: tekstLub(k.etykieta, "klucz bez etykiety"),
  })));
}

function accessRemoveContext(ctx, row) {
  return kontekstDostepu("usun-obcy-klucz", ctx.nazwa, { konto: row.account, odcisk: row.k.odcisk });
}

function accessKeysBulk(ctx, chosen) {
  const remove = () => areaBulkConfirm({
    verb: "Usuń", title: "Usunąć zaznaczone obce klucze?", noun: "kluczy", concurrency: 1, danger: true,
    items: chosen.map((row) => ({ id: row.id, label: row.label + " · " + row.account, skip: ctx.blokada || (row.state === "obcy" ? null : "to nie jest obcy klucz"), change: { before: "w pliku logowania", after: "usunięty" }, run: () => areaRunAction(ctx.nazwa, "usun-obcy-klucz", { konto: row.account, odcisk: row.k.odcisk }) })),
    effects: ["Klucze znikną z plików logowania kont.", "Kto loguje się tymi kluczami, straci dostęp."],
    risk: { level: "wysokie", reason: "Odcina każdego, kto loguje się usuniętymi kluczami." }, reversible: { value: "no", note: "Klucza nie da się odzyskać z tej strony." },
  });
  return h("button", { type: "button", klasa: "button button-maly button-niebezpieczny", klucz: "bulk|usun-klucze", "data-akcja": "access-bulk-remove", onclick: remove }, "Usuń obce klucze");
}

function accessKeysPanel(ctx, rows) {
  return detailPanel({
    key: "dostep-klucze", items: rows, getId: (row) => row.id,
    render: (row) => {
      const [level, text] = ACCESS_KEY_STATES[row.state];
      const k = row.k;
      return {
        title: row.label, kicker: "Klucz konta " + row.account,
        actions: row.state === "obcy" ? [{ id: "panel-remove", label: "Usuń obcy klucz", danger: true, onclick: areaGuard(ctx, () => otworzOknoAkcji(accessRemoveContext(ctx, row))) }] : [],
        facts: [
          { id: "stan", label: "Stan", value: null, state: { level, text } },
          { id: "konto", label: "Konto", value: row.account },
          { id: "odcisk", label: "Odcisk", value: k.odcisk, mono: true, copy: true },
          { id: "adres", label: "Ograniczenie adresu", value: k.ogranicza_adres ? "Tylko z wybranych adresów" : "Z każdego adresu" },
          { id: "plik", label: "Plik kluczy", value: sciezkaPoprawna(row.accountData.plik) ? elementSciezki(ctx.nazwa, row.accountData.plik, { rodzaj: "plik", zwarty: true, etykieta: "plik kluczy konta " + row.account, klucz: "dostep-klucze-panel" }) : null },
        ],
      };
    },
  });
}

function accessKeysCard(ctx, d) {
  const konta = tablica(d.klucze && d.klucze.konta);
  const rows = accessKeyRows(konta);
  const notes = konta.flatMap((konto) => tablica(konto.prawa).map((p) => komunikat("krytyczne", "Konto " + konto.konto + ": " + p, null)));
  const empty = konta.length ? "Konta nie mają kluczy w plikach logowania." : "Na tym serwerze nie ma kont root ani danaco-official.";
  const table = (visible) => dataTable({
    key: "dostep-klucze", label: "Klucze logowania serwera " + ctx.nazwa, rows: visible, select: true, rowLabel: (row) => "klucz " + row.label + " konta " + row.account, emptyText: empty,
    columns: [
      { id: "klucz", label: "Klucz", priority: 1, main: true, sortable: true, value: (row) => row.label, render: (row) => [row.label, h("span", { klasa: "area-kit-note", opis: String(row.k.odcisk || "") }, " " + (row.k.ogranicza_adres ? "tylko z wybranych adresów" : "z każdego adresu") + " · " + accessShort(row.k.odcisk))] },
      { id: "konto", label: "Konto", priority: 1, sortable: true, value: (row) => row.account },
      { id: "stan", label: "Stan", priority: 1, sortable: true, value: (row) => row.state, render: (row) => plakietka(ACCESS_KEY_STATES[row.state][0], ACCESS_KEY_STATES[row.state][1]) },
    ],
    actions: (row) => ({
      main: { label: "Szczegóły", rowClick: true, icon: "szewron", attrs: { "data-panel-opener": row.id }, onclick: () => openDetailPanel(row.id) },
      more: row.state === "obcy" ? [{ id: "remove", label: "Usuń obcy klucz", danger: true, onclick: areaGuard(ctx, () => otworzOknoAkcji(accessRemoveContext(ctx, row))) }] : [],
    }),
    bulk: (chosen) => accessKeysBulk(ctx, chosen),
  });
  const list = filterList({
    key: "dostep-klucze", items: rows, step: 25, label: "Filtry kluczy", text: (row) => row.label + " " + row.account + " " + tekstLub(row.k.odcisk, ""), emptyText: empty,
    dimensions: [
      { id: "konto", label: "Konto", value: (row) => row.account, options: konta.map((konto) => ({ value: konto.konto, label: konto.konto })) },
      { id: "stan", label: "Stan", value: (row) => row.state, options: Object.keys(ACCESS_KEY_STATES).filter((s) => rows.some((row) => row.state === s)).map((s) => ({ value: s, label: ACCESS_KEY_STATES[s][1] })) },
    ],
    render: table,
  });
  const files = konta.filter((konto) => sciezkaPoprawna(konto.plik)).map((konto) => h("div", { klasa: "management-form-sciezka-pliku", klucz: "dostep|sciezki|" + konto.konto },
    h("span", { klasa: "k-maly management-form-k-maly" }, "Plik kluczy konta " + konto.konto + ":"),
    elementSciezki(ctx.nazwa, konto.plik, { rodzaj: "plik", zwarty: true, etykieta: "plik kluczy konta " + konto.konto, klucz: "dostep-klucze-" + konto.konto })));
  return section({ key: "dostep-klucze", title: "Kto może się zalogować", subtitle: "Klucze z plików authorized_keys kont root i danaco-official, porównane ze wzorcem. Obce klucze usuniesz zbiorczo w jednym oknie." },
    notes, files, detailLayout(list, accessKeysPanel(ctx, rows)));
}

/* ---------- Karty „SSH” i „Tunel” (tylko odczyt, tunel ma jedno działanie) ---------- */
function accessSshCard(ctx, d) {
  const sshd = d.sshd || {};
  const katalog = sciezkaPoprawna(sshd.katalog) ? sshd.katalog : null;
  const used = new Set();
  const rows = tablica(sshd.pliki).map((p) => ({ id: areaSafeId(p.nazwa, used), p, state: ACCESS_FILE_STATES[p.stan] ? p.stan : "bez-wzorca" }));
  const table = (visible) => dataTable({
    key: "dostep-ssh", label: "Pliki ustawień SSH", rows: visible, rowLabel: (row) => "plik " + row.p.nazwa, emptyText: "Nie ma plików ustawień SSH zarządzanych przez Danaco.",
    columns: [
      { id: "plik", label: "Plik ustawień", priority: 1, main: true, sortable: true, value: (row) => row.p.nazwa, render: (row) => h("span", { klasa: "mono" }, row.p.nazwa) },
      { id: "stan", label: "Stan", priority: 1, sortable: true, value: (row) => row.state, render: (row) => plakietka(ACCESS_FILE_STATES[row.state][0], ACCESS_FILE_STATES[row.state][1]) },
    ],
    actions: (row) => ({ main: { label: "Szczegóły", rowClick: true, icon: "szewron", attrs: { "data-panel-opener": row.id }, onclick: () => openDetailPanel(row.id) } }),
  });
  const panel = detailPanel({
    key: "dostep-ssh", items: rows, getId: (row) => row.id,
    render: (row) => {
      const sciezka = katalog ? katalog + "/" + row.p.nazwa : null;
      const [level, text] = ACCESS_FILE_STATES[row.state];
      return {
        title: row.p.nazwa, kicker: "Plik ustawień SSH",
        facts: [
          { id: "stan", label: "Stan", value: null, state: { level, text } },
          { id: "plik", label: "Plik", value: sciezka && row.p.stan !== "brakuje" ? elementSciezki(ctx.nazwa, sciezka, { rodzaj: "plik", zwarty: true, etykieta: "plik ustawień SSH " + row.p.nazwa, klucz: "dostep-sshd-panel" }) : sciezka, mono: !!sciezka },
        ],
      };
    },
  });
  const list = filterList({
    key: "dostep-ssh", items: rows, step: 25, label: "Filtry plików SSH", text: (row) => row.p.nazwa, emptyText: "Nie ma plików ustawień SSH zarządzanych przez Danaco.",
    dimensions: [{ id: "stan", label: "Stan", value: (row) => row.state, options: Object.keys(ACCESS_FILE_STATES).filter((s) => rows.some((row) => row.state === s)).map((s) => ({ value: s, label: ACCESS_FILE_STATES[s][1] })) }],
    render: table,
  });
  return section({ key: "dostep-sshd", title: "Ustawienia SSH", subtitle: "Pliki ustawień usługi SSH zarządzane przez Danaco, porównane ze wzorcem." },
    katalog ? h("div", { klasa: "management-form-sciezka-pliku", klucz: "dostep|katalog-sshd" },
      h("span", { klasa: "k-maly management-form-k-maly" }, "Katalog ustawień:"), elementSciezki(ctx.nazwa, katalog, { zwarty: true, etykieta: "katalog ustawień SSH", klucz: "dostep-sshd" })) : null,
    sshd.skladnia_ok === false ? komunikat("krytyczne", "Ustawienia SSH mają błąd składni: " + tekstLub(sshd.blad_skladni, "sshd -t zgłosił błąd") + ".") : null,
    sshd.nasluchuje === false ? komunikat("krytyczne", "Usługa SSH nie odpowiada na porcie 22.") : null,
    rows.length ? detailLayout(list, panel) : pustyKomunikat("Nie ma plików ustawień SSH zarządzanych przez Danaco.", "info"));
}

function accessTunnelCard(ctx, d) {
  const t = d.tunel || {};
  const used = new Set();
  const rows = tablica(t.peery).map((p, i) => ({ id: areaSafeId((p.nazwa || p.adres || "wezel") + "_" + i, used), p, state: ACCESS_TUNNEL_STATES[p.stan] ? p.stan : "brak" }));
  const level = (row) => (row.p.nazwa === "komputer" && ACCESS_TUNNEL_STATES[row.state][0] !== "ok" ? "info" : ACCESS_TUNNEL_STATES[row.state][0]);
  const table = (visible) => dataTable({
    key: "dostep-tunel", label: "Połączenia tunelu " + tekstLub(t.interfejs, "danaco-vrack"), rows: visible, rowLabel: (row) => "połączenie z " + tekstLub(row.p.nazwa, tekstLub(row.p.adres, "nieznanym węzłem")), emptyText: "Tunel nie ma połączeń.",
    columns: [
      { id: "wezel", label: "Połączenie z", priority: 1, main: true, sortable: true, value: (row) => tekstLub(row.p.nazwa, tekstLub(row.p.adres, "nieznany węzeł")) },
      { id: "uzgodnienie", label: "Ostatnie uzgodnienie", priority: 2, sortable: true, numeric: true, value: (row) => (Number.isFinite(row.p.wiek_s) ? row.p.wiek_s : null), render: (row) => (Number.isFinite(row.p.wiek_s) ? wiek(row.p.wiek_s) + " temu" : "Brak") },
      { id: "stan", label: "Stan", priority: 1, sortable: true, value: (row) => row.state, render: (row) => plakietka(level(row), ACCESS_TUNNEL_STATES[row.state][1]) },
    ],
  });
  const list = filterList({
    key: "dostep-tunel", items: rows, step: 25, label: "Filtry połączeń tunelu", text: (row) => tekstLub(row.p.nazwa, "") + " " + tekstLub(row.p.adres, ""), emptyText: "Tunel nie ma połączeń.",
    dimensions: [{ id: "stan", label: "Stan", value: (row) => row.state, options: Object.keys(ACCESS_TUNNEL_STATES).filter((s) => rows.some((row) => row.state === s)).map((s) => ({ value: s, label: ACCESS_TUNNEL_STATES[s][1] })) }],
    render: table,
  });
  return section({
    key: "dostep-tunel", title: "Tunel " + tekstLub(t.interfejs, "danaco-vrack"), subtitle: "Sieć prywatna między serwerami i komputerem.",
    actions: przyciskAkcji({
      klucz: "dostep|tunel|restart", tekst: "Uruchom ponownie", maly: true, wariant: "przycisk-obrys", dostepna: !ctx.blokada && t.skonfigurowany !== false,
      powodBlokady: ctx.blokada || "Na tym serwerze nie ma tunelu prywatnego.", opis: OPISY.przyciski.dostepTunel, etykietaDostepna: "Uruchom tunel ponownie na serwerze " + ctx.nazwa,
      dziala: () => otworzOknoAkcji(kontekstDostepu("uruchom-ponownie-tunel", ctx.nazwa)),
    }),
  }, tablica(t.problemy).map((p) => komunikat("krytyczne", p, null)), rows.length ? list : pustyKomunikat("Tunel nie ma połączeń.", "info"));
}

/* ---------- Karta „Nowy klucz” ---------- */
function accessNewKeyCard(ctx, d) {
  const konta = tablica(d.klucze && d.klucze.konta).map((x) => x.konto);
  const f = formularzZarzadzania("nowy-klucz|" + ctx.nazwa, ACCESS_NEW_KEY_FORM);
  if (!konta.includes(f.konto)) f.konto = konta.length ? konta[0] : "";
  const klucz = f.klucz.trim();
  let powod = ctx.blokada;
  if (!powod && !konta.length) powod = "Na tym serwerze nie ma kont root ani danaco-official.";
  if (!powod && !klucz) powod = "Wklej wiersz klucza publicznego.";
  if (!powod && /[\r\n]/.test(klucz)) powod = "Wklej dokładnie jeden wiersz klucza publicznego.";
  if (!powod && !ACCESS_PUBLIC_KEY.test(klucz)) powod = "To nie wygląda na klucz publiczny SSH (np. ssh-ed25519 AAAA… komentarz).";
  const idPola = "zarz-klucz-ssh";
  return section({ key: "dostep-nowy-klucz", title: "Dodaj klucz SSH", subtitle: "Klucz publiczny trafia na koniec pliku authorized_keys wybranego konta. Kto ma pasujący klucz prywatny, zaloguje się na to konto bez hasła." },
    h("form", { klasa: "management-form", novalidate: true, autocomplete: "off", klucz: "dostep|formularz-klucza", onsubmit: (e) => { e.preventDefault(); } },
      poleWyboru({ klucz: "konto-klucza", etykieta: "Konto", wartosc: f.konto, opis: OPISY.zarzadzanie.pola.kontoKlucza, opcje: konta.length ? konta.map((n) => [n, n]) : [["", "brak kont"]], zmiana: (v) => { f.konto = v; odswiezWidok(); } }),
      h("div", { klasa: "management-form-pole-klucza", klucz: "dostep|pole-klucza" },
        h("label", { for: idPola }, "Klucz publiczny"),
        h("textarea", { id: idPola, klucz: "dostep|wejscie-klucza", rows: "4", spellcheck: "false", autocomplete: "off", autocapitalize: "off", wartosc: f.klucz, opis: OPISY.zarzadzanie.pola.kluczPubliczny, oninput: (e) => { f.klucz = e.target.value; odswiezWidok(); } })),
      przyciskAkcji({
        klucz: "dostep|klucz|dodaj", tekst: "Dodaj klucz", maly: false, wariant: "przycisk-obrys", dostepna: !powod, powodBlokady: powod,
        etykietaDostepna: "Dodaj klucz SSH do konta " + f.konto + " na serwerze " + ctx.nazwa, opis: powod ? "Niedostępne: " + powod : OPISY.przyciski.dostepDodajKlucz,
        dziala: () => otworzOknoAkcji(kontekstDostepu("dodaj-klucz-ssh", ctx.nazwa, { konto: f.konto, klucz }, [["Serwer", ctx.nazwa], ["Konto", f.konto]])),
      })));
}

/* ---------- Strona obszaru ---------- */
export function accessAreaContent(ctx) {
  const w = wpisDostepu(ctx.nazwa);
  const d = w.dane;
  const params = app.trasa && app.trasa.parametry ? app.trasa.parametry : {};
  const tabs = queryTabs({ base: adresObszaru(ctx.nazwa, "dostep"), tabs: ACCESS_TABS, defaultId: "stan", params: { karta: params.karta }, label: "Karty dostępu", key: "karty-dostepu" });
  const wzorzec = !!(d && d.wzorzec && d.wzorzec.jest);
  const wiersze = d ? tablica(d.wiersze) : [];
  const stat = (id, etykieta) => {
    const x = wiersze.find((r) => r.id === id) || null;
    return { etykieta, wartosc: x ? ACCESS_LEVELS[x.poziom] || "—" : "—", slowna: true };
  };
  const card = (data) => {
    if (tabs.active === "klucze") return accessKeysCard(ctx, data);
    if (tabs.active === "ssh") return accessSshCard(ctx, data);
    if (tabs.active === "tunel") return accessTunnelCard(ctx, data);
    if (tabs.active === "nowy") return accessNewKeyCard(ctx, data);
    return section({ key: "dostep-stan", title: "Dostęp serwera " + ctx.nazwa }, accessStateCard(ctx, w, data));
  };
  return {
    statystyki: d ? [stat("klucze", "Klucze logowania"), stat("sshd", "Usługa SSH"), stat("tunel", "Tunel"), { etykieta: "Wzorzec", wartosc: wzorzec ? "Zapamiętany" : "Brak", slowna: true, kontekst: wzorzec ? dataGodzina(d.wzorzec.zapisano) : null }] : [],
    tresc: [tabs.node, areaEntryView("dostep", w, { what: "stan dostępu", emptyWhat: "danych dostępu", height: 240, reload: () => { pobierzDostepGdyPotrzebny(app.trasa, true); odswiezWidok(); }, render: card })],
  };
}
