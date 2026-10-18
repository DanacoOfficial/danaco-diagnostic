import {
  bajty,
  dataGodzina,
  godzina,
  liczba,
  ms,
  odniesienie,
  pobierz,
  tablica,
  tekstLub,
  wiek,
  wiekOd,
} from "../../wspolne/formatowanie.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { linkWiersza, tabela } from "../tabela/tabela.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresObszaru, adresSerwera } from "../../wspolne/trasy.js";
import { progi, stopien } from "../../wspolne/oceny.js";
import { plakietka, plakietkaOceny } from "../plakietka/plakietka.js";
import { tabelaStopniowa } from "../lista-stopniowa/lista-stopniowa.js";
import { blok } from "../blok/blok.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { ETYKIETY_OCENY_OBSZARU } from "../../wspolne/dla-obszarow.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { kontekstDostepu } from "../dostep/dostep.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";

/* ---------- Sieć ---------- */
const ETYKIETY_ROLI = { publiczny: "Internet", vrack: "Sieć vRack OVH", wireguard: "Tunel danaco-vrack", kontenery: "Kontenery", inne: "Inne" };

const PORZADEK_ROLI = { publiczny: 0, vrack: 1, wireguard: 2, inne: 3, kontenery: 4 };

const STAN_INTERFEJSU = { dziala: ["ok", "Działa"], wylaczony: ["uwaga", "Wyłączony"], brak: ["krytyczne", "Nie istnieje"] };

const DROGI = { wireguard: "Tunel danaco-vrack", ssh: "SSH (zapasowa)", brak: "Brak połączenia" };

// Kafelek statystyki jest wąski: krótka wartość, nazwa tunelu w wierszu pod nią.
const DROGI_KROTKO = { wireguard: "Tunel", ssh: "SSH", brak: "Brak" };

const KONTEKST_DROGI = { wireguard: "danaco-vrack", ssh: "zapasowa droga", brak: "brak połączenia" };

function siecSerwera(st) {
  const s0 = st.siec;
  return s0 && typeof s0 === "object" && s0.dostepne !== false ? s0 : null;
}

/* Serwer pokazywany w skrócie: pierwszy, który nie odpowiada, a gdy odpowiadają wszystkie — pierwszy z listy. Nazwa pojawia się przy więcej niż jednym sąsiedzie. */
function sasiadWiodacy(sasiedzi) {
  return sasiedzi.find((n) => !n.osiagalny) || sasiedzi[0];
}

function nazwaSasiada(sasiedzi, n) {
  return sasiedzi.length > 1 && typeof n.serwer === "string" ? "Serwer " + n.serwer : "Drugi serwer";
}

export function ocenaObszaruSiec(ctx) {
  const siec = siecSerwera(ctx.st);
  if (!siec) return { poziom: "uwaga", fakt: "Brak danych o sieci" };
  const sasiedzi = tablica(siec.sasiedzi).filter((n) => n && typeof n === "object");
  const brakuje = sasiedzi.filter((n) => !n.osiagalny).length;
  const wazne = tablica(siec.interfejsy).filter((i) => i && ["publiczny", "vrack", "wireguard"].includes(i.rola) && i.stan !== "dziala").length;
  const n0 = sasiadWiodacy(sasiedzi);
  const poziom = brakuje ? "krytyczne" : (wazne ? "uwaga" : "ok");
  return {
    poziom,
    fakt: n0 ? (n0.osiagalny ? nazwaSasiada(sasiedzi, n0) + " odpowiada " + (n0.droga === "wireguard" ? "przez tunel" : "przez SSH") + (Number.isFinite(n0.opoznienie_ms) ? " (" + liczba(n0.opoznienie_ms, 1) + " ms)" : "") : nazwaSasiada(sasiedzi, n0) + " nie odpowiada") : "Brak danych o sąsiednim serwerze",
    znacznik: poziom === "ok" ? null : { tekst: "!", poziom, etykieta: ETYKIETY_OCENY_OBSZARU[poziom] },
  };
}

