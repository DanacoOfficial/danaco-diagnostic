// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { dataGodzina, tablica, tekstLub } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresKontenera, adresObszaru } from "../../common/routes.js";
import { plakietka } from "../badge/badge.js";
import { komunikat } from "../message/message.js";
import { przyciskAkcji } from "../button/button.js";
import { notatkaNapraw } from "../../common/for-areas.js";
import { formularzZarzadzania, kontekstZarzadzania, poleTekstowe, poleWyboru } from "../../common/management.js";
import { KONTEKSTY_ZARZADZANIA } from "../../common/management-registries.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { section } from "../section/section.js";
import { queryTabs } from "../page-tabs/page-tabs.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { daneZapory } from "./firewall-loading.js";
import { areaBulkConfirm, areaEntryView, areaGuard, areaRunAction, areaSafeId } from "../alerts/area-kit.js";

/* ---------- Zapora UFW (widok w pakiecie „obszary”; odczyt i ocena kafla w `firewall-loading.js`) ----------
   Karty w `?karta=`: Reguły (tabela z filtrami, zaznaczaniem, panelem `?panel=` i usuwaniem zbiorczym w jednym oknie), Blokady (Fail2ban i blokada adresu), Docker (porty opublikowane), Nowa reguła. */
const FIREWALL_NEW_RULE_FORM = { port: "", protokol: "tcp", zrodlo: "", interfejs: "", komentarz: "" };
const FIREWALL_PORT_PATTERN = /^\d{1,5}(:\d{1,5})?$/;
const FIREWALL_SOURCE_PATTERN = /^[0-9a-fA-F:.]+(\/\d{1,3})?$/;
const FIREWALL_INTERFACE_PATTERN = /^[A-Za-z0-9_.:][A-Za-z0-9_.:-]{0,14}$/;
const FIREWALL_ACTIONS = { ALLOW: "Przepuszcza", DENY: "Blokuje", REJECT: "Odrzuca", LIMIT: "Ogranicza" };
const FIREWALL_TABS = [{ id: "reguly", label: "Reguły" }, { id: "blokady", label: "Blokady" }, { id: "docker", label: "Docker" }, { id: "nowa", label: "Nowa reguła" }];
const FIREWALL_BLOCK_FORM = { adres: "", komentarz: "" };
const FIREWALL_BLOCK_PATTERN = /^(?:\d{1,3}(?:\.\d{1,3}){3}|[0-9a-fA-F:]*:[0-9a-fA-F:.]*)(?:\/\d{1,3})?$/;
const FIREWALL_MAX_MASKS = { 4: 32, 6: 128 };
const FIREWALL_DOCKER_SCOPES = {
  swiat: ["uwaga", "Cały internet", "Port jest dostępny z internetu."],
  "siec-prywatna": ["info", "Sieć prywatna", "Port jest dostępny z sieci prywatnej serwerów."],
  adres: ["uwaga", "Jeden adres", "Port jest dostępny pod wskazanym adresem serwera."],
  lokalnie: ["ok", "Tylko ten serwer", "Port jest dostępny tylko z tego serwera."],
};
const FIREWALL_DOCKER_CUT = {
  "siec-prywatna": "Port jest odcięty od internetu regułą zapory Dockera, dostępny z sieci prywatnej.",
  lokalnie: "Port jest odcięty od internetu regułą zapory Dockera, dostępny tylko z tego serwera.",
};

Object.assign(OPISY.zarzadzanie.przyciski, {
  usunRegule: "Usuwa regułę (razem z odpowiednikiem IPv6) z zapory. Ruch dopuszczany przez nią zostanie zablokowany. Wymaga potwierdzenia.",
  dodajRegule: "Dodaje regułę przepuszczającą ruch przychodzący. Wymaga potwierdzenia.",
  zablokujAdres: "Dodaje na początku zapory regułę odrzucającą cały ruch przychodzący z podanego adresu albo sieci. Nie obejmuje portów opublikowanych przez Docker. Wymaga potwierdzenia.",
  zdejmijBlokade: "Usuwa regułę blokującą adres. Adres znów będzie mógł łączyć się z serwerem. Wymaga potwierdzenia.",
  zdejmijBlokadeFail2ban: "Zdejmuje blokadę Fail2ban z tego adresu w tym więzieniu. Wymaga potwierdzenia.",
  zablokujWZaporze: "Dodaje stałą blokadę tego adresu w zaporze UFW. Blokada adresu, z którego łączysz się teraz, albo serwerów Danaco ma w oknie ostrzeżenie o skutku. Wymaga potwierdzenia.",
});

