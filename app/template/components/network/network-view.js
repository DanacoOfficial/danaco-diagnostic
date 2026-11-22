// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { bajty, godzina, liczba, ms, odniesienie, tablica, tekstLub, wiek, wiekOd } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { adresObszaru, adresSerwera } from "../../common/routes.js";
import { progi, stopien } from "../../common/ratings.js";
import { ETYKIETY_OCENY_OBSZARU } from "../../common/for-areas.js";
import { DROGI, ETYKIETY_ROLI, PORZADEK_ROLI, STAN_INTERFEJSU, siecSerwera } from "./network.js";
import { kontekstDostepu } from "../access/access.js";
import { otworzOknoAkcji } from "../repair-window/repair-window.js";
import { przyciskAkcji } from "../button/button.js";
import { plakietka } from "../badge/badge.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { dataTable } from "../data-table/data-table.js";
import { areaExpand, areaKey, areaList, areaOptions, areaRank, areaResource, areaSection, areaStateOptions, areaSummary, areaToken } from "../services/area-list.js";

/* ---------- Obszar „Sieć”: podsumowanie łączności, lista połączeń sieciowych (problemy najpierw), pozostałe serwery, tunel danaco-vrack i monitoring sieci ---------- */
const NET_ROUTE_SHORT = { wireguard: "Tunel", ssh: "SSH", brak: "Brak" };
const NET_IMPORTANT = ["publiczny", "vrack", "wireguard"];

function netNeighbour(neighbours) {
  return neighbours.find((n) => !n.osiagalny) || neighbours[0];
}

function netNeighbourName(neighbours, n) {
  return neighbours.length > 1 && typeof n.serwer === "string" ? "Serwer " + n.serwer : "Drugi serwer";
}

function netRow(i) {
  const known = STAN_INTERFEJSU[i.stan] || ["neutralna", String(i.stan)];
  const important = NET_IMPORTANT.includes(i.rola);
  const level = i.stan !== "dziala" && important ? (i.stan === "brak" ? "krytyczne" : "uwaga") : known[0];
  return { id: areaToken(i.nazwa), name: tekstLub(i.nazwa, "—"), i, level, text: known[1], rank: areaRank(level), role: PORZADEK_ROLI[i.rola] === undefined ? 5 : PORZADEK_ROLI[i.rola] };
}

function netDetails(ctx, row) {
  const i = row.i;
  return [factList({
    key: "interfejs-" + row.id, label: "Szczegóły połączenia " + row.name,
    items: [
      { id: "stan", label: "Stan", value: row.text, state: { level: row.level, text: row.text }, hint: OPISY.stany.interfejs[i.stan] || null },
      { id: "rola", label: "Rola", value: ETYKIETY_ROLI[i.rola] || String(i.rola), hint: OPISY.stany.rolaInterfejsu[i.rola] || OPISY.stany.rolaInterfejsu.inne },
      { id: "adresy", label: "Adresy", value: tablica(i.adresy).length ? tablica(i.adresy).join(", ") : null, mono: true, copy: tablica(i.adresy).length > 0 },
      { id: "mtu", label: "Maks. pakiet (MTU)", value: Number.isFinite(i.mtu) ? i.mtu : null },
    ],
  }), h("p", { klasa: "area-links", klucz: "interfejs|linki|" + row.id }, linkStrzalka("Reguły zapory tego serwera", adresObszaru(ctx.nazwa, "zapora"), "siec|link-zapora|" + row.id))];
}