export function trescSiec(ctx) {
  const siec = siecSerwera(ctx.st);
  if (!siec) return { statystyki: [], tresc: [komunikat("uwaga", "Nie udało się odczytać: " + tekstLub(pobierz(ctx.st, "siec", "powod"), "brak danych o sieci").replace(/\.$/, "") + ".")] };
  const pr = progi();
  const interfejsy = tablica(siec.interfejsy).filter((i) => i && typeof i === "object").slice().sort((a, b) => (PORZADEK_ROLI[a.rola] === undefined ? 5 : PORZADEK_ROLI[a.rola]) - (PORZADEK_ROLI[b.rola] === undefined ? 5 : PORZADEK_ROLI[b.rola]) || String(a.nazwa).localeCompare(String(b.nazwa)));
  const wierszeInt = interfejsy.map((i) => {
    const m = STAN_INTERFEJSU[i.stan] || ["neutralna", String(i.stan)];
    const wazny = ["publiczny", "vrack", "wireguard"].includes(i.rola);
    return {
      klucz: String(i.nazwa), klasa: i.stan !== "dziala" && wazny ? "tabela-problem" : null,
      komorki: {
        nazwa: { tresc: h("span", { klasa: "tabela-nazwa-wiersza mono tabela-mono" }, tekstLub(i.nazwa, "—")) },
        rola: { tresc: ETYKIETY_ROLI[i.rola] || String(i.rola), opis: OPISY.stany.rolaInterfejsu[i.rola] || OPISY.stany.rolaInterfejsu.inne },
        stan: { tresc: plakietka(m[0], m[1], OPISY.stany.interfejs[i.stan] || null) },
        adresy: tablica(i.adresy).length ? { tresc: h("span", { klasa: "mono tabela-mono" }, tablica(i.adresy).join(", ")) } : h("span", { klasa: "brak" }, "brak adresu"),
        mtu: Number.isFinite(i.mtu) ? String(i.mtu) : null,
      },
    };
  });
  const wg = siec.wireguard && typeof siec.wireguard === "object" ? siec.wireguard : {};
  const peery = tablica(wg.peery).filter((p) => p && typeof p === "object");
  const polaczone = peery.filter((p) => { const t = ms(p.ostatnie_uzgodnienie); return t !== null && (stopien((odniesienie() - t) / 1000, pr.wg_uzgodnienie_s) || "ok") === "ok"; }).length;
  const wierszePeerow = peery.map((p, idx) => {
    const t = ms(p.ostatnie_uzgodnienie);
    const wiekS = t === null ? null : (odniesienie() - t) / 1000;
    const poziom = wiekS === null ? "krytyczne" : (stopien(wiekS, pr.wg_uzgodnienie_s) || "ok");
    return {
      klucz: (p.nazwa || "urzadzenie") + ":" + idx,
      komorki: {
        nazwa: { tresc: h("span", { klasa: "tabela-nazwa-wiersza" }, tekstLub(p.nazwa, "nieznane urządzenie")) },
        adres: { tresc: h("span", { klasa: "mono tabela-mono" }, tekstLub(p.adres, "—")) },
        uzgodnienie: { tresc: [wiekS === null ? "nigdy" : wiek(wiekS) + " temu", poziom === "ok" ? null : [" ", plakietkaOceny(poziom)]], opis: t === null ? "Urządzenie jeszcze nigdy nie potwierdziło łączności." : "Ostatnie potwierdzenie łączności: " + dataGodzina(p.ostatnie_uzgodnienie) + "." },
        odebrano: bajty(p.odebrano_b),
        wyslano: bajty(p.wyslano_b),
      },
    };
  });
  const sasiedzi = tablica(siec.sasiedzi).filter((n) => n && typeof n === "object");
  const wierszeSasiadow = sasiedzi.map((n) => ({
    klucz: String(n.serwer), klasa: n.osiagalny ? null : "tabela-blad",
    komorki: {
      serwer: { tresc: typeof n.serwer === "string" ? linkWiersza(n.serwer, adresSerwera(n.serwer)) : "—" },
      droga: { tresc: DROGI[n.droga] || String(n.droga), opis: OPISY.stany.droga[n.droga] || null },
      stan: { tresc: n.osiagalny ? plakietka("ok", "Odpowiada", "Drugi serwer odpowiada na zapytania.") : plakietka("krytyczne", "Nie odpowiada", tekstLub(n.powod, "Drugi serwer nie odpowiada.")) },
      opoznienie: Number.isFinite(n.opoznienie_ms) ? liczba(n.opoznienie_ms, 1) + " ms" : null,
      kontakt: { tresc: wiekOd(n.ostatni_kontakt) ? wiekOd(n.ostatni_kontakt) + " temu" : null, opis: n.ostatni_kontakt ? "Ostatni udany kontakt: " + dataGodzina(n.ostatni_kontakt) + "." : null },
    },
  }));
  const n0 = sasiadWiodacy(sasiedzi);
  const blokSasiadow = blok({ klucz: "sasiedzi", tytul: sasiedzi.length > 1 ? "Pozostałe serwery" : "Drugi serwer", klasaTytulu: "k-tytul-karty" },
    tabela({
      id: "tabela-sasiedzi", rejestr: "sasiedzi", etykieta: "Łączność z pozostałymi serwerami",
      kolumny: [{ id: "serwer", naglowek: "Serwer", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "droga", naglowek: "Droga", priorytet: 2 }, { id: "opoznienie", naglowek: "Opóźnienie", liczba: true, priorytet: 2 }, { id: "kontakt", naglowek: "Ostatni kontakt", priorytet: 3 }],
      wiersze: wierszeSasiadow, pusty: "Ten serwer nie łączy się z innymi serwerami.",
    }));
  const blokWg = blok({ klucz: "tunel", tytul: "Tunel danaco-vrack", klasaTytulu: "k-tytul-karty", opis: OPISY.stany.rolaInterfejsu.wireguard },
    wg.jest
      ? tabela({
        id: "tabela-peery", rejestr: "peery", etykieta: "Urządzenia połączone tunelem danaco-vrack",
        kolumny: [{ id: "nazwa", naglowek: "Urządzenie", glowna: true }, { id: "uzgodnienie", naglowek: "Ostatnia łączność" }, { id: "adres", naglowek: "Adres", priorytet: 2 }, { id: "odebrano", naglowek: "Odebrano", liczba: true, priorytet: 3 }, { id: "wyslano", naglowek: "Wysłano", liczba: true, priorytet: 3 }],
        wiersze: wierszePeerow, pusty: "Tunel nie ma jeszcze żadnych połączonych urządzeń.",
      })
      : pustyKomunikat("Tunel danaco-vrack nie jest jeszcze uruchomiony na tym serwerze. Do tego czasu strona i serwery łączą się zapasową drogą przez SSH.", "info"),
    /* Zarządzanie tunelem: ta sama podpisana akcja co w obszarze Dostęp (okno ze skutkiem i przyciskiem, bez blokady). */
    h("div", { klasa: "dostep-przyciski", klucz: "siec|tunel|przyciski" }, przyciskAkcji({
      klucz: "siec|tunel|restart", tekst: "Uruchom tunel ponownie", maly: false, wariant: "przycisk-obrys",
      dostepna: !ctx.blokada && wg.jest === true, powodBlokady: ctx.blokada || "Tunel danaco-vrack nie jest uruchomiony na tym serwerze.", opis: OPISY.przyciski.dostepTunel,
      etykietaDostepna: "Uruchom tunel ponownie na serwerze " + ctx.nazwa,
      dziala: () => otworzOknoAkcji(kontekstDostepu("uruchom-ponownie-tunel", ctx.nazwa)),
    })));
  let blokMonitoringu = null;
  const mon = siec.monitoring_sieci;
  if (mon && typeof mon === "object" && Array.isArray(mon.sprawdzenia)) {
    const STAN_SPRAWDZENIA = (st0) => ({ ok: ["ok", "W porządku"], uwaga: ["uwaga", "Uwaga"], blad: ["krytyczne", "Błąd"] }[String(st0).toLowerCase()] || ["neutralna", String(st0)]);
    blokMonitoringu = blok({ klucz: "monitoring", tytul: "Monitoring sieci", klasaTytulu: "k-tytul-karty", podtytul: mon.wygenerowano ? "Stan z " + godzina(mon.wygenerowano) + "." : null, opis: "Wyniki sprawdzeń wykonywanych przez monitoring sieci prywatnej." },
      tabela({
        id: "tabela-monitoring", rejestr: "monitoring", etykieta: "Sprawdzenia monitoringu sieci",
        kolumny: [{ id: "nazwa", naglowek: "Sprawdzenie", glowna: true }, { id: "stan", naglowek: "Wynik" }, { id: "szczegoly", naglowek: "Szczegóły", priorytet: 2 }],
        wiersze: mon.sprawdzenia.filter((c) => c && typeof c === "object").map((c, i) => {
          const m = STAN_SPRAWDZENIA(c.stan);
          return { klucz: String(c.nazwa || i), komorki: { nazwa: { tresc: h("span", { klasa: "tabela-nazwa-wiersza" }, tekstLub(c.nazwa, "—")) }, stan: { tresc: plakietka(m[0], m[1], OPISY.stany.sprawdzenie[String(c.stan).toLowerCase()] || OPISY.stany.sprawdzenie.inny) }, szczegoly: c.szczegoly } };
        }),
        pusty: "Monitoring nie zgłosił żadnych sprawdzeń.",
      }));
  }
  return {
    statystyki: [
      { etykieta: n0 ? nazwaSasiada(sasiedzi, n0) : "Drugi serwer", wartosc: n0 ? (n0.osiagalny ? "Odpowiada" : "Nie odpowiada") : "—", slowna: true, plakietka: n0 && !n0.osiagalny ? plakietka("krytyczne", "Brak łączności") : null, opis: OPISY.kolumny.sasiedzi.stan },
      { etykieta: "Droga", wartosc: n0 ? (DROGI_KROTKO[n0.droga] || String(n0.droga)) : "—", slowna: true, kontekst: n0 ? KONTEKST_DROGI[n0.droga] || null : null, opis: OPISY.kolumny.sasiedzi.droga },
      { etykieta: "Opóźnienie", wartosc: n0 ? liczba(n0.opoznienie_ms, 1) : null, jednostka: n0 && Number.isFinite(n0.opoznienie_ms) ? "ms" : null, opis: OPISY.kolumny.sasiedzi.opoznienie },
      { etykieta: "Urządzenia w tunelu", wartosc: wg.jest ? String(polaczone) : "—", kontekst: wg.jest ? "połączone z " + peery.length : "tunel nie działa", opis: OPISY.kolumny.peery.uzgodnienie },
      { etykieta: "Połączenia wyłączone", wartosc: String(interfejsy.filter((i) => i.stan !== "dziala").length), opis: OPISY.kolumny.interfejsy.stan },
    ],
    tresc: [
      h("div", { klasa: "dwie-kolumny", klucz: "siec-kolumny" }, blokSasiadow, blokWg),
      blok({ klucz: "interfejsy", tytul: "Połączenia sieciowe", klasaTytulu: "k-tytul-karty", opis: OPISY.sekcje.siec },
        h("div", { klucz: "lista|tabela-interfejsy", "data-lista": "tabela-interfejsy" }, tabelaStopniowa({
          id: "tabela-interfejsy", rejestr: "interfejsy", etykieta: "Połączenia sieciowe serwera", start: 6, krok: 20,
          kolumny: [{ id: "nazwa", naglowek: "Połączenie", glowna: true }, { id: "rola", naglowek: "Rola" }, { id: "stan", naglowek: "Stan" }, { id: "adresy", naglowek: "Adresy", priorytet: 2 }, { id: "mtu", naglowek: "Maks. pakiet (MTU)", liczba: true, priorytet: 4 }],
          wiersze: wierszeInt, pusty: "Brak danych o połączeniach sieciowych.",
        })),
        /* Połączeniami sieciowymi zarządza system, nie ta strona; ruchem do nich zarządza zapora. */
        h("p", { klasa: "k-maly", klucz: "siec|zarzadzanie" }, "Karty i połączenia ustawia system, a nie ta strona. Ruchem do nich i z nich zarządzasz w zaporze: ", linkStrzalka("reguły zapory tego serwera", adresObszaru(ctx.nazwa, "zapora"), "siec|link-zapora"))),
      blokMonitoringu,
    ],
  };
}