Object.assign(OPISY.zarzadzanie.pola, {
  portReguly: "Numer portu od 1 do 65535 albo zakres w postaci 8000:8010 (zakres wymaga wskazania protokołu).",
  protokolReguly: "Protokół, którego dotyczy reguła. „Dowolny” obejmuje TCP i UDP.",
  zrodloReguly: "Adres IP albo sieć w zapisie 10.0.0.0/24, z której ruch ma być przepuszczany. Puste pole oznacza każdy adres.",
  interfejsReguly: "Nazwa interfejsu sieciowego, którego dotyczy reguła, np. eth0 albo danaco-vrack. Puste pole oznacza każdy interfejs.",
  komentarzReguly: "Krótki opis reguły, do 80 znaków, bez apostrofu. Opis nie wpływa na ocenę skutków usunięcia reguły.",
  adresBlokady: "Adres IP albo sieć w zapisie 203.0.113.0/24 (sieć o dowolnej wielkości). Blokada adresu, z którego teraz łączysz się z serwerem, adresów serwerów Danaco, sieci prywatnej albo pętli zwrotnej ma w oknie ostrzeżenie o skutku.",
  komentarzBlokady: "Krótki opis blokady, do 80 znaków, bez apostrofu.",
});

KONTEKSTY_ZARZADZANIA["dodaj-regule-zapory"] = {
  tytul: "Otworzyć port w zaporze?", przycisk: "Dodaj regułę", ryzyko: { poziom: "srednie", powod: "Otwarcie portu zwiększa powierzchnię ataku serwera." },
  cofniecie: "Regułę usuwa się na tej stronie.", coSieStanie: ["Zapora zacznie przepuszczać ruch przychodzący do wskazanego portu."],
};

KONTEKSTY_ZARZADZANIA["usun-regule-zapory"] = {
  tytul: "Usunąć regułę zapory?", przycisk: "Usuń regułę", ryzyko: { poziom: "srednie", powod: "Usługa korzystająca z reguły może przestać odpowiadać." },
  cofniecie: "Regułę można dodać z powrotem z tymi samymi parametrami.", coSieStanie: ["Ruch dopuszczany przez regułę zostanie zablokowany."],
};

KONTEKSTY_ZARZADZANIA["zablokuj-adres-w-zaporze"] = {
  tytul: "Zablokować adres w zaporze?", przycisk: "Zablokuj adres", ryzyko: { poziom: "srednie", powod: "Zablokowany adres straci dostęp do wszystkich usług serwera." },
  cofniecie: "Regułę blokującą usuwa się na tej stronie przyciskiem „Zdejmij blokadę”.", coSieStanie: ["Zapora odrzuci cały ruch przychodzący z tego adresu."],
};

KONTEKSTY_ZARZADZANIA["zdejmij-blokade-fail2ban"] = {
  tytul: "Zdjąć blokadę Fail2ban?", przycisk: "Zdejmij blokadę", ryzyko: { poziom: "srednie", powod: "Adres, który wyglądał na atakującego, odzyska dostęp." },
  cofniecie: "Adres można zablokować w zaporze na tej stronie albo poczekać, aż Fail2ban zablokuje go sam.", coSieStanie: ["Adres będzie mógł znowu próbować logowania."],
};

function firewallBlockReason(address, comment) {
  if (!address) return "Wpisz adres IP albo sieć.";
  if (!FIREWALL_BLOCK_PATTERN.test(address)) return "Adres musi być adresem IP albo siecią w zapisie 203.0.113.0/24.";
  const [ip, mask] = address.split("/");
  const version = ip.includes(":") ? 6 : 4;
  if (mask !== undefined && Number(mask) > FIREWALL_MAX_MASKS[version]) return "Maska sieci jest za duża.";
  if (comment.length > 80) return "Komentarz może mieć najwyżej 80 znaków.";
  if (comment.includes("'")) return "Komentarz nie może zawierać apostrofu.";
  return null;
}

/* ---------- Reguły UFW ---------- */
function firewallRuleName(r) { return tekstLub(r.cel_opis, r.cel); }

function firewallRuleSource(r) {
  if (r.zrodlo === "Anywhere") return "Każdy adres";
  return r.zrodlo === "0.0.0.0/0" || r.zrodlo === "::/0" ? "Cały internet (" + r.zrodlo + ")" : r.zrodlo;
}

function firewallRuleRows(reguly) {
  return reguly.map((r) => ({
    id: areaSafeId(r.numery.join("-")), r, name: firewallRuleName(r), blocking: r.dzialanie === "DENY" || r.dzialanie === "REJECT", top: Math.max(...r.numery),
    versions: [r.ipv4 ? "IPv4" : null, r.ipv6 ? "IPv6" : null].filter(Boolean).join(", "),
  }));
}