function netNeighboursTable(ctx, neighbours) {
  const rows = neighbours.map((n) => ({ id: areaToken(n.serwer || "inny"), name: tekstLub(n.serwer, "—"), n }));
  return dataTable({
    key: areaKey(ctx, "siec-sasiedzi"), label: "Łączność z pozostałymi serwerami", rows, rowLabel: (r) => r.name, emptyText: "Ten serwer nie łączy się z innymi serwerami.",
    columns: [
      { id: "nserwer", label: "Serwer", priority: 1, main: true, value: (r) => r.name, render: (r) => (typeof r.n.serwer === "string" ? h("a", { klasa: "table-nazwa-wiersza", href: adresSerwera(r.n.serwer) }, r.n.serwer) : "—") },
      { id: "nstan", label: "Stan", priority: 1, value: (r) => (r.n.osiagalny ? 1 : 0), render: (r) => (r.n.osiagalny ? plakietka("ok", "Odpowiada", "Drugi serwer odpowiada na zapytania.") : plakietka("krytyczne", "Nie odpowiada", tekstLub(r.n.powod, "Drugi serwer nie odpowiada."))) },
      { id: "ndroga", label: "Droga", priority: 2, value: (r) => r.n.droga, render: (r) => h("span", { opis: OPISY.stany.droga[r.n.droga] || null }, DROGI[r.n.droga] || String(r.n.droga)) },
      { id: "nopoznienie", label: "Opóźnienie", priority: 2, numeric: true, value: (r) => r.n.opoznienie_ms, render: (r) => (Number.isFinite(r.n.opoznienie_ms) ? liczba(r.n.opoznienie_ms, 1) + " ms" : "—") },
      { id: "nkontakt", label: "Ostatni kontakt", priority: 3, value: (r) => ms(r.n.ostatni_kontakt), render: (r) => (wiekOd(r.n.ostatni_kontakt) ? wiekOd(r.n.ostatni_kontakt) + " temu" : "—") },
    ],
  });
}

function netPeersTable(ctx, peers) {
  const pr = progi();
  const rows = peers.map((p, idx) => {
    const t = ms(p.ostatnie_uzgodnienie);
    const age = t === null ? null : (odniesienie() - t) / 1000;
    const level = age === null ? "krytyczne" : (stopien(age, pr.wg_uzgodnienie_s) || "ok");
    return { id: "peer-" + idx, name: tekstLub(p.nazwa, "nieznane urządzenie"), p, t, age, level, rank: areaRank(level) };
  });
  return dataTable({
    key: areaKey(ctx, "siec-tunel"), label: "Urządzenia połączone tunelem danaco-vrack", rows, rowLabel: (r) => r.name, emptyText: "Tunel nie ma jeszcze żadnych połączonych urządzeń.", defaultSort: "ptyle",
    columns: [
      { id: "pnazwa", label: "Urządzenie", priority: 1, main: true, sortable: true, value: (r) => r.name, render: (r) => h("span", { klasa: "table-nazwa-wiersza" }, r.name) },
      { id: "ptyle", label: "Ostatnia łączność", priority: 1, sortable: true, value: (r) => r.rank, render: (r) => [r.age === null ? "nigdy" : wiek(r.age) + " temu", r.level === "ok" ? null : [" ", plakietka(r.level, ETYKIETY_OCENY_OBSZARU[r.level], null)]] },
      { id: "padres", label: "Adres", priority: 2, sortable: true, value: (r) => r.p.adres, render: (r) => h("span", { klasa: "mono table-mono" }, tekstLub(r.p.adres, "—")) },
      { id: "podebrano", label: "Odebrano", priority: 3, sortable: true, numeric: true, value: (r) => r.p.odebrano_b, render: (r) => bajty(r.p.odebrano_b) || "—" },
      { id: "pwyslano", label: "Wysłano", priority: 3, sortable: true, numeric: true, value: (r) => r.p.wyslano_b, render: (r) => bajty(r.p.wyslano_b) || "—" },
    ],
  });
}