function firewallRuleContext(ctx, row) {
  const r = row.r;
  const context = kontekstZarzadzania("usun-regule-zapory", ctx.nazwa, { numery: r.numery, regula: r.id }, "Zapora", [["Serwer", ctx.nazwa], ["Reguła", row.name], ["Źródło", tekstLub(r.zrodlo_opis, r.zrodlo)]]);
  if (row.blocking) {
    Object.assign(context, {
      tytul: "Zdjąć blokadę zapory?", przycisk: "Zdejmij blokadę", ryzyko: { poziom: "srednie", powod: "Adres znów będzie mógł łączyć się z usługami serwera." },
      cofniecie: "Adres można zablokować ponownie na tej stronie.", coSieStanie: ["Zapora przestanie odrzucać ruch z tego adresu."],
    });
  }
  return context;
}

function firewallRuleActions(ctx, row) {
  return {
    main: { label: "Szczegóły", rowClick: true, icon: "szewron", attrs: { "data-panel-opener": row.id }, onclick: () => openDetailPanel(row.id) },
    more: [{ id: "delete", label: row.blocking ? "Zdejmij blokadę" : "Usuń regułę", danger: true, onclick: areaGuard(ctx, () => otworzOknoAkcji(firewallRuleContext(ctx, row))) }],
  };
}

function firewallRulesBulk(ctx, chosen) {
  const ordered = chosen.slice().sort((a, b) => b.top - a.top);
  const remove = () => areaBulkConfirm({
    verb: "Usuń", title: "Usunąć zaznaczone reguły zapory?", noun: "reguł", concurrency: 1, danger: true,
    items: ordered.map((row) => ({ id: row.id, label: row.name + " · " + firewallRuleSource(row.r), skip: ctx.blokada, change: { before: FIREWALL_ACTIONS[row.r.dzialanie] || row.r.dzialanie, after: "usunięta" }, run: () => areaRunAction(ctx.nazwa, "usun-regule-zapory", { numery: row.r.numery, regula: row.r.id }) })),
    effects: ["Zapora przestanie stosować zaznaczone reguły: zezwolenia znikną, a zablokowane adresy znów będą mogły się łączyć.", "Reguły dostępu przez tunel sieci prywatnej i SSH są chronione po stronie usługi.", "Reguły idą od najwyższego numeru."],
    risk: { level: "wysokie", reason: "Usunięcie zezwolenia może odciąć usługę albo Ciebie od serwera." }, reversible: { value: "yes", note: "Regułę można dodać ponownie formularzem „Nowa reguła” albo blokadą adresu." },
  });
  return h("button", { type: "button", klasa: "button button-maly button-niebezpieczny", klucz: "bulk|usun-reguly", "data-akcja": "firewall-bulk-delete", onclick: remove }, "Usuń zaznaczone");
}

function firewallRulesPanel(ctx, rows) {
  return detailPanel({
    key: "zapora-reguly", items: rows, getId: (row) => row.id,
    render: (row) => {
      const r = row.r;
      return {
        title: row.name, kicker: "Reguła zapory",
        actions: [{ id: "panel-delete", label: row.blocking ? "Zdejmij blokadę" : "Usuń regułę", danger: true, onclick: areaGuard(ctx, () => otworzOknoAkcji(firewallRuleContext(ctx, row))) }],
        facts: [
          { id: "dzialanie", label: "Działanie", value: FIREWALL_ACTIONS[r.dzialanie] || r.dzialanie, state: { level: r.dzialanie === "ALLOW" ? "ok" : "uwaga", text: FIREWALL_ACTIONS[r.dzialanie] || String(r.dzialanie) } },
          { id: "zrodlo", label: "Źródło", value: firewallRuleSource(r), mono: true, copy: r.zrodlo },
          { id: "kierunek", label: "Kierunek", value: r.kierunek ? "ruch przychodzący" : null },
          { id: "komentarz", label: "Komentarz", value: tekstLub(r.komentarz, null) },
          { id: "wersje", label: "Wersje IP", value: row.versions || null },
          { id: "numery", label: "Numery reguł", value: r.numery.join(", "), mono: true },
          { id: "krytyczna", label: "Rodzaj", value: r.krytyczna ? "Krytyczna (SSH, diagnostyka albo sieć prywatna)" : "Zwykła", state: r.krytyczna ? { level: "info", text: "Okno opisze skutek" } : null },
        ],
      };
    },
  });
}

function firewallRulesSection(ctx, d, reguly) {
  const rows = firewallRuleRows(reguly);
  const table = (visible) => dataTable({
    key: "zapora-reguly", label: "Reguły zapory UFW", rows: visible, select: true, rowLabel: (row) => "reguła " + row.name, emptyText: d.aktywna ? "Zapora nie ma żadnych reguł." : "Zapora jest wyłączona.",
    columns: [
      { id: "regula", label: "Reguła", priority: 1, main: true, sortable: true, value: (row) => row.name, render: (row) => h("span", { klasa: "mono" }, row.name) },
      { id: "dzialanie", label: "Działanie", priority: 1, sortable: true, value: (row) => FIREWALL_ACTIONS[row.r.dzialanie] || row.r.dzialanie,
        render: (row) => plakietka(row.r.dzialanie === "ALLOW" ? "ok" : "uwaga", FIREWALL_ACTIONS[row.r.dzialanie] || row.r.dzialanie, "Co zapora robi z ruchem pasującym do reguły.") },
      { id: "zrodlo", label: "Źródło", priority: 2, sortable: true, value: (row) => row.r.zrodlo, render: (row) => h("span", { klasa: "mono" }, firewallRuleSource(row.r)) },
      { id: "komentarz", label: "Komentarz", priority: 3, value: (row) => row.r.komentarz, render: (row) => tekstLub(row.r.komentarz, "—") },
      { id: "wersje", label: "Wersje IP", priority: 4, value: (row) => row.versions, render: (row) => row.versions || "—" },
    ],
    actions: (row) => firewallRuleActions(ctx, row), bulk: (chosen) => firewallRulesBulk(ctx, chosen),
  });
  const list = filterList({
    key: "zapora-reguly", items: rows, step: 25, label: "Filtry reguł zapory", text: (row) => row.name + " " + row.r.zrodlo + " " + tekstLub(row.r.komentarz, ""), emptyText: d.aktywna ? "Zapora nie ma żadnych reguł." : "Zapora jest wyłączona.",
    dimensions: [
      { id: "dzialanie", label: "Działanie", value: (row) => String(row.r.dzialanie).toLowerCase(), options: Object.keys(FIREWALL_ACTIONS).filter((k) => rows.some((row) => row.r.dzialanie === k)).map((k) => ({ value: k.toLowerCase(), label: FIREWALL_ACTIONS[k] })) },
      { id: "wersja", label: "Wersja IP", value: (row) => (row.r.ipv4 && row.r.ipv6 ? "oba" : (row.r.ipv6 ? "ipv6" : "ipv4")), options: [{ value: "ipv4", label: "IPv4" }, { value: "ipv6", label: "IPv6" }, { value: "oba", label: "Obie" }] },
      { id: "rodzaj", label: "Rodzaj", value: (row) => (row.r.krytyczna ? "krytyczne" : "zwykle"), options: [{ value: "krytyczne", label: "Krytyczne" }, { value: "zwykle", label: "Zwykłe" }] },
    ],
    render: table,
  });
  return section({ key: "zapora-reguly", title: "Reguły zapory", subtitle: "Zaznacz reguły, żeby usunąć je jednym oknem; reguły SSH, diagnostyki i sieci prywatnej opisują w oknie, kogo odetną od serwera." }, detailLayout(list, firewallRulesPanel(ctx, rows)));
}

/* ---------- Fail2ban i blokada adresu ---------- */
function firewallBanRows(f2b) {
  const used = new Set();
  return tablica(f2b.wiezienia).flatMap((j) => tablica(j.zablokowane).map((address) => ({ id: areaSafeId(j.nazwa + ":" + address, used), jail: j.nazwa, address })));
}

function firewallBanActions(ctx, row) {
  const unban = () => otworzOknoAkcji(kontekstZarzadzania("zdejmij-blokade-fail2ban", ctx.nazwa, { wiezienie: row.jail, adres: row.address }, "Zapora", [["Serwer", ctx.nazwa], ["Adres", row.address], ["Więzienie", row.jail]]));
  const block = () => otworzOknoAkcji(kontekstZarzadzania("zablokuj-adres-w-zaporze", ctx.nazwa, { adres: row.address, komentarz: "Fail2ban: " + row.jail }, "Zapora", [["Serwer", ctx.nazwa], ["Adres", row.address]]));
  return { unban: areaGuard(ctx, unban), block: areaGuard(ctx, block) };
}