function netMonitoringSection(ctx, mon) {
  const state = (s) => ({ ok: ["ok", "W porządku"], uwaga: ["uwaga", "Uwaga"], blad: ["krytyczne", "Błąd"] }[String(s).toLowerCase()] || ["neutralna", String(s)]);
  const rows = mon.sprawdzenia.filter((c) => c && typeof c === "object").map((c, i) => { const m = state(c.stan); return { id: "spr-" + i, name: tekstLub(c.nazwa, "—"), c, m, rank: areaRank(m[0]) }; });
  return section({ key: "monitoring", title: "Monitoring sieci", subtitle: (mon.wygenerowano ? "Stan z " + godzina(mon.wygenerowano) + ". " : "") + "Wyniki sprawdzeń wykonywanych przez monitoring sieci prywatnej.", collapsible: true, collapsed: true },
    dataTable({
      key: areaKey(ctx, "siec-monitoring"), label: "Sprawdzenia monitoringu sieci", rows: rows, rowLabel: (r) => r.name, emptyText: "Monitoring nie zgłosił żadnych sprawdzeń.", defaultSort: "mwynik",
      columns: [
        { id: "mnazwa", label: "Sprawdzenie", priority: 1, main: true, sortable: true, value: (r) => r.name, render: (r) => h("span", { klasa: "table-nazwa-wiersza" }, r.name) },
        { id: "mwynik", label: "Wynik", priority: 1, sortable: true, value: (r) => r.rank, render: (r) => plakietka(r.m[0], r.m[1], OPISY.stany.sprawdzenie[String(r.c.stan).toLowerCase()] || OPISY.stany.sprawdzenie.inny) },
        { id: "mszczegoly", label: "Szczegóły", priority: 2, value: (r) => r.c.szczegoly, render: (r) => r.c.szczegoly || "—" },
      ],
    }));
}