function firewallBansBulk(ctx, chosen) {
  const unban = () => areaBulkConfirm({
    verb: "Zdejmij", title: "Zdjąć zaznaczone blokady Fail2ban?", noun: "blokad", concurrency: 3,
    items: chosen.map((row) => ({ id: row.id, label: row.address + " · " + row.jail, skip: ctx.blokada, change: { before: "zablokowany", after: "odblokowany" }, run: () => areaRunAction(ctx.nazwa, "zdejmij-blokade-fail2ban", { wiezienie: row.jail, adres: row.address }) })),
    effects: ["Adresy znów będą mogły łączyć się z usługami serwera; przy kolejnych błędach logowania Fail2ban zablokuje je ponownie."],
    risk: { level: "srednie", reason: "Adres, który wyglądał na atakującego, odzyska dostęp." }, reversible: { value: "yes", note: "„Zablokuj w zaporze” albo kolejna blokada Fail2ban." },
  });
  const block = () => areaBulkConfirm({
    verb: "Zablokuj", title: "Zablokować zaznaczone adresy w zaporze na stałe?", noun: "adresów", concurrency: 1, danger: true,
    items: chosen.map((row) => ({ id: row.id, label: row.address + " · " + row.jail, skip: ctx.blokada, change: { before: "blokada Fail2ban", after: "stała blokada w zaporze" }, run: () => areaRunAction(ctx.nazwa, "zablokuj-adres-w-zaporze", { adres: row.address, komentarz: "Fail2ban: " + row.jail }) })),
    effects: ["Zapora odrzuci cały ruch przychodzący z tych adresów, także po wygaśnięciu blokady Fail2ban."],
    risk: { level: "srednie", reason: "Zablokowany adres straci dostęp do wszystkich usług serwera." }, reversible: { value: "yes", note: "Usuń regułę w tabeli reguł zapory." },
  });
  const button = (label, action, onclick, klass) => h("button", { type: "button", klasa: ["button button-maly", klass || "button-obrys"], klucz: "bulk|" + action, "data-akcja": action, onclick }, label);
  return [button("Zdejmij blokady", "firewall-bulk-unban", unban), button("Zablokuj w zaporze", "firewall-bulk-block", block, "button-niebezpieczny")];
}

function firewallBansPanel(ctx, rows) {
  return detailPanel({
    key: "zapora-blokady", items: rows, getId: (row) => row.id,
    render: (row) => {
      const actions = firewallBanActions(ctx, row);
      return {
        title: row.address, kicker: "Blokada Fail2ban",
        actions: [{ id: "panel-unban", label: "Zdejmij blokadę", onclick: actions.unban }, { id: "panel-block", label: "Zablokuj w zaporze", danger: true, onclick: actions.block }],
        facts: [{ id: "adres", label: "Adres", value: row.address, mono: true, copy: true }, { id: "wiezienie", label: "Więzienie", value: row.jail, hint: "Reguła Fail2ban, która zablokowała adres." }],
      };
    },
  });
}

function firewallBansSection(ctx, d) {
  const f2b = d.fail2ban || {};
  const head = { key: "zapora-fail2ban", title: "Blokady Fail2ban", subtitle: "Adresy zablokowane na pewien czas po nieudanych próbach logowania." };
  if (!f2b.dostepny) return section(head, komunikat("info", tekstLub(f2b.powod, "Nie udało się odczytać blokad Fail2ban.")));
  const rows = firewallBanRows(f2b);
  const table = (visible) => dataTable({
    key: "zapora-blokady", label: "Adresy zablokowane przez Fail2ban", rows: visible, select: true, rowLabel: (row) => "adres " + row.address + ", więzienie " + row.jail, emptyText: "Fail2ban nie blokuje teraz żadnego adresu.",
    columns: [
      { id: "adres", label: "Adres", priority: 1, main: true, sortable: true, value: (row) => row.address, render: (row) => h("span", { klasa: "mono" }, row.address) },
      { id: "wiezienie", label: "Więzienie", priority: 1, sortable: true, value: (row) => row.jail },
    ],
    actions: (row) => {
      const a = firewallBanActions(ctx, row);
      return { main: { label: "Zdejmij blokadę", icon: "blokada", attrs: { "data-akcja": "firewall-unban" }, onclick: a.unban }, more: [{ id: "block", label: "Zablokuj w zaporze", danger: true, onclick: a.block }, { id: "details", label: "Szczegóły", onclick: () => openDetailPanel(row.id) }] };
    },
    bulk: (chosen) => firewallBansBulk(ctx, chosen),
  });
  const jails = Array.from(new Set(rows.map((row) => row.jail))).sort();
  const list = filterList({
    key: "zapora-blokady", items: rows, step: 25, label: "Filtry blokad Fail2ban", text: (row) => row.address + " " + row.jail, emptyText: "Fail2ban nie blokuje teraz żadnego adresu.",
    dimensions: [{ id: "wiezienie", label: "Więzienie", value: (row) => row.jail, options: jails.map((j) => ({ value: j, label: j })) }], render: table,
  });
  return section(head, detailLayout(list, firewallBansPanel(ctx, rows)));
}

function firewallBlockSection(ctx, d) {
  const f = formularzZarzadzania("blokada-adresu|" + ctx.nazwa, FIREWALL_BLOCK_FORM);
  const adres = f.adres.trim();
  const komentarz = f.komentarz.trim();
  let powod = ctx.blokada;
  if (!powod && !d.aktywna) powod = "Zapora jest wyłączona, więc blokada adresu niczego by nie zmieniła.";
  if (!powod) powod = firewallBlockReason(adres, komentarz);
  return section({ key: "zapora-blokada", title: "Zablokuj adres", subtitle: "Zapora odrzuci cały ruch przychodzący z podanego adresu albo sieci, także do SSH i witryn. Blokada adresu, z którego łączysz się teraz, serwerów Danaco albo sieci prywatnej ma w oknie ostrzeżenie o skutku." },
    h("form", { klasa: "management-form", novalidate: true, autocomplete: "off", klucz: "zapora|formularz-blokady", onsubmit: (e) => { e.preventDefault(); } },
      poleTekstowe({ klucz: "adres-blokady", etykieta: "Adres IP albo sieć", wartosc: f.adres, maks: 43, opis: OPISY.zarzadzanie.pola.adresBlokady, zmiana: (v) => { f.adres = v; odswiezWidok(); } }),
      poleTekstowe({ klucz: "komentarz-blokady", etykieta: "Opis blokady", wartosc: f.komentarz, maks: 80, opis: OPISY.zarzadzanie.pola.komentarzBlokady, zmiana: (v) => { f.komentarz = v; odswiezWidok(); } }),
      przyciskAkcji({
        klucz: "zapora|blokada|zablokuj", tekst: "Zablokuj adres", maly: false, wariant: "button-obrys", dostepna: !powod, powodBlokady: powod,
        etykietaDostepna: "Zablokuj adres w zaporze serwera " + ctx.nazwa, opis: powod ? "Niedostępne: " + powod : OPISY.zarzadzanie.przyciski.zablokujAdres,
        dziala: () => otworzOknoAkcji(kontekstZarzadzania("zablokuj-adres-w-zaporze", ctx.nazwa, { adres, komentarz }, "Zapora", [["Serwer", ctx.nazwa], ["Adres", adres]])),
      })));
}

/* ---------- Porty Dockera (tylko odczyt) ---------- */
function firewallDockerPortBadge(p) {
  if (p.omija_zapore) return plakietka("uwaga", "Omija UFW", "Docker wpisuje własne reguły przed regułami UFW, więc zapora nie kontroluje tego portu.");
  const cut = p.odciety_przez_zapore_docker ? FIREWALL_DOCKER_CUT[p.zasieg] : null;
  return plakietka("ok", "Poza internetem", cut || "Port nasłuchuje tylko na tym serwerze, więc zapora nie ma czego pilnować.");
}