export function trescSieciWidok(ctx) {
  const net = siecSerwera(ctx.st);
  if (!net) return { statystyki: [], tresc: [komunikat("uwaga", "Nie udało się odczytać: " + tekstLub(ctx.st.siec && ctx.st.siec.powod, "brak danych o sieci").replace(/\.$/, "") + ".")] };
  const pr = progi();
  const interfaces = tablica(net.interfejsy).filter((i) => i && typeof i === "object");
  const rows = interfaces.map(netRow);
  const key = areaKey(ctx, "siec");
  const resource = areaResource(ctx, rows, null);
  const wg = net.wireguard && typeof net.wireguard === "object" ? net.wireguard : {};
  const peers = tablica(wg.peery).filter((p) => p && typeof p === "object");
  const connected = peers.filter((p) => { const t = ms(p.ostatnie_uzgodnienie); return t !== null && (stopien((odniesienie() - t) / 1000, pr.wg_uzgodnienie_s) || "ok") === "ok"; }).length;
  const neighbours = tablica(net.sasiedzi).filter((n) => n && typeof n === "object");
  const lead = neighbours.length ? netNeighbour(neighbours) : null;
  const down = interfaces.filter((i) => i.stan !== "dziala").length;
  const columns = [
    { id: "polaczenie", label: "Połączenie", priority: 1, sortable: true, main: true, value: (r) => r.name, render: (r) => h("span", { klasa: "table-nazwa-wiersza mono table-mono" }, r.name) },
    { id: "stan", label: "Stan", priority: 1, sortable: true, value: (r) => r.rank, render: (r) => plakietka(r.level, r.text, OPISY.stany.interfejs[r.i.stan] || null) },
    { id: "rola", label: "Rola", priority: 2, sortable: true, value: (r) => r.role, render: (r) => h("span", { opis: OPISY.stany.rolaInterfejsu[r.i.rola] || OPISY.stany.rolaInterfejsu.inne }, ETYKIETY_ROLI[r.i.rola] || String(r.i.rola)) },
    { id: "adresy", label: "Adresy", priority: 3, value: (r) => (r.i.adresy || []).join(","), render: (r) => (tablica(r.i.adresy).length ? h("span", { klasa: "mono table-mono" }, tablica(r.i.adresy).join(", ")) : h("span", { klasa: "brak" }, "brak adresu")) },
    { id: "mtu", label: "MTU", priority: 4, numeric: true, sortable: true, value: (r) => r.i.mtu, render: (r) => (Number.isFinite(r.i.mtu) ? String(r.i.mtu) : "—") },
  ];
  const dimensions = [
    { id: "stan", label: "Stan", value: (r) => areaToken(r.text), options: areaStateOptions(rows, (r) => r.level, (r) => r.text) },
    { id: "rola", label: "Rola", value: (r) => areaToken(r.i.rola), options: areaOptions(rows, (r) => r.i.rola || "inne", (v) => ETYKIETY_ROLI[v] || String(v)) },
  ];
  const list = () => areaList({
    key, ctx, items: rows, label: "Połączenia sieciowe serwera", defaultSort: "stan", columns, dimensions, emptyText: "Brak danych o połączeniach sieciowych.", step: 20, select: false,
    order: (a, b) => a.rank - b.rank || a.role - b.role || String(a.name).localeCompare(String(b.name)), text: (r) => r.name + " " + (ETYKIETY_ROLI[r.i.rola] || "") + " " + tablica(r.i.adresy).join(" "),
    rowLabel: (r) => r.name, expand: areaExpand("szczegóły połączenia", (r) => netDetails(ctx, r), 160),
  });
  const mon = net.monitoring_sieci;
  const headline = [lead ? netNeighbourName(neighbours, lead) + (lead.osiagalny ? " odpowiada" : " nie odpowiada") : null, lead ? "droga: " + (NET_ROUTE_SHORT[lead.droga] || lead.droga) : null, down ? netDownText(down) : null].filter(Boolean).join(" · ");
  return {
    statystyki: [],
    tresc: [
      areaSummary("siec", [
        { id: "sasiad", label: lead ? netNeighbourName(neighbours, lead) : "Drugi serwer", value: lead ? (lead.osiagalny ? "Odpowiada" : "Nie odpowiada") : "—", hint: OPISY.kolumny.sasiedzi.stan, state: lead && !lead.osiagalny ? { level: "krytyczne", text: "Brak łączności" } : null },
        { id: "droga", label: "Droga", value: lead ? (DROGI[lead.droga] || String(lead.droga)) : "—", hint: OPISY.kolumny.sasiedzi.droga },
        { id: "opoznienie", label: "Opóźnienie", value: lead && Number.isFinite(lead.opoznienie_ms) ? liczba(lead.opoznienie_ms, 1) + " ms" : null, hint: OPISY.kolumny.sasiedzi.opoznienie },
        { id: "tunel", label: "Urządzenia w tunelu", value: wg.jest ? connected + " z " + peers.length : "tunel nie działa", hint: OPISY.kolumny.peery.uzgodnienie },
        { id: "wylaczone", label: "Połączenia wyłączone", value: down, hint: OPISY.kolumny.interfejsy.stan, state: down ? { level: "uwaga", text: "Do sprawdzenia" } : null },
      ], "Stan sieci", headline),
      areaSection({ key: "siec", title: "Połączenia sieciowe", subtitle: OPISY.sekcje.siec }, resource, { what: "połączenia sieciowe", emptyWhat: "połączeń sieciowych", height: 160 }, list),
      h("p", { klasa: "przyciszone", klucz: "siec|zarzadzanie" }, "Karty i połączenia ustawia system, a nie ta strona. Ruchem do nich i z nich zarządzasz w zaporze: ", linkStrzalka("reguły zapory tego serwera", adresObszaru(ctx.nazwa, "zapora"), "siec|link-zapora")),
      section({ key: "siec-sasiedzi", title: neighbours.length > 1 ? "Pozostałe serwery" : "Drugi serwer" }, netNeighboursTable(ctx, neighbours)),
      section({
        key: "siec-tunel", title: "Tunel danaco-vrack", subtitle: OPISY.stany.rolaInterfejsu.wireguard,
        actions: przyciskAkcji({
          klucz: "siec|tunel|restart", tekst: "Uruchom tunel ponownie", maly: true, wariant: "przycisk-obrys", dostepna: !ctx.blokada && wg.jest === true, powodBlokady: ctx.blokada || "Tunel danaco-vrack nie jest uruchomiony na tym serwerze.",
          opis: OPISY.przyciski.dostepTunel, etykietaDostepna: "Uruchom tunel ponownie na serwerze " + ctx.nazwa, dziala: () => otworzOknoAkcji(kontekstDostepu("uruchom-ponownie-tunel", ctx.nazwa)),
        }),
      }, wg.jest ? netPeersTable(ctx, peers) : pustyKomunikat("Tunel danaco-vrack nie jest jeszcze uruchomiony na tym serwerze. Do tego czasu strona i serwery łączą się zapasową drogą przez SSH.", "info")),
      mon && typeof mon === "object" && Array.isArray(mon.sprawdzenia) ? netMonitoringSection(ctx, mon) : null,
    ],
  };
}

function netDownText(n) {
  return n + (n === 1 ? " połączenie wyłączone" : " połączeń wyłączonych");
}