function firewallDockerSection(ctx, d) {
  const dk = d.docker || {};
  const head = {
    key: "zapora-docker", title: "Porty opublikowane przez Docker",
    subtitle: "Docker wpisuje własne reguły przed regułami UFW, więc te porty są dostępne mimo listy reguł zapory. Zasięg portu zmienia się w pliku Compose projektu, a nie w zaporze.",
  };
  if (!dk.dostepny) return section(head, komunikat("info", tekstLub(dk.powod, "Nie udało się odczytać portów kontenerów.")));
  const used = new Set();
  const rows = tablica(dk.porty).map((p) => ({ id: areaSafeId(p.kontener + ":" + p.port_hosta + ":" + p.protokol, used), p, scope: FIREWALL_DOCKER_SCOPES[p.zasieg] || ["neutralna", String(p.zasieg), null] }));
  const panel = detailPanel({
    key: "zapora-docker", items: rows, getId: (row) => row.id,
    render: (row) => ({
      title: row.p.kontener + " · " + row.p.port_hosta + "/" + row.p.protokol, kicker: "Port Dockera", pageHref: adresKontenera(ctx.nazwa, row.p.kontener),
      facts: [
        { id: "kontener", label: "Kontener", value: row.p.kontener, href: adresKontenera(ctx.nazwa, row.p.kontener), linkLabel: "Otwórz kontener" },
        { id: "projekt", label: "Projekt Compose", value: tekstLub(row.p.projekt, null) },
        { id: "port", label: "Port", value: row.p.port_hosta + "/" + row.p.protokol + " → " + row.p.port_kontenera, mono: true },
        { id: "zasieg", label: "Kto się połączy", value: row.scope[2], state: { level: row.scope[0], text: row.scope[1] } },
        { id: "zapora", label: "Zapora", value: row.p.omija_zapore ? "Docker omija reguły UFW dla tego portu." : "Zapora lub zasięg portu chroni ten port.", state: row.p.omija_zapore ? { level: "uwaga", text: "Omija UFW" } : { level: "ok", text: "Poza internetem" } },
      ],
      related: [{ label: "Kontenery serwera", href: adresObszaru(ctx.nazwa, "kontenery") }],
    }),
  });
  const table = (visible) => dataTable({
    key: "zapora-docker", label: "Porty opublikowane przez Docker", rows: visible, rowLabel: (row) => "port " + row.p.port_hosta + " kontenera " + row.p.kontener, emptyText: "Żaden działający kontener nie publikuje portów na tym serwerze.",
    columns: [
      { id: "kontener", label: "Kontener", priority: 1, main: true, sortable: true, value: (row) => row.p.kontener, render: (row) => [h("a", { klasa: "table-nazwa-wiersza", href: adresKontenera(ctx.nazwa, row.p.kontener), opis: "Otwiera stronę tego kontenera." }, row.p.kontener), row.p.projekt ? h("span", { klasa: "area-kit-note" }, " projekt " + row.p.projekt) : null] },
      { id: "port", label: "Port", priority: 1, sortable: true, numeric: true, value: (row) => row.p.port_hosta, render: (row) => h("span", { klasa: "mono" }, row.p.port_hosta + "/" + row.p.protokol + " → " + row.p.port_kontenera) },
      { id: "zasieg", label: "Kto się połączy", priority: 2, sortable: true, value: (row) => row.scope[1], render: (row) => plakietka(row.scope[0], row.scope[1], row.scope[2]) },
      { id: "zapora", label: "Zapora", priority: 3, sortable: true, value: (row) => (row.p.omija_zapore ? 1 : 0), render: (row) => firewallDockerPortBadge(row.p) },
    ],
    actions: (row) => ({ main: { label: "Szczegóły", rowClick: true, icon: "szewron", attrs: { "data-panel-opener": row.id }, onclick: () => openDetailPanel(row.id) } }),
  });
  const list = filterList({
    key: "zapora-docker", items: rows, step: 25, label: "Filtry portów Dockera", text: (row) => row.p.kontener + " " + tekstLub(row.p.projekt, "") + " " + row.p.port_hosta, emptyText: "Żaden działający kontener nie publikuje portów na tym serwerze.",
    dimensions: [
      { id: "zasieg", label: "Zasięg", value: (row) => String(row.p.zasieg), options: Object.keys(FIREWALL_DOCKER_SCOPES).filter((k) => rows.some((row) => row.p.zasieg === k)).map((k) => ({ value: k, label: FIREWALL_DOCKER_SCOPES[k][1] })) },
      { id: "zapora", label: "Zapora", value: (row) => (row.p.omija_zapore ? "omija" : "poza"), options: [{ value: "omija", label: "Omija UFW" }, { value: "poza", label: "Poza internetem" }] },
    ],
    render: table,
  });
  return section(head, detailLayout(list, panel));
}

/* ---------- Nowa reguła ---------- */
function firewallNewRuleSection(ctx, d) {
  const f = formularzZarzadzania("nowa-regula|" + ctx.nazwa, FIREWALL_NEW_RULE_FORM);
  const port = f.port.trim();
  const zrodlo = f.zrodlo.trim();
  const interfejs = f.interfejs.trim();
  const komentarz = f.komentarz.trim();
  let powod = ctx.blokada;
  if (!powod && !d.aktywna) powod = "Zapora jest wyłączona, więc nowa reguła niczego by nie zmieniła.";
  if (!powod && !port) powod = "Wpisz numer portu.";
  if (!powod && !FIREWALL_PORT_PATTERN.test(port)) powod = "Port musi być liczbą od 1 do 65535 albo zakresem w postaci 8000:8010.";
  if (!powod && port.split(":").some((x) => Number(x) < 1 || Number(x) > 65535)) powod = "Port musi być liczbą od 1 do 65535.";
  if (!powod && port.includes(":") && f.protokol === "dowolny") powod = "Zakres portów wymaga wskazania protokołu TCP albo UDP.";
  if (!powod && zrodlo && !FIREWALL_SOURCE_PATTERN.test(zrodlo)) powod = "Źródło musi być adresem IP albo siecią w zapisie 10.0.0.0/24.";
  if (!powod && interfejs && !FIREWALL_INTERFACE_PATTERN.test(interfejs)) powod = "Nazwa interfejsu jest niepoprawna.";
  if (!powod && komentarz.length > 80) powod = "Komentarz może mieć najwyżej 80 znaków.";
  if (!powod && komentarz.includes("'")) powod = "Komentarz nie może zawierać apostrofu.";
  return section({ key: "zapora-nowa", title: "Otwórz port", subtitle: "Dodaje regułę przepuszczającą ruch przychodzący do wskazanego portu." },
    h("form", { klasa: "management-form", novalidate: true, autocomplete: "off", klucz: "zapora|formularz-nowa", onsubmit: (e) => { e.preventDefault(); } },
      poleTekstowe({ klucz: "port-reguly", etykieta: "Port", wartosc: f.port, maks: 11, tryb: "numeric", opis: OPISY.zarzadzanie.pola.portReguly, zmiana: (v) => { f.port = v; odswiezWidok(); } }),
      poleWyboru({
        klucz: "protokol-reguly", etykieta: "Protokół", wartosc: f.protokol, opis: OPISY.zarzadzanie.pola.protokolReguly,
        opcje: [["tcp", "TCP"], ["udp", "UDP"], ["dowolny", "Dowolny"]], zmiana: (v) => { f.protokol = v; odswiezWidok(); },
      }),
      poleTekstowe({ klucz: "zrodlo-reguly", etykieta: "Źródło (puste: każdy adres)", wartosc: f.zrodlo, maks: 43, opis: OPISY.zarzadzanie.pola.zrodloReguly, zmiana: (v) => { f.zrodlo = v; odswiezWidok(); } }),
      poleTekstowe({ klucz: "interfejs-reguly", etykieta: "Interfejs (puste: każdy)", wartosc: f.interfejs, maks: 15, opis: OPISY.zarzadzanie.pola.interfejsReguly, zmiana: (v) => { f.interfejs = v; odswiezWidok(); } }),
      poleTekstowe({ klucz: "komentarz-reguly", etykieta: "Komentarz", wartosc: f.komentarz, maks: 80, opis: OPISY.zarzadzanie.pola.komentarzReguly, zmiana: (v) => { f.komentarz = v; odswiezWidok(); } }),
      przyciskAkcji({
        klucz: "zapora|nowa|dodaj", tekst: "Dodaj regułę", maly: false, wariant: "button-obrys", dostepna: !powod, powodBlokady: powod,
        etykietaDostepna: "Dodaj regułę zapory na serwerze " + ctx.nazwa, opis: powod ? "Niedostępne: " + powod : OPISY.zarzadzanie.przyciski.dodajRegule,
        dziala: () => otworzOknoAkcji(kontekstZarzadzania("dodaj-regule-zapory", ctx.nazwa, { port: Number.isInteger(Number(port)) && !port.includes(":") ? Number(port) : port, protokol: f.protokol, zrodlo, interfejs, komentarz }, "Zapora",
          [["Serwer", ctx.nazwa], ["Port", port], ["Protokół", f.protokol]])),
      })));
}

/* ---------- Strona obszaru ---------- */
export function trescZapora(ctx) {
  const { w, d, reguly } = daneZapory(ctx);
  const params = app.trasa && app.trasa.parametry ? app.trasa.parametry : {};
  const nazwyPolityk = { deny: "Blokuje", allow: "Przepuszcza", reject: "Odrzuca" };
  const bans = d && d.fail2ban && d.fail2ban.dostepny ? firewallBanRows(d.fail2ban).length : null;
  const tabs = queryTabs({
    base: adresObszaru(ctx.nazwa, "zapora"), defaultId: "reguly", params: { karta: params.karta }, label: "Karty zapory", key: "karty-zapory",
    tabs: FIREWALL_TABS.map((tab) => (tab.id === "reguly" ? Object.assign({ count: reguly.length }, tab) : (tab.id === "blokady" && bans !== null ? Object.assign({ count: bans }, tab) : tab))),
  });
  const card = (data) => {
    if (tabs.active === "blokady") return [firewallBansSection(ctx, data), firewallBlockSection(ctx, data)];
    if (tabs.active === "docker") return firewallDockerSection(ctx, data);
    if (tabs.active === "nowa") return firewallNewRuleSection(ctx, data);
    return firewallRulesSection(ctx, data, reguly);
  };
  const domyslne = d ? d.domyslne || {} : {};
  return {
    statystyki: d ? [
      { etykieta: "Zapora", wartosc: d.aktywna ? "Włączona" : "Wyłączona", slowna: true, plakietka: d.aktywna ? null : plakietka("uwaga", "Wyłączona") },
      { etykieta: "Reguły", wartosc: String(reguly.length) },
      { etykieta: "Ruch przychodzący", wartosc: nazwyPolityk[domyslne.incoming] || "—", slowna: true, kontekst: "bez pasującej reguły" },
      { etykieta: "Krytyczne", wartosc: String(reguly.filter((r) => r.krytyczna).length), kontekst: "SSH, diagnostyka, sieć prywatna" },
      { etykieta: "Porty Dockera", wartosc: d.docker && d.docker.dostepny ? String(tablica(d.docker.porty).filter((p) => p.zasieg === "swiat").length) : "—", kontekst: "dostępne z internetu mimo UFW" },
    ] : [],
    tresc: [
      notatkaNapraw(ctx), tabs.node,
      areaEntryView("zapora", w, { what: "reguły zapory", emptyWhat: "reguł", height: 240, render: (data) => [card(data), w.pobrano ? h("p", { klasa: "przyciszone", klucz: "zapora|pobrano" }, "Pobrano " + dataGodzina(data.pobrano)) : null] }),
    ],
  };
}
