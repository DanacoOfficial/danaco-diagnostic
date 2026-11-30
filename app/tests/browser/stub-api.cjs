// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Serwer próbny API usługi diagnostyki dla testów strony w przeglądarce: odpowiedzi w formacie kontraktu.
// Scenariusz kolejnych odpowiedzi ustawia test przez POST /_scenariusz, a zwracany stan przez POST /_stan.
// Uruchomienie: node stub-api.cjs <port|fd:N> <plik-stanu.json>; „fd:N” to gniazdo nasłuchujące otwarte już przez test
// (port zajęty od początku do końca testu, więc równoległy przebieg nie może go przejąć).
const http = require("http");
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");
const asystentStub = require("./stub-assistant.cjs");
const terminalStub = require("./stub-terminal.cjs");
const gitStub = require("./stub-git.cjs");
const sesjeStub = require("./stub-sessions.cjs");
const utrzymanieStub = require("./stub-trash-backups-updates.cjs");
const maszynyStub = require("./stub-vms.cjs");
const obszaryStub = require("./stub-areas.cjs");
const configStub = require("./stub-config.cjs");
const platformsStub = require("./stub-platforms.cjs");
const przywracanieStub = require("./stub-backup-restore.cjs");
const narzedziaStub = require("./stub-tools.cjs");
const naprawyStub = require("./stub-repairs.cjs");
const printerMock = require("./printer_mock.cjs");
const projectsMock = require("./projects_mock.cjs");
const connectivityStub = require("./stub-connectivity.cjs");
const scannerMock = require("./scanner_mock.cjs");
const logowaniaStub = require("./stub-login-history.cjs");
const sessionsMock = require("./sessions_mock.cjs");
const edytorStub = require("./stub-file-editor.cjs");
const previewBrowserMock = require("./preview_browser_mock.cjs");
const salesMock = require("./sales_mock.cjs");
const cloudMock = require("./cloud_mock.cjs");

const nasluch = process.argv[2];
let stan = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
// Szczegóły stron (szereg czasów odpowiedzi i przerwy) leżą obok pliku stanu: identyfikator celu → serwer sprawdzający → lista dróg.
const szczegolyStron = JSON.parse(fs.readFileSync(path.join(path.dirname(process.argv[3]), "szczegoly-stron.json"), "utf8"));
let scenariusz = { przygotuj: "ok", wykonaj: "ok", stan: "ok", sesja: "ok", wygasa_s: 120, dostep: "roznice" };
let licznik = { przygotuj: 0, wykonaj: 0, stan: 0, szczegoly: 0, dziennik: 0, zaloguj: 0, wyloguj: 0, aktywnosc: 0, autoryzacja: null, ostatnieWykonanie: null, odwiedziny: [] };
let numerTokenu = 0;
// Dostęp: gotowe odpowiedzi „sprawdź dostęp” (wariant wybiera scenariusz.dostep), zapisane z prawdziwego kodu i pilnowane przez test Pythona.
const DOSTEP_PROBNY = JSON.parse(fs.readFileSync(path.join(__dirname, "sample-access.json"), "utf8"));
const AKCJE_DOSTEPU = ["zapamietaj-wzorzec-dostepu", "przywroc-dostep", "przywroc-klucze-ssh", "uruchom-ponownie-tunel", "usun-obcy-klucz"];
const akcjeTokenow = {};
const celeTokenow = {};
const kolejkiTokenow = {};
// Porządek procesów: odpowiedź trasy /api/procesy/porzadek zapisana przez test obok stanu (porzadek.json), z kształtem z kodu usługi.
const PLIK_PORZADKU = path.join(path.dirname(process.argv[3]), "porzadek.json");
const porzadekProbny = fs.existsSync(PLIK_PORZADKU) ? JSON.parse(fs.readFileSync(PLIK_PORZADKU, "utf8")) : null;
// Historia czynności: odpowiedzi trasy /api/activity-log zapisane przez test obok stanu (activity-log.json) z prawdziwego kodu usługi; kluczem jest zapytanie
// jako posortowany obiekt JSON (ten sam zapis ma test Pythona). Zapytanie bez zapisanej odpowiedzi kończy się błędem 400, który ujawnia test.
const PLIK_HISTORII_CZYNNOSCI = path.join(path.dirname(process.argv[3]), "activity-log.json");
const historiaCzynnosciProbna = fs.existsSync(PLIK_HISTORII_CZYNNOSCI) ? JSON.parse(fs.readFileSync(PLIK_HISTORII_CZYNNOSCI, "utf8")) : {};
function odpowiedzHistoriiCzynnosci(zapytanie, wariant) {
  const pola = Object.fromEntries([...new URLSearchParams(zapytanie)].sort(([a], [b]) => (a < b ? -1 : 1)));
  const odpowiedz = wariant === "pusty" ? historiaCzynnosciProbna.pusty : historiaCzynnosciProbna[JSON.stringify(pola)];
  return odpowiedz ? [200, Object.assign({ ok: true }, odpowiedz)] : [400, { ok: false, kod: "dane-niepoprawne", komunikat: "Brak zapisanej odpowiedzi próbnej dla: " + JSON.stringify(pola) }];
}
// Dodawanie serwera: każde odpytanie przesuwa etap; scenariusz.dodawanie "ok" kończy sukcesem, "brak-dostepu" błędem SSH.
let dodawanie = null;
const ETAPY_DODAWANIA = ["dostep", "instalacja", "polaczenie"];
// Eksplorator plików: mały system plików w pamięci (katalog → wpisy, plik → treść).
function nowePliki() {
  return {
    "/": ["etc", "danaco-nexus", "srv"], "/etc": ["caddy", "hosts", "obraz.bin", "logo.png"], "/etc/caddy": ["Caddyfile"], "/danaco-nexus": [],
    "/srv": ["dane"], "/srv/dane": ["projekt", "notatki.txt", "skrot"], "/srv/dane/projekt": ["glowny.txt", "wspolny"], "/srv/dane/projekt/wspolny": ["a.txt"],
    pliki: { "/etc/hosts": "127.0.0.1 localhost\n", "/etc/caddy/Caddyfile": "import witryny/*\n", "/etc/obraz.bin": null, "/etc/logo.png": null,
      "/srv/dane/notatki.txt": "n\n", "/srv/dane/projekt/glowny.txt": "g\n", "/srv/dane/projekt/wspolny/a.txt": "a\n" },
    uprawnienia: {}, tokenyUprawnien: {}, dowiazania: { "/srv/dane/skrot": "/etc" }, historia: [],
  };
}
let pliki = nowePliki();
// Kosz: kilka wpisów różnego rodzaju (plik, katalog, wpis o terminie tuż-tuż, wpis kolidujący z istniejącym plikiem).
function noweWpisyKosza() {
  const iso = (godziny) => new Date(Date.now() + godziny * 3600000).toISOString().replace(/\.\d+Z$/, "Z");
  const wpis = (znacznik, katalog, nazwa, typ, rozmiar, usunieto, wygasa) => ({
    sciezka: `/danaco-nexus/danaco-trash${katalog}/${znacznik}_${nazwa}`, nazwa, katalog_zrodlowy: katalog, zrodlo: `${katalog}/${nazwa}`, typ, rozmiar, usunieto: iso(usunieto), wygasa: iso(wygasa),
  });
  return [
    wpis("2026-10-07T10-00-00-11-22", "/etc/caddy", "Caddyfile", "plik", 4096, -3, 9),
    wpis("2026-10-07T07-30-00-12-23", "/danaco-nexus/danaco-projects/x", "stary-projekt", "katalog", null, -5, 7),
    wpis("2026-10-06T21-00-00-13-24", "/danaco-nexus/danaco-projects/x", "raport.txt", "plik", 8192, -22, 2),
    wpis("2026-10-06T09-00-00-14-25", "/srv/dane", "dziennik-tygodnia.log", "plik", 120000, -34, 11),
  ];
}
let wpisyKosza = noweWpisyKosza();
const rozmiaryKatalogowKosza = { "/danaco-nexus/danaco-trash/danaco-nexus/danaco-projects/x/2026-10-07T07-30-00-12-23_stary-projekt": 1048576 };
pliki["/danaco-nexus/danaco-trash/danaco-nexus/danaco-projects/x/2026-10-07T07-30-00-12-23_stary-projekt"] = ["a.txt"];
pliki.pliki["/danaco-nexus/danaco-trash/danaco-nexus/danaco-projects/x/2026-10-07T07-30-00-12-23_stary-projekt/a.txt"] = "z kosza\n";
function noweStareKatalogi() {
  pliki["/danaco-nexus/danaco-projects"] = ["x"];
  pliki["/danaco-nexus/danaco-projects/x"] = ["raport.txt"];
  pliki.pliki["/danaco-nexus/danaco-projects/x/raport.txt"] = "obecny\n";
  pliki["/danaco-nexus"] = ["danaco-projects"];
}
noweStareKatalogi();
// Restore points kopii: zamontowany restore point to katalog w pamięci z jednym woluminem (md5) i odpowiednikami plików „żywego” serwera.
const KORZEN_KOPII = "/danaco-nexus/danaco-projects/danaco-diagnostic/environments/production/data/backup-points/montaz";
const PLIKI_KOPII = {
  "/etc/hosts": "127.0.0.1 localhost\n10.0.0.5 stary-host\n", "/etc/fstab": "UUID=abc / ext4 defaults 0 1\n", "/etc/caddy/Caddyfile": "import witryny/*\n", "/etc/obraz.bin": null,
  "/srv/dane/notatki.txt": "n\nstara linia\n", "/srv/dane/zgubiony.txt": "odzyskany\n", "/srv/dane/program.sh": "#!/bin/sh\n", "/srv/dane/projekt/glowny.txt": "g z kopii\n",
};
let zamontowanaKopia = null;
const wKopii = (s) => s === KORZEN_KOPII || s.startsWith(KORZEN_KOPII + "/");
const punktKopii = (id) => ((stan.serwery && stan.serwery["danaco-nexus"] && stan.serwery["danaco-nexus"].kopie.punkty) || []).find((p) => p.id === id);
function opisKopii() {
  return Object.assign({ katalog: KORZEN_KOPII, bezczynnosc_s: 900 }, zamontowanaKopia);
}
function widokZamontowanejKopii() {
  return zamontowanaKopia ? Object.assign(opisKopii(), { zamontowano: new Date().toISOString(), ostatnia_czynnosc: new Date().toISOString(), odmontowanie_za_s: 900, woluminy: ["md5"] }) : null;
}
function zamontujKopie(punkt) {
  zamontowanaKopia = { id: punkt.id, utworzono: punkt.utworzono, rodzaj: punkt.rodzaj, zadanie: punkt.zadanie };
  pliki[KORZEN_KOPII] = ["md5"];
  pliki[KORZEN_KOPII + "/md5"] = [];
  for (const [zywa, tresc] of Object.entries(PLIKI_KOPII)) {
    const s = KORZEN_KOPII + "/md5" + zywa;
    let katalog = rodzicSciezki(s);
    let nazwa = nazwaSciezki(s);
    pliki.pliki[s] = tresc;
    while (katalog.length >= (KORZEN_KOPII + "/md5").length) {
      pliki[katalog] = pliki[katalog] || [];
      if (!pliki[katalog].includes(nazwa)) pliki[katalog].push(nazwa);
      nazwa = nazwaSciezki(katalog);
      katalog = rodzicSciezki(katalog);
      if (katalog.length < (KORZEN_KOPII + "/md5").length) break;
    }
  }
}
function odmontujKopie() {
  for (const k of Object.keys(pliki)) if (k !== "pliki" && wKopii(k)) delete pliki[k];
  for (const k of Object.keys(pliki.pliki)) if (wKopii(k)) delete pliki.pliki[k];
  zamontowanaKopia = null;
}
function oznaczKopie(s, tresc) {
  return wKopii(s) && zamontowanaKopia ? Object.assign(tresc, { kopia: opisKopii() }) : tresc;
}
function odmowaKopii(zadanie, wynik, s) {
  if (!wKopii(s) || zamontowanaKopia) return false;
  odpowiedz(zadanie, wynik, 409, { ok: false, kod: "punkt-niezamontowany", komunikat: "Ten punkt kopii nie jest już zamontowany (odmontowano go po bezczynności). Zamontuj go ponownie." });
  return true;
}
function planKopii(cialo) {
  const s = cialo.sciezka;
  if (!zamontowanaKopia) return [409, { ok: false, kod: "punkt-niezamontowany", komunikat: "Ten punkt kopii nie jest już zamontowany (odmontowano go po bezczynności). Zamontuj go ponownie." }];
  if (!wKopii(s)) return [403, { ok: false, kod: "poza-punktem", komunikat: "Przywrócić można tylko wpis z zamontowanego punktu kopii." }];
  const czesci = s.slice(KORZEN_KOPII.length + 1).split("/");
  if (czesci.length < 2) return [400, { ok: false, kod: "caly-wolumin", komunikat: "Całego woluminu nie da się przywrócić ze strony. Wybierz plik albo katalog w środku." }];
  const zywa = "/" + czesci.slice(1).join("/");
  const katalog = cialo.katalog || rodzicSciezki(zywa);
  const nazwa = cialo.nazwa || nazwaSciezki(s);
  const cel = polaczSciezki(katalog, nazwa);
  const katalogowy = Array.isArray(pliki[s]);
  const istnieje = cel in pliki.pliki || Array.isArray(pliki[cel]);
  const zmieniono = "2026-10-06T20:00:00Z";
  const plan = {
    ok: true, nazwa, punkt: { id: zamontowanaKopia.id, utworzono: zamontowanaKopia.utworzono, rodzaj: zamontowanaKopia.rodzaj },
    zrodlo: { sciezka: s, typ: katalogowy ? "katalog" : "plik", rozmiar: katalogowy ? null : (pliki.pliki[s] || "").length, zmieniono },
    proponowany_katalog: scenariusz.kopiaBezMiejsca ? null : rodzicSciezki(zywa), katalog: scenariusz.kopiaBezMiejsca && !cialo.katalog ? null : katalog,
    katalog_istnieje: scenariusz.kopiaBezMiejsca && !cialo.katalog ? null : Array.isArray(pliki[katalog]),
    cel: istnieje ? { sciezka: cel, typ: Array.isArray(pliki[cel]) ? "katalog" : "plik", rozmiar: Array.isArray(pliki[cel]) ? null : (pliki.pliki[cel] || "").length, zmieniono } : { sciezka: cel, typ: null, rozmiar: null, zmieniono: null },
    do_kosza: istnieje ? !cel.startsWith("/etc/caddy/") : null, wpis_krytyczny: istnieje && cel === "/srv/dane/projekt/wspolny", krytyczny: cel === "/etc/fstab" ? "fstab" : null,
    uwagi: s.endsWith("/program.sh") ? ["Bity SUID i SGID tego pliku nie zostaną przywrócone."] : [],
  };
  if (!plan.katalog_istnieje) { plan.cel = null; plan.do_kosza = null; plan.wpis_krytyczny = false; plan.krytyczny = null; }
  return [200, plan];
}
function przywrocZKopii(cialo) {
  const [status, plan] = planKopii(cialo);
  if (status !== 200) return [status, plan];
  if (!plan.katalog_istnieje) return [409, { ok: false, kod: "nie-ma", komunikat: `Nie ma katalogu ${plan.katalog}. Wskaż istniejący katalog.` }];
  const istnieje = plan.cel.typ !== null;
  let cel = plan.cel.sciezka;
  let zastapiono = false;
  if (istnieje) {
    if (cialo.konflikt === "zapytaj" || !cialo.konflikt) return [200, { ok: true, status: "konflikt", sciezka: plan.zrodlo.sciezka, cel, cel_typ: plan.cel.typ, proponowana_nazwa: plan.nazwa.replace(/(\.[^.]+)?$/, " (kopia 2026-10-09 20-00)$1") }];
    if (cialo.konflikt === "nowa-nazwa") cel = polaczSciezki(plan.katalog, plan.nazwa.replace(/(\.[^.]+)?$/, " (kopia 2026-10-09 20-00)$1"));
    else {
      if (!plan.do_kosza) return [409, { ok: false, kod: "bez-kosza", komunikat: `${cel} nie trafiłby do kosza, więc nie zostanie zastąpiony. Przywróć pod inną nazwą.` }];
      wpisyKosza.unshift({ sciezka: `/danaco-nexus/danaco-trash${plan.katalog}/2026-10-09T20-00-00-1-2_${plan.nazwa}`, nazwa: plan.nazwa, katalog_zrodlowy: plan.katalog, zrodlo: cel, typ: plan.cel.typ, rozmiar: plan.cel.rozmiar,
        usunieto: new Date().toISOString(), wygasa: new Date(Date.now() + 86400000).toISOString() });
      zastapiono = true;
    }
  }
  pliki.pliki[cel] = pliki.pliki[plan.zrodlo.sciezka];
  if (!pliki[plan.katalog].includes(nazwaSciezki(cel))) pliki[plan.katalog].push(nazwaSciezki(cel));
  dopiszHistorie([cel], "pliki-punkt-przywroc", { z: plan.zrodlo.sciezka, do: cel, konflikt: cialo.konflikt });
  return [200, Object.assign({ ok: true, status: "przywrocono", sciezka: plan.zrodlo.sciezka, cel, punkt: plan.punkt }, zastapiono ? { zastapiono: true } : {})];
}
function porownajZKopia(cialo) {
  const [status, plan] = planKopii(cialo);
  if (status !== 200) return [status, plan];
  const zrodlo = plan.zrodlo.sciezka;
  const cel = cialo.cel || polaczSciezki(plan.katalog, plan.nazwa);
  if (pliki.pliki[zrodlo] === null || pliki.pliki[cel] === null) return [409, { ok: false, kod: "plik-binarny", komunikat: "To nie jest plik tekstowy. Możesz go pobrać." }];
  const baza = { ok: true, zrodlo, cel, obcieto: false };
  if (typeof pliki.pliki[cel] !== "string") return [200, Object.assign(baza, { cel_istnieje: false, rozni_sie: true, roznica: "", dodano: 0, usunieto: 0 })];
  const stare = pliki.pliki[zrodlo].split("\n").filter((_, i, t) => i < t.length - 1 || t[i] !== "");
  const obecne = pliki.pliki[cel].split("\n").filter((_, i, t) => i < t.length - 1 || t[i] !== "");
  if (stare.join("\n") === obecne.join("\n")) return [200, Object.assign(baza, { cel_istnieje: true, rozni_sie: false, roznica: "", dodano: 0, usunieto: 0 })];
  const usuniete = stare.filter((w) => !obecne.includes(w));
  const dodane = obecne.filter((w) => !stare.includes(w));
  const roznica = ["--- kopia z 8 października 2026, 22:03", "+++ obecny", "@@ -1," + stare.length + " +1," + obecne.length + " @@", ...stare.map((w) => (usuniete.includes(w) ? "-" : " ") + w), ...dodane.map((w) => "+" + w)].join("\n");
  return [200, Object.assign(baza, { cel_istnieje: true, rozni_sie: true, roznica, dodano: dodane.length, usunieto: usuniete.length })];
}
// Powiadomienia push: lista urządzeń w pamięci (identyfikator liczy się jak w usłudze: początek skrótu SHA-256 adresu subskrypcji).
const KLUCZ_PUBLICZNY_PROBNY = "BP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A8";
let urzadzeniaPush = [];
let kluczeUrzadzen = [];
// Pliki aplikacji instalowanej i strona z tego samego adresu, bo service worker działa tylko pod http(s), nie z dysku.
const KATALOG_APLIKACJI = path.join(__dirname, "..", "..", "template", "app");
const PAKIETY_PROBNE = {};
const PLIKI_APLIKACJI = {
  "/manifest.webmanifest": ["manifest.webmanifest", "application/manifest+json; charset=utf-8"],
  "/service-worker.js": ["service-worker.js", "text/javascript; charset=utf-8"],
  "/ikony/ikona-192.png": ["icons/icon-192.png", "image/png"],
  "/ikony/ikona-512.png": ["icons/icon-512.png", "image/png"],
  "/ikony/ikona-maskowalna-512.png": ["icons/icon-maskable-512.png", "image/png"],
  "/ikony/apple-touch-ikona.png": ["icons/apple-touch-icon.png", "image/png"],
  "/ikony/znaczek-96.png": ["icons/badge-96.png", "image/png"],
};
const PAKIET_EDYTORA = path.join(__dirname, "..", "..", "template", "editor", "editor.js");
const PAKIET_TERMINALA = path.join(__dirname, "..", "..", "template", "terminal", "terminal.js");
const LICENCJE_TERMINALA = path.join(__dirname, "..", "..", "template", "terminal", "licenses.txt");
const czasPliku = {};
function wpisPliku(katalog, nazwa) {
  const s = (katalog === "/" ? "" : katalog) + "/" + nazwa;
  if (s in pliki.dowiazania) return { nazwa, typ: "dowiazanie", rozmiar: null, zmieniono: "2026-10-06T20:00:00Z", prawa: "lrwxrwxrwx", wlasciciel: "root", grupa: "root", cel: pliki.dowiazania[s], cel_katalog: Array.isArray(pliki[pliki.dowiazania[s]]) };
  const katalogowy = Array.isArray(pliki[s]);
  return { nazwa, typ: katalogowy ? "katalog" : "plik", rozmiar: katalogowy ? null : (pliki.pliki[s] || "").length, zmieniono: "2026-10-06T20:00:00Z", prawa: katalogowy ? "drwxr-xr-x" : "-rw-r--r--", wlasciciel: "root", grupa: "root" };
}
// Uprawnienia: drzewo /srv to zwykłe miejsce pracy, reszta to „system”: usługa nie odmawia, tylko zwraca ostrzeżenie ze skutkami.
function ostrzezeniaUprawnien(s) {
  return s.startsWith("/srv/") ? [] : [`${s}: to plik systemowy, zmiana właściciela lub praw może uniemożliwić zalogowanie albo uruchomienie usługi.`];
}
function opisUprawnien(s) {
  const katalogowy = Array.isArray(pliki[s]);
  const stan = Object.assign({ wlasciciel: "admin", grupa: "danaco-projekty", oktalnie: katalogowy ? "755" : "644", acl: [] }, pliki.uprawnienia[s]);
  const [w, g, i] = stan.oktalnie.split("").map(Number);
  return { sciezka: s, nazwa: s.slice(s.lastIndexOf("/") + 1), typ: katalogowy ? "katalog" : "plik", wlasciciel: stan.wlasciciel, grupa: stan.grupa, prawa: { wlasciciel: w, grupa: g, inni: i },
    oktalnie: stan.oktalnie, setgid: false, sticky: false, setuid: false, acl: { obsluga: true, wpisy: stan.acl, domyslne: null }, ostrzezenia: ostrzezeniaUprawnien(s) };
}
// Właściwości, operacje na wpisie i historia: te same dane co lista, w kształcie odpowiedzi usługi.
function nazwaSciezki(s) { return s.slice(s.lastIndexOf("/") + 1); }
function rodzicSciezki(s) { return s.slice(0, s.lastIndexOf("/")) || "/"; }
function polaczSciezki(katalog, nazwa) { return (katalog === "/" ? "" : katalog) + "/" + nazwa; }
function dopiszHistorie(sciezki, akcja, szczegoly, wynikAkcji, komunikat) {
  pliki.historia.unshift({ sciezki, czas: new Date().toISOString().replace(/\.\d+Z$/, "Z"), akcja, wynik: wynikAkcji || "ok", zdarzenie: "wykonanie", komunikat: komunikat || null, szczegoly: szczegoly || {} });
}
function opisWlasciwosci(s) {
  const wspolne = { sciezka: s, nazwa: nazwaSciezki(s) || "/", rodzaj_specjalny: null, na_dysku_b: 4096, zmieniono: "2026-10-06T20:00:00Z", dostep: "2026-10-07T08:30:00Z", zmieniono_wezel: "2026-10-06T20:00:01Z",
    wlasciciel: "admin", uid: 1001, grupa: "danaco-projekty", gid: 1001, dowiazania_twarde: 1, wezel: 1234, urzadzenie: "2049", krytyczny: rodzicSciezki(s) === "/" || s === "/etc/caddy", kosz: s.startsWith("/danaco-nexus/danaco-trash/"),
    system_plikow: { typ: "ext4", zrodlo: "/dev/sda1", punkt: "/", calkowity_b: 107374182400, wolne_b: 53687091200 } };
  if (s in pliki.dowiazania) {
    return Object.assign(wspolne, { typ: "dowiazanie", rozmiar_b: pliki.dowiazania[s].length, prawa_tekst: "lrwxrwxrwx", prawa_oktalnie: "0777", cel: pliki.dowiazania[s], cel_istnieje: true, cel_katalog: true,
      cel_sciezka: pliki.dowiazania[s].startsWith("/") ? pliki.dowiazania[s] : polaczSciezki(rodzicSciezki(s), pliki.dowiazania[s]) });
  }
  if (Array.isArray(pliki[s])) {
    const katalogi = pliki[s].filter((n) => Array.isArray(pliki[polaczSciezki(s, n)])).length;
    return Object.assign(wspolne, { typ: "katalog", rozmiar_b: null, prawa_tekst: "drwxr-xr-x", prawa_oktalnie: "0755", zawartosc: { wpisy: pliki[s].length, katalogi, pliki: pliki[s].length - katalogi, inne: 0, obcieto: false } });
  }
  if (pliki.pliki[s] === undefined) return null;
  const tresc = pliki.pliki[s];
  const binarny = tresc === null;
  return Object.assign(wspolne, { typ: "plik", rozmiar_b: binarny ? 6 : tresc.length, prawa_tekst: "-rw-r--r--", prawa_oktalnie: "0644", mime: binarny ? "image/png" : "text/plain",
    rozpoznanie: binarny ? "Obraz PNG" : "Tekst UTF-8", mime_z_nazwy: binarny ? "application/octet-stream" : "text/plain" });
}
function kopiujDrzewo(z, doCelu) {
  if (Array.isArray(pliki[z])) {
    pliki[doCelu] = [];
    for (const n of pliki[z]) { kopiujDrzewo(polaczSciezki(z, n), polaczSciezki(doCelu, n)); pliki[doCelu].push(n); }
  } else pliki.pliki[doCelu] = pliki.pliki[z];
}
function usunBezRodzica(s) {
  if (Array.isArray(pliki[s])) { for (const n of pliki[s]) usunBezRodzica(polaczSciezki(s, n)); delete pliki[s]; } else delete pliki.pliki[s];
}
function usunDrzewo(s) {
  usunBezRodzica(s);
  const rodzic = rodzicSciezki(s);
  if (Array.isArray(pliki[rodzic])) pliki[rodzic] = pliki[rodzic].filter((n) => n !== nazwaSciezki(s));
}
function istniejeWpis(s) { return Array.isArray(pliki[s]) || s in pliki.pliki; }
function proponowanaNazwa(nazwa, slowo) {
  const kropka = nazwa.lastIndexOf(".");
  const dopisek = ` (${slowo} 2026-10-08 12-00)`;
  return kropka > 0 ? nazwa.slice(0, kropka) + dopisek + nazwa.slice(kropka) : nazwa + dopisek;
}
// Przeniesienie, kopiowanie i pakowanie: wynik w kształcie usługi, konflikt nazwy rozwiązywany jak w kodzie (zapytaj, nowa-nazwa, zamien).
// Pakowanie zaznaczonych (parametr nazwy): wpisy jednego katalogu w jednym archiwum, z odmową dla kosza jak w usłudze.
function spakujZaznaczone(cialo) {
  const katalogZrodel = cialo.sciezka;
  if (!Array.isArray(pliki[katalogZrodel])) return [404, { ok: false, kod: "nie-ma", komunikat: `Nie ma katalogu ${katalogZrodel}.` }];
  if (katalogZrodel.startsWith("/danaco-nexus/danaco-trash")) return [403, { ok: false, kod: "kosz-tylko-odczyt", komunikat: "Kosz jest tylko do odczytu. Przywróć wpis, żeby go zmienić." }];
  for (const n of cialo.nazwy) if (!istniejeWpis(polaczSciezki(katalogZrodel, n))) return [404, { ok: false, kod: "nie-ma", komunikat: `Nie ma ${polaczSciezki(katalogZrodel, n)}.` }];
  const katalog = cialo.katalog || katalogZrodel;
  if (!Array.isArray(pliki[katalog])) return [404, { ok: false, kod: "nie-ma", komunikat: `Nie ma katalogu ${katalog}.` }];
  let nazwa = cialo.nazwa.toLowerCase().endsWith(".zip") ? cialo.nazwa : cialo.nazwa + ".zip";
  let cel = polaczSciezki(katalog, nazwa);
  if (istniejeWpis(cel)) {
    const proponowana = proponowanaNazwa(nazwa, "spakowane");
    if ((cialo.konflikt || "zapytaj") === "zapytaj") return [200, { ok: true, status: "konflikt", sciezka: katalogZrodel, cel, cel_typ: "plik", proponowana_nazwa: proponowana }];
    nazwa = proponowana;
    cel = polaczSciezki(katalog, nazwa);
  }
  pliki.pliki[cel] = "PK-archiwum";
  pliki[katalog].push(nazwa);
  return [200, { ok: true, status: "spakowano", sciezka: katalogZrodel, nazwy: cialo.nazwy, cel, rozmiar_b: 2048, wpisy: cialo.nazwy.length, dane_zrodlowe_b: 4096, pominiete: { montowania: 0, specjalne: 0 } }];
}
function operacjaNaWpisie(rodzaj, cialo) {
  if (rodzaj === "spakuj" && Array.isArray(cialo.nazwy)) return spakujZaznaczone(cialo);
  const zrodlo = cialo.sciezka;
  const slowa = { przenies: "przeniesione", kopiuj: "kopia", spakuj: "spakowane" };
  if (!istniejeWpis(zrodlo)) return [404, { ok: false, kod: "nie-ma", komunikat: `Nie ma ${zrodlo}.` }];
  const katalog = cialo.katalog || rodzicSciezki(zrodlo);
  if (!Array.isArray(pliki[katalog])) return [404, { ok: false, kod: "nie-ma", komunikat: `Nie ma katalogu ${katalog}.` }];
  let nazwa = cialo.nazwa || (rodzaj === "spakuj" ? nazwaSciezki(zrodlo) + ".zip" : nazwaSciezki(zrodlo));
  if (rodzaj === "spakuj" && !nazwa.toLowerCase().endsWith(".zip")) nazwa += ".zip";
  if (rodzaj === "przenies" && zrodlo === "/etc/caddy") return [409, { ok: false, kod: "blad-wykonania", komunikat: `Katalogu ${zrodlo} nie udało się przenieść: katalog jest używany przez działającą usługę.` }];
  if (katalog === zrodlo || katalog.startsWith(zrodlo + "/")) return [409, { ok: false, kod: "cel-w-zrodle", komunikat: "Katalogu nie można umieścić w nim samym ani w jego podkatalogu." }];
  let cel = polaczSciezki(katalog, nazwa);
  if (rodzaj === "przenies" && cel === zrodlo) return [409, { ok: false, kod: "to-samo-miejsce", komunikat: "Ten wpis już jest w tym katalogu pod tą nazwą." }];
  let zastapiono = false;
  if (istniejeWpis(cel)) {
    const konflikt = cialo.konflikt || "zapytaj";
    const proponowana = proponowanaNazwa(nazwa, slowa[rodzaj]);
    if (konflikt === "zapytaj") return [200, { ok: true, status: "konflikt", sciezka: zrodlo, cel, cel_typ: Array.isArray(pliki[cel]) ? "katalog" : "plik", proponowana_nazwa: proponowana }];
    if (konflikt === "nowa-nazwa") { nazwa = proponowana; cel = polaczSciezki(katalog, nazwa); }
    else {
      if (cel === zrodlo) return [409, { ok: false, kod: "to-samo-miejsce", komunikat: "Nie można zastąpić wpisu nim samym. Wybierz inną nazwę." }];
      if (cel.startsWith("/srv/dane/bez-kosza")) return [409, { ok: false, kod: "bez-kosza", komunikat: `${cel} nie trafiłby do kosza, więc nie zostanie zamieniony. Wybierz inną nazwę.` }];
      usunDrzewo(cel);
      zastapiono = true;
    }
  }
  if (rodzaj === "spakuj") {
    if (cialo.nazwa === "za-duze.zip") return [413, { ok: false, kod: "za-duzy", komunikat: "Dane do spakowania przekraczają limit 2 GiB. Spakuj mniejszy katalog albo pobierz pliki osobno." }];
    pliki.pliki[cel] = "PK-archiwum";
    pliki[katalog].push(nazwa);
    const liczby = Array.isArray(pliki[zrodlo]) ? policzDrzewo(zrodlo) : { pliki: 1, katalogi: 0 };
    return [200, { ok: true, status: "spakowano", sciezka: zrodlo, cel, rozmiar_b: 2048, wpisy: liczby.pliki + liczby.katalogi, dane_zrodlowe_b: 4096, pominiete: { montowania: 0, specjalne: 0 }, ...(zastapiono ? { zastapiono: true } : {}) }];
  }
  kopiujDrzewo(zrodlo, cel);
  pliki[katalog].push(nazwa);
  if (rodzaj === "przenies") usunDrzewo(zrodlo);
  return [200, { ok: true, status: rodzaj === "przenies" ? "przeniesiono" : "skopiowano", sciezka: zrodlo, cel, ...(zastapiono ? { zastapiono: true } : {}) }];
}
function policzDrzewo(s) {
  const liczby = { pliki: 0, katalogi: 1 };
  for (const n of pliki[s] || []) {
    const dziecko = s + "/" + n;
    if (Array.isArray(pliki[dziecko])) { const w = policzDrzewo(dziecko); liczby.pliki += w.pliki; liczby.katalogi += w.katalogi; } else liczby.pliki += 1;
  }
  return liczby;
}

// Odwiedziny: zestawienia w kształcie odpowiedzi usługi. scenariusz.odwiedziny: "ok" | "blad" | "pusto" | "wczytywanie" | "brak-serwera"; scenariusz.odwiedzinyOpoznienie_ms.
function punktyOdwiedzin(godzinowo) {
  const dzis = new Date();
  const wynik = [];
  const liczba = godzinowo ? 24 : 7;
  for (let i = 0; i < liczba; i += 1) {
    let t;
    if (godzinowo) t = dzis.toISOString().slice(0, 10) + " " + String(i).padStart(2, "0");
    else t = new Date(dzis.getTime() - (liczba - 1 - i) * 86400000).toISOString().slice(0, 10);
    wynik.push({ t, ludzie: { wizyty: (i * 7) % 11 + 1, odslony: (i * 13) % 17 + 2 }, roboty: { wizyty: i % 5, odslony: i % 5 * 3 } });
  }
  return wynik;
}
const poz = (klucz, nazwa, wizyty, odslony) => ({ klucz, nazwa, wizyty, odslony });
function przegladOdwiedzin(p) {
  const pusto = scenariusz.odwiedziny === "pusto";
  const lista = (...pozycje) => (pusto ? [] : pozycje);
  const dluga = Array.from({ length: 14 }, (_, i) => poz("/instytucje/jednostka/" + (1000 + i), "/instytucje/jednostka/" + (1000 + i), 30 - i, 40 - i));
  const godzinowo = p.get("okres") === "dzis" || p.get("okres") === "wczoraj";
  const zero = { wizyty: 0, odslony: 0, goscie: 0, odbicia: 0, czas_s: 0, czas_n: 0, bledy: 0 };
  return {
    ok: true, od: "2026-10-01", do: "2026-10-07", witryny: pusto ? [] : ["danaco-nexus.pl", "e-kancelaria.app"],
    ludzie: pusto ? zero : { wizyty: 1234, odslony: 3456, goscie: 987, odbicia: 456, czas_s: 31200, czas_n: 200, bledy: 12 },
    roboty: pusto ? zero : { wizyty: 9876, odslony: 20000, goscie: 3000, odbicia: 100, czas_s: 1, czas_n: 1, bledy: 700, proby: { wizyty: 2100, bledy: 12000 } },
    uzytkownicy: pusto ? zero : { wizyty: 7, odslony: 9, goscie: 6, odbicia: 1, czas_s: 0, czas_n: 0, bledy: 0 },
    niepewni: pusto ? zero : { wizyty: 300, odslony: 450, goscie: 280, odbicia: 200, czas_s: 0, czas_n: 0, bledy: 0 },
    szereg: { krok: godzinowo ? "godzina" : "dzien", punkty: pusto ? [] : punktyOdwiedzin(godzinowo) },
    listy: {
      zrodlo: lista(poz("bezpośrednio|", "Wejście bezpośrednie", 600, 900), poz("wyszukiwarka|Google", "Google (wyszukiwarka)", 400, 1200), poz("serwis społecznościowy|Facebook", "Facebook (serwis społecznościowy)", 50, 70), poz("kampania|Google Ads", "Google Ads (kampania)", 20, 30)),
      strona: pusto ? [] : dluga, kraj: lista(poz("PL", "Polska", 900, 2500), poz("US", "Stany Zjednoczone", 100, 150)), miasto: lista(poz("PL|Warsaw", "Warszawa, Polska", 300, 800)),
      firma: lista(poz("5617|Orange Polska", "Orange Polska (AS5617)", 400, 900)), zrodlo_typ: lista(poz("bezpośrednio", "Wejście bezpośrednie", 600, 900)),
      urzadzenie: lista(poz("komputer", "Komputer", 700, 2000), poz("telefon", "Telefon", 500, 1400)), system: lista(poz("Windows", "Windows", 600, 1500)),
      przegladarka: lista(poz("Chrome", "Chrome", 900, 2400)), jezyk: lista(poz("pl", "polski", 1000, 3000)), wejscie: lista(poz("/", "/", 800, 800)), wyjscie: lista(poz("/cennik", "/cennik", 300, 300)),
      kampania: lista(poz("Google Ads|wiosna", "wiosna (Google Ads)", 15, 22), poz("Google Ads|lato", "lato (Google Ads)", 5, 8), poz("Google Ads|<script>window.__xss=1</script>", "<script>window.__xss=1</script> (Google Ads)", 1, 1)),
      podejrzany: lista(poz("CN", "Chiny", 5, 5)), blad404: lista(poz("/nie-ma", "/nie-ma", 12, 12)), blad_status: lista(poz("404", "404 — nie znaleziono", 12, 12)),
    },
    poprzedni: pusto ? null : {
      od: "2026-09-24", do: "2026-09-30", ludzie: { wizyty: 1000, odslony: 3000, goscie: 800, odbicia: 450, czas_s: 20000, czas_n: 200, bledy: 3 },
      roboty: { wizyty: 8000, odslony: 16000, goscie: 2500, odbicia: 90, czas_s: 1, czas_n: 1, bledy: 600 },
      niepewni: { wizyty: 250, odslony: 300, goscie: 230, odbicia: 150, czas_s: 0, czas_n: 0, bledy: 0 },
      uzytkownicy: { wizyty: 5, odslony: 6, goscie: 4, odbicia: 1, czas_s: 0, czas_n: 0, bledy: 0 },
      szereg: { krok: godzinowo ? "godzina" : "dzien", punkty: punktyOdwiedzin(godzinowo).map((p, i) => ({ ...p, ludzie: { wizyty: (i * 5) % 9 + 2, odslony: p.ludzie.odslony } })) },
    },
    po_witrynach: pusto ? [] : [
      { host: "danaco-nexus.pl", wizyty: 800, goscie: 600, odslony: 2400, roboty: 5000, ma_dane: true },
      { host: "e-kancelaria.app", wizyty: 434, goscie: 387, odslony: 1056, roboty: 4876, ma_dane: true },
      { host: "bez-ruchu.example.pl", wizyty: 0, goscie: 0, odslony: 0, roboty: 0, ma_dane: false },
    ],
    hierarchia: pusto ? [] : [
      { host: "danaco-nexus.pl", grupa: "witryny", nadrzedna: null, wizyty: 800, goscie: 600, odslony: 2400, roboty: 5000, niepewni: 20, ma_dane: true, dolaczone: ["www.danaco-nexus.pl"] },
      { host: "e-kancelaria.app", grupa: "witryny", nadrzedna: null, wizyty: 434, goscie: 387, odslony: 1056, roboty: 4876, niepewni: 280, ma_dane: true, dolaczone: [] },
      { host: "panel.example.pl", grupa: "uslugi", nadrzedna: "danaco-nexus.pl", wizyty: 12, goscie: 10, odslony: 30, roboty: 40, niepewni: 1, ma_dane: true, dolaczone: [] },
      { host: "cloud.example.org", grupa: "uslugi", nadrzedna: "example.org", wizyty: 5, goscie: 4, odslony: 9, roboty: 3, niepewni: 0, ma_dane: true, dolaczone: [] },
      { host: "bez-ruchu.example.pl", grupa: "witryny", nadrzedna: null, wizyty: 0, goscie: 0, odslony: 0, roboty: 0, niepewni: 0, ma_dane: false, dolaczone: [] },
      { host: "test.example.pl", grupa: "testowe", nadrzedna: "danaco-nexus.pl", wizyty: 3, goscie: 3, odslony: 4, roboty: 1, niepewni: 0, ma_dane: true, dolaczone: [] },
      { host: "api.example.pl", grupa: "techniczne", nadrzedna: "danaco-nexus.pl", wizyty: 0, goscie: 0, odslony: 0, roboty: 30, niepewni: 0, ma_dane: true, dolaczone: [] },
      { host: "autoconfig.example.pl", grupa: "techniczne", nadrzedna: "danaco-nexus.pl", wizyty: 0, goscie: 0, odslony: 0, roboty: 0, niepewni: 0, ma_dane: false, dolaczone: [] },
      { host: "parkowana.example.pl", grupa: "zaparkowane", nadrzedna: "parkowana.example.pl", wizyty: 0, goscie: 0, odslony: 0, roboty: 0, niepewni: 0, ma_dane: false, dolaczone: [] },
    ],
    zmiany_zrodla: pusto ? [] : [{ witryna: "e-kancelaria.app", od: "2026-10-07", opis: "Od 7 października witryna jest za Cloudflare: roboty blokowane na brzegu i pliki z pamięci podręcznej nie docierają do dziennika." }],
    listy_roboty: {
      robot: lista(poz("Googlebot", "Googlebot", 300, 900), poz("Meta (AI)", "Meta (AI)", 900, 2700)),
      rodzaj_robota: lista(poz("wyszukiwarka", "wyszukiwarka", 300, 900), poz("ruch wewnętrzny", "ruch wewnętrzny", 40, 80), poz("automat z chmury z przeglądarką", "automat z chmury z przeglądarką", 120, 300)),
      kraj: [], proby_robot: pusto ? [] : [{ klucz: "Skaner podatności", nazwa: "Skaner podatności", wizyty: 900, odslony: 0, bledy: 7000 }], blad404: lista(poz("/wp-login.php", "/wp-login.php", 50, 50)), blad_status: lista(poz("404", "404 — nie znaleziono", 6000, 6000)),
    },
    listy_niepewni: { robot: lista(poz("Zagraniczne wejście bezpośrednie", "Zagraniczne wejście bezpośrednie", 280, 420), poz("Tylko nagłówek nawigacji", "Tylko nagłówek nawigacji", 20, 30)), kraj: lista(poz("US", "Stany Zjednoczone", 120, 200)), zrodlo_typ: [] },
    serwery_bez_danych: scenariusz.odwiedziny === "brak-serwera" ? [{ serwer: "danaco-server", powod: "Serwer danaco-server nie odpowiedział na czas." }] : [], powody: [],
    licencja_geolokalizacji: "IP geolocation by DB-IP",
  };
}
function wizytaOdwiedzin(numer, robot) {
  return {
    id: "danaco-nexus:" + numer, serwer: "danaco-nexus", poczatek: Math.floor(Date.now() / 1000) - 3600 - numer * 60, koniec: Math.floor(Date.now() / 1000) - 3000, witryna: "danaco-nexus.pl", ip: "91.201.1." + numer,
    kraj: "PL", kraj_nazwa: "Polska", miasto: "Warsaw", miasto_nazwa: "Warszawa", firma: numer === 2 ? "=HYPERLINK(\"x\";\"y\")" : "Orange Polska", zrodlo_typ: "wyszukiwarka", zrodlo: "Google", odslon: 3, bledow: 1, czas_s: 120, wejscie: "/", wyjscie: "/cennik",
    jezyk: "pl", urzadzenie: robot ? "inne" : "komputer", system: robot ? "Inny" : "Windows", przegladarka: robot ? "Robot" : "Chrome", robot: robot ? "Googlebot" : null, rodzaj_robota: robot ? "wyszukiwarka" : null,
    robot_potwierdzony: robot ? false : null,
  };
}
function odwiedzinyStub(zadanie, wynik, nazwa, p) {
  licznik.odwiedziny.push(nazwa + "?" + p.toString());
  const odpowiedzDolaczona = () => {
    if (scenariusz.odwiedziny === "blad") return odpowiedz(zadanie, wynik, 502, { ok: false, kod: "serwer-niedostepny", komunikat: "Serwer danaco-server nie odpowiedział na czas." });
    if (nazwa === "witryny") {
      return odpowiedz(zadanie, wynik, 200, {
        ok: true, historia_wczytana: scenariusz.odwiedziny !== "wczytywanie", google: { dostepne: scenariusz.google !== "brak" }, geolokalizacja: { dostepna: true, miesiac: "2026-10" },
        witryny: [
          { host: "danaco-nexus.pl", grupa: "witryny", serwer: "danaco-nexus", ma_dane: true }, { host: "e-kancelaria.app", grupa: "witryny", serwer: "danaco-server", ma_dane: true },
          { host: "panel.example.pl", grupa: "uslugi", serwer: "danaco-nexus", ma_dane: true }, { host: "test.example.pl", grupa: "testowe", serwer: "danaco-nexus", ma_dane: true },
          { host: "bez-ruchu.example.pl", grupa: "witryny", serwer: "danaco-nexus", ma_dane: false },
          { host: "api.example.pl", grupa: "techniczne", serwer: "danaco-nexus", ma_dane: true }, { host: "parkowana.example.pl", grupa: "zaparkowane", serwer: "danaco-nexus", ma_dane: false },
        ],
        serwery: [], serwery_bez_danych: [],
      });
    }
    if (nazwa === "przeglad") return odpowiedz(zadanie, wynik, 200, przegladOdwiedzin(p));
    if (nazwa === "wizyty") {
      const wiele = scenariusz.odwiedziny === "wiele";
      const strona = Number(p.get("strona") || 1);
      const q = (p.get("q") || "").toLowerCase();
      const wszystkie = scenariusz.odwiedziny === "pusto" ? [] : Array.from({ length: wiele ? 60 : 3 }, (_, i) => wizytaOdwiedzin(i + 1, i === 2 || p.get("kto") === "roboty"));
      const wybrane = q ? wszystkie.filter((w) => JSON.stringify(w).toLowerCase().includes(q)) : wszystkie;
      const naStronie = Number(p.get("na_stronie") || 25);
      return odpowiedz(zadanie, wynik, 200, { ok: true, razem: wybrane.length, wizyty: wybrane.slice((strona - 1) * naStronie, strona * naStronie), strona, na_stronie: naStronie, serwery_bez_danych: [], powody: [] });
    }
    if (nazwa === "teraz") {
      const pusto = scenariusz.odwiedziny === "pusto";
      const wizyty = pusto ? [] : [1, 2].map((numer) => ({ ...wizytaOdwiedzin(numer, false), koniec: Math.floor(Date.now() / 1000) - numer * 120 }));
      return odpowiedz(zadanie, wynik, 200, { ok: true, okno_min: 30, razem: wizyty.length, goscie: wizyty.length, wizyty, serwery_bez_danych: [], powody: [] });
    }
    if (nazwa === "wizyta") {
      const numer = Number((p.get("id") || "").split(":")[1]);
      if (!numer || numer > 100) return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma", komunikat: "Tej wizyty nie ma już w bazie." });
      const t = Math.floor(Date.now() / 1000) - 3600;
      return odpowiedz(zadanie, wynik, 200, { ok: true, serwer: "danaco-nexus", wizyta: { ...wizytaOdwiedzin(numer, false), asn: 5617, agent: "Mozilla/5.0 Chrome/124", ucieto: false, odslony: [
        { t, sciezka: "/", status: 200, blad: false }, { t: t + 30, sciezka: "/nie-ma", status: 404, blad: true }, { t: t + 120, sciezka: "/cennik", status: 200, blad: false },
        // Wizyta 7: ścieżka zamaskowana przy zbieraniu (token zastąpiony „:id”) nie może stać się odnośnikiem, a ścieżka zapisana
        // po zdekodowaniu (polskie litery, „#”) wraca do adresu zakodowana.
        ...(numer === 7 ? [{ t: t + 150, sciezka: "/s/:id", status: 200, blad: false }, { t: t + 180, sciezka: "/oferta/zniżki#2", status: 200, blad: false }] : []),
      ] } });
    }
    if (nazwa === "google") {
      const pusto = scenariusz.odwiedziny === "pusto";
      const dni = Array.from({ length: 7 }, (_, i) => ({ dzien: new Date(Date.now() - (6 - i) * 86400000).toISOString().slice(0, 10), klikniecia: i + 1, wyswietlenia: 20 + i * 3, ctr: 0.05, pozycja: 6.2 }));
      const poz2 = (klucz, nazwa2, k, w) => ({ klucz, nazwa: nazwa2, klikniecia: k, wyswietlenia: w, ctr: k / w, pozycja: 4.5 });
      return odpowiedz(zadanie, wynik, 200, {
        ok: true, wlasciwosci: [{ wlasciwosc: "sc-domain:danaco-nexus.pl", dostep: true, od: "2025-06-01", do: "2026-10-04", blad: null }, { wlasciwosc: "sc-domain:danaco-lex.pl", dostep: false, od: null, do: null, blad: "Konto usługi nie ma dostępu do tej właściwości (kod 403)." }],
        blad: null, od: p.get("od") || "2026-10-01", do: p.get("do") || "2026-10-07", razem: pusto ? null : { klikniecia: 28, wyswietlenia: 400, ctr: 0.07, pozycja: 6.2 }, szereg: pusto ? [] : dni,
        listy: pusto ? {} : {
          zapytanie: [poz2("kancelaria online", "kancelaria online", 10, 100), poz2("e-kancelaria", "e-kancelaria", 8, 90)], strona: [poz2("https://danaco-nexus.pl/", "danaco-nexus.pl/", 20, 200)],
          kraj: [poz2("pol", "Polska", 25, 350)], urzadzenie: [poz2("MOBILE", "Telefon", 15, 200), poz2("DESKTOP", "Komputer", 13, 200)],
        },
      });
    }
    return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma", komunikat: "Nie ma takiego zestawienia." });
  };
  const opoznienie = scenariusz.odwiedzinyOpoznienie_ms || 0;
  if (opoznienie) setTimeout(odpowiedzDolaczona, opoznienie); else odpowiedzDolaczona();
}

function postepDodawania() {
  if (!dodawanie || dodawanie.wynik !== "trwa") return dodawanie;
  if (scenariusz.dodawanie === "brak-dostepu") {
    return Object.assign(dodawanie, { wynik: "blad", kod: "ssh-brak-dostepu", komunikat: "Nie można zalogować się przez SSH. Dopisz klucz poniżej na nowym serwerze i spróbuj ponownie.", klucz_publiczny: "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAprobny admin@danaco-nexus" });
  }
  const i = ETAPY_DODAWANIA.indexOf(dodawanie.etap);
  if (i < ETAPY_DODAWANIA.length - 1) dodawanie.etap = ETAPY_DODAWANIA[i + 1];
  else Object.assign(dodawanie, { etap: "gotowe", wynik: "ok", komunikat: `Serwer ${dodawanie.nazwa} dodany.` });
  return dodawanie;
}

// Poczta: serwer pocztowy i Cloudflare w pamięci (domeny, konta, skrzynki, reguły przekazywania); kształt odpowiedzi jak w prawdziwej usłudze.
const ID_STREFY_CF = "a".repeat(32);
const ID_KONTA_CF = "b".repeat(32);
function nowyStanPoczty() {
  const konto = (id, nazwa, domena, adresDomeny, o = {}) => ({
    id, adres: `${nazwa}@${adresDomeny}`, nazwa, opis: o.opis || null, domena_id: domena, rodzaj: "uzytkownik", administrator: !!o.administrator, rozmiar_b: o.rozmiar || 0,
    limit_b: o.limit || null, aliasy: o.aliasy || [], wylaczone: false, utworzono: "2026-08-18T16:17:22Z",
  });
  return {
    nastepny: 1,
    domeny: [
      { id: "b", nazwa: "danaco-group.pl", wlaczona: true, opis: null, konta: [
        konto("a", "admin", "b", "danaco-group.pl", { administrator: true, opis: "System administrator" }), konto("f", "noreply", "b", "danaco-group.pl", { rozmiar: 24166 }),
        konto("k", "dariusz", "b", "danaco-group.pl", { rozmiar: 180172105, aliasy: [{ nazwa: "postmaster", domena_id: "c", adres: "postmaster@danaco-core.pl", wlaczony: true }] })] },
      { id: "c", nazwa: "danaco-core.pl", wlaczona: true, opis: "Danaco Core", konta: [konto("j", "support", "c", "danaco-core.pl", { rozmiar: 4718592, limit: 5242880, opis: "Wsparcie Danaco Core" })] },
      { id: "e", nazwa: "pusta.pl", wlaczona: true, opis: null, konta: [] },
    ],
    cf: {
      reguly: [{ id: "c".repeat(32), nazwa: "Kontakt", wlaczona: true, adres: "kontakt@e-kancelaria.app", dopasowanie: "literal", akcja: "forward", cele: ["wlasciciel@example.pl"] }],
      adresy: [{ id: "d".repeat(32), email: "wlasciciel@example.pl", zweryfikowany: true, utworzono: "2026-09-01T00:00:00Z", konto_id: ID_KONTA_CF },
        { id: "e".repeat(32), email: "oczekujacy@example.pl", zweryfikowany: false, utworzono: "2026-10-01T00:00:00Z", konto_id: ID_KONTA_CF }],
    },
  };
}
let poczta = nowyStanPoczty();
const DNS_PROBNY = [
  { rodzaj: "mx", nazwa: "danaco-core.pl", typ: "MX", wartosc: "10 mail.danaco-group.pl." },
  { rodzaj: "spf", nazwa: "danaco-core.pl", typ: "TXT", wartosc: "v=spf1 mx -all" },
  { rodzaj: "dkim", nazwa: "v1-rsa-20260818._domainkey.danaco-core.pl", typ: "TXT", wartosc: "v=DKIM1; k=rsa; h=sha256; p=MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEA" },
  { rodzaj: "dmarc", nazwa: "_dmarc.danaco-core.pl", typ: "TXT", wartosc: "v=DMARC1; p=reject; rua=mailto:postmaster@danaco-core.pl" },
  { rodzaj: "usluga", nazwa: "_imaps._tcp.danaco-core.pl", typ: "SRV", wartosc: "0 1 993 mail.danaco-group.pl." },
];
const FOLDERY_PROBNE = [
  { id: "i1", nazwa: "Inbox", rola: "inbox", wiadomosci: 2, nieprzeczytane: 1, glebokosc: 0 }, { id: "i3", nazwa: "Faktury", rola: null, wiadomosci: 0, nieprzeczytane: 0, glebokosc: 1 },
  { id: "i2", nazwa: "Sent Items", rola: "sent", wiadomosci: 0, nieprzeczytane: 0, glebokosc: 0 }, { id: "i9", nazwa: "Archiwum", rola: null, wiadomosci: 120, nieprzeczytane: 0, glebokosc: 0 },
];
const WIADOMOSCI_PROBNE = {
  m1: { id: "m1", od: [{ nazwa: "Jan <img src=x onerror=window.xss=1>", adres: "jan@example.pl" }], do: [{ nazwa: null, adres: "support@danaco-core.pl" }], kopia: [], odpowiedz_do: [], temat: "Zapytanie ofertowe <b>pilne</b>",
    data: "2026-10-07T10:00:00Z", wyslano: "2026-10-07T09:59:50Z", rozmiar_b: 1200, nieprzeczytana: true, zalaczniki: [{ blob: "blob1", nazwa: "oferta.pdf", typ: "application/pdf", rozmiar_b: 8 }], obciete: false,
    html: '<p id="tresc-html">Treść <b>wiadomości</b></p><script>window.hacked = 1;</script><img src="http://example.invalid/sledzenie.png" alt="sledzenie"><a href="https://example.pl">link</a>', tekst: "Treść wiadomości w wersji tekstowej" },
  m2: { id: "m2", od: [{ nazwa: null, adres: "a@example.pl" }], do: [], kopia: [], odpowiedz_do: [], temat: "Zwykły tekst", data: "2026-10-06T10:00:00Z", wyslano: null, rozmiar_b: 300, nieprzeczytana: false, zalaczniki: [], obciete: false, html: null, tekst: "Sam tekst\nbez formatowania" },
};
function listaWiadomosciProbna(folder, cialo) {
  if (folder === "i9") {
    const wszystkie = Array.from({ length: 120 }, (_, i) => ({ id: "a" + (i + 1), od: [{ nazwa: "Archiwum", adres: "arch@example.pl" }], do: [], temat: "Archiwalna " + (i + 1), data: "2026-09-01T10:00:00Z", rozmiar_b: 100 + i, nieprzeczytana: false, zalaczniki: false }));
    const filtr = cialo.szukaj ? wszystkie.filter((m) => m.temat.includes(cialo.szukaj)) : wszystkie;
    return { razem: filtr.length, pozycja: cialo.pozycja || 0, wiadomosci: filtr.slice(cialo.pozycja || 0, (cialo.pozycja || 0) + cialo.limit) };
  }
  if (folder !== "i1") return { razem: 0, pozycja: 0, wiadomosci: [] };
  const lista = ["m1", "m2"].map((i) => { const m = WIADOMOSCI_PROBNE[i]; return { id: m.id, od: m.od, do: m.do, temat: m.temat, data: m.data, rozmiar_b: m.rozmiar_b, nieprzeczytana: m.nieprzeczytana, zalaczniki: m.zalaczniki.length > 0 }; });
  return { razem: lista.length, pozycja: 0, wiadomosci: lista };
}
function wszystkieKontaPoczty() { return poczta.domeny.flatMap((d) => d.konta); }
function bladPoczty(zadanie, wynik, status, kod, komunikat) { return odpowiedz(zadanie, wynik, status, { ok: false, kod, komunikat }); }
function obslugaPoczty(zadanie, wynik, adres, cialo) {
  licznik.poczta = licznik.poczta || [];
  licznik.poczta.push({ adres, cialo: adres === "/api/poczta/konto-utworz" || adres === "/api/poczta/konto-haslo" ? Object.assign({}, cialo, { haslo: cialo && cialo.haslo ? "<ukryte>" : null }) : cialo });
  const operacja = adres.slice("/api/poczta/".length);
  if (scenariusz.poczta === "blad" && operacja !== "cloudflare") return bladPoczty(zadanie, wynik, 502, "stalwart-niedostepny", "Serwer pocztowy nie odpowiada. Sprawdź, czy usługa danaco-poczta działa.");
  const konto = cialo && wszystkieKontaPoczty().find((k) => k.id === cialo.id);
  const domena = cialo && poczta.domeny.find((d) => d.id === (cialo.id || cialo.domena_id));
  const chronione = () => false;
  switch (operacja) {
    case "przeglad":
      return odpowiedz(zadanie, wynik, 200, { ok: true, domeny: poczta.domeny });
    case "domena-dns": {
      if (!domena) return bladPoczty(zadanie, wynik, 404, "domena-nieznana", "Nie ma takiej domeny na serwerze pocztowym.");
      const rekordy = domena.id === "c" ? DNS_PROBNY : [];
      return odpowiedz(zadanie, wynik, 200, { ok: true, domena: domena.nazwa, rekordy, brakuje: domena.id === "c" ? [] : ["mx", "spf", "dkim", "dmarc"] });
    }
    case "konto-utworz": {
      const d = poczta.domeny.find((x) => x.id === cialo.domena_id);
      if (!d) return bladPoczty(zadanie, wynik, 404, "domena-nieznana", "Nie ma takiej domeny na serwerze pocztowym.");
      if (!/^[a-z0-9][a-z0-9._+-]{0,62}$/.test(String(cialo.nazwa || "").toLowerCase())) return bladPoczty(zadanie, wynik, 400, "nazwa-niepoprawna", "Nazwa przed @ może mieć małe litery, cyfry oraz znaki . _ + - i musi zaczynać oraz kończyć się literą lub cyfrą.");
      const adresKonta = `${cialo.nazwa.toLowerCase()}@${d.nazwa}`;
      if (wszystkieKontaPoczty().some((k) => k.adres === adresKonta)) return bladPoczty(zadanie, wynik, 409, "nazwa-zajeta", `Adres ${adresKonta} jest już zajęty przez konto albo alias.`);
      if (cialo.haslo && cialo.haslo.length < 12) return bladPoczty(zadanie, wynik, 400, "haslo-za-krotkie", "Hasło musi mieć od 12 do 128 znaków.");
      const id0 = "n" + (poczta.nastepny++);
      d.konta.push({ id: id0, adres: adresKonta, nazwa: cialo.nazwa.toLowerCase(), opis: cialo.opis || null, domena_id: d.id, rodzaj: "uzytkownik", administrator: false, rozmiar_b: 0, limit_b: cialo.limit_b || null, aliasy: [], wylaczone: false, utworzono: "2026-10-08T00:00:00Z" });
      return odpowiedz(zadanie, wynik, 200, { ok: true, id: id0, adres: adresKonta, haslo: cialo.haslo ? null : "ProbneHaslo" + id0 + "Wygenerowane" });
    }
    case "konto-haslo":
      if (!konto) return bladPoczty(zadanie, wynik, 404, "konto-nieznane", "Nie ma takiego konta na serwerze pocztowym.");
      if (chronione()) return;
      if (cialo.haslo && cialo.haslo.length < 12) return bladPoczty(zadanie, wynik, 400, "haslo-za-krotkie", "Hasło musi mieć od 12 do 128 znaków.");
      return odpowiedz(zadanie, wynik, 200, { ok: true, id: konto.id, adres: konto.adres, haslo: cialo.haslo ? null : "NoweProbneHaslo" + konto.id + "Wygenerowane" });
    case "konto-limit":
      if (!konto) return bladPoczty(zadanie, wynik, 404, "konto-nieznane", "Nie ma takiego konta na serwerze pocztowym.");
      if (chronione()) return;
      konto.limit_b = cialo.limit_b || null;
      return odpowiedz(zadanie, wynik, 200, { ok: true, id: konto.id, adres: konto.adres, limit_b: konto.limit_b });
    case "alias-dodaj": {
      if (!konto) return bladPoczty(zadanie, wynik, 404, "konto-nieznane", "Nie ma takiego konta na serwerze pocztowym.");
      if (chronione()) return;
      const d = poczta.domeny.find((x) => x.id === cialo.domena_id);
      const adresAliasu = `${String(cialo.nazwa).toLowerCase()}@${d.nazwa}`;
      if (wszystkieKontaPoczty().some((k) => k.adres === adresAliasu || k.aliasy.some((a) => a.adres === adresAliasu))) return bladPoczty(zadanie, wynik, 409, "nazwa-zajeta", `Adres ${adresAliasu} jest już zajęty przez konto albo alias.`);
      konto.aliasy.push({ nazwa: String(cialo.nazwa).toLowerCase(), domena_id: d.id, adres: adresAliasu, wlaczony: true });
      return odpowiedz(zadanie, wynik, 200, { ok: true, id: konto.id, adres: konto.adres, alias: adresAliasu });
    }
    case "alias-usun": {
      if (!konto) return bladPoczty(zadanie, wynik, 404, "konto-nieznane", "Nie ma takiego konta na serwerze pocztowym.");
      const a = konto.aliasy.find((x) => x.nazwa === cialo.nazwa && x.domena_id === cialo.domena_id);
      if (!a) return bladPoczty(zadanie, wynik, 404, "alias-nieznany", "To konto nie ma takiego aliasu.");
      konto.aliasy = konto.aliasy.filter((x) => x !== a);
      return odpowiedz(zadanie, wynik, 200, { ok: true, id: konto.id, adres: konto.adres, alias: a.adres });
    }
    case "konto-wlacz":
      if (!konto) return bladPoczty(zadanie, wynik, 404, "konto-nieznane", "Nie ma takiego konta na serwerze pocztowym.");
      if (chronione()) return;
      konto.wylaczone = !cialo.wlaczone;
      return odpowiedz(zadanie, wynik, 200, { ok: true, id: konto.id, adres: konto.adres, wlaczone: !!cialo.wlaczone });
    case "konto-usun":
      if (!konto) return bladPoczty(zadanie, wynik, 404, "konto-nieznane", "Nie ma takiego konta na serwerze pocztowym.");
      if (chronione()) return;
      licznik.pocztaUsuniecia = (licznik.pocztaUsuniecia || []).concat([{ operacja: "konto-usun", pola: Object.keys(cialo).sort() }]);
      poczta.domeny.forEach((d) => { d.konta = d.konta.filter((k) => k.id !== konto.id); });
      return odpowiedz(zadanie, wynik, 200, { ok: true, id: konto.id, adres: konto.adres });
    case "domena-dodaj": {
      if (!/^([a-z0-9-]+\.)+[a-z]{2,}$/.test(String(cialo.nazwa).toLowerCase())) return bladPoczty(zadanie, wynik, 400, "nazwa-niepoprawna", "Nazwa domeny jest niepoprawna (np. przyklad.pl).");
      if (poczta.domeny.some((d) => d.nazwa === String(cialo.nazwa).toLowerCase())) return bladPoczty(zadanie, wynik, 409, "nazwa-zajeta", `Domena ${cialo.nazwa} już jest na serwerze pocztowym.`);
      const id0 = "d" + (poczta.nastepny++);
      poczta.domeny.push({ id: id0, nazwa: String(cialo.nazwa).toLowerCase(), wlaczona: true, opis: cialo.opis || null, konta: [] });
      return odpowiedz(zadanie, wynik, 200, { ok: true, id: id0, nazwa: String(cialo.nazwa).toLowerCase() });
    }
    case "domena-usun":
      if (!domena) return bladPoczty(zadanie, wynik, 404, "domena-nieznana", "Nie ma takiej domeny na serwerze pocztowym.");
      licznik.pocztaUsuniecia = (licznik.pocztaUsuniecia || []).concat([{ operacja: "domena-usun", pola: Object.keys(cialo).sort() }]);
      if (domena.konta.length) return bladPoczty(zadanie, wynik, 409, "domena-niepusta", "Domena ma jeszcze konta albo aliasy. Usuń je najpierw.");
      poczta.domeny = poczta.domeny.filter((d) => d.id !== domena.id);
      return odpowiedz(zadanie, wynik, 200, { ok: true, id: domena.id, nazwa: domena.nazwa });
    case "foldery":
      return odpowiedz(zadanie, wynik, 200, { ok: true, foldery: scenariusz.poczta === "pusta-skrzynka" ? [] : FOLDERY_PROBNE });
    case "wiadomosci":
      return odpowiedz(zadanie, wynik, 200, Object.assign({ ok: true }, listaWiadomosciProbna(cialo.folder, cialo)));
    case "wiadomosc":
      if (!WIADOMOSCI_PROBNE[cialo.id]) return bladPoczty(zadanie, wynik, 404, "wiadomosc-nieznana", "Nie ma takiej wiadomości w tej skrzynce.");
      return odpowiedz(zadanie, wynik, 200, Object.assign({ ok: true }, WIADOMOSCI_PROBNE[cialo.id]));
    case "zalacznik":
      licznik.zalacznik = cialo;
      return odpowiedz(zadanie, wynik, 200, { ok: true, token: "token-zalacznika" });
    case "cloudflare":
      if (scenariusz.poczta === "bez-tokenu") return odpowiedz(zadanie, wynik, 200, { ok: true, dostepny: false, kod: "cloudflare-brak-tokenu", powod: "Brak tokenu Cloudflare do poczty. Wpisz token w pliku /etc/danaco/danaco-diagnostic/cloudflare-poczta.token (prawa 0600).", strefy: [], adresy: [] });
      return odpowiedz(zadanie, wynik, 200, { ok: true, dostepny: true, strefy: [{ id: ID_STREFY_CF, nazwa: "e-kancelaria.app", konto_id: ID_KONTA_CF, routing: { wlaczony: true, stan: "ready" }, reguly: poczta.cf.reguly, catch_all: { id: "f".repeat(32), nazwa: "", wlaczona: false, adres: null, dopasowanie: "all", akcja: "drop", cele: [] }, blad: null }],
        adresy: poczta.cf.adresy, blad_adresow: null });
    case "cloudflare/regula-dodaj":
      if (!/@e-kancelaria\.app$/.test(cialo.adres || "")) return bladPoczty(zadanie, wynik, 400, "adres-niepoprawny", "Adres musi należeć do domeny e-kancelaria.app.");
      poczta.cf.reguly.push({ id: String(poczta.nastepny++).padStart(32, "7"), nazwa: cialo.nazwa || "Przekazywanie " + cialo.adres, wlaczona: true, adres: cialo.adres, dopasowanie: "literal", akcja: "forward", cele: cialo.cele });
      return odpowiedz(zadanie, wynik, 200, { ok: true, regula: poczta.cf.reguly[poczta.cf.reguly.length - 1], domena: "e-kancelaria.app" });
    case "cloudflare/regula-usun":
      poczta.cf.reguly = poczta.cf.reguly.filter((r) => r.id !== cialo.regula_id);
      return odpowiedz(zadanie, wynik, 200, { ok: true, regula: { id: cialo.regula_id } });
    case "cloudflare/adres-dodaj":
      poczta.cf.adresy.push({ id: String(poczta.nastepny++).padStart(32, "8"), email: cialo.email, zweryfikowany: false, utworzono: "2026-10-08T00:00:00Z", konto_id: cialo.konto_id });
      return odpowiedz(zadanie, wynik, 200, { ok: true, id: "x", email: cialo.email, zweryfikowany: false });
    case "cloudflare/adres-usun":
      poczta.cf.adresy = poczta.cf.adresy.filter((a) => a.id !== cialo.adres_id);
      return odpowiedz(zadanie, wynik, 200, { ok: true, id: cialo.adres_id, email: null });
    default:
      return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma", komunikat: "Nie ma takiej ścieżki." });
  }
}

const naglowki = (zadanie) => ({
  "Content-Type": "application/json; charset=utf-8",
  "Cache-Control": "no-store",
  "Access-Control-Allow-Origin": zadanie.headers.origin || "*",
  Vary: "Origin",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, Authorization",
  "Access-Control-Allow-Private-Network": "true",
});

function odpowiedz(zadanie, wynik, kod, tresc) {
  wynik.writeHead(kod, naglowki(zadanie));
  wynik.end(typeof tresc === "string" ? tresc : JSON.stringify(tresc));
}

function przygotowanie(cialo) {
  const restartSerwera = cialo && cialo.akcja === "restart-serwera";
  const token = "token-" + (++numerTokenu);
  akcjeTokenow[token] = cialo && cialo.akcja;
  celeTokenow[token] = cialo && cialo.cel;
  kolejkiTokenow[token] = cialo && cialo.queue_id;
  if (cialo && cialo.queue_id) {
    const opisKolejki = przygotowanieKolejki(cialo, token);
    if (opisKolejki) return opisKolejki;
  }
  if (cialo && cialo.akcja === "zakoncz-pozostalosci") return przygotowaniePozostalosci(cialo, token);
  if (cialo && cialo.akcja === "usun-katalog") {
    return {
      ok: true, token, opis: `Przenieść katalog ${cialo.cel.sciezka} do kosza na serwerze ${cialo.serwer}?`, skutek: "Katalog trafi do kosza.",
      ostrzezenia: ["Katalog razem z całą zawartością trafi do kosza serwera. Programy, które z niego korzystają, mogą przestać działać.", "Miejsce na dysku zwolni się dopiero po opróżnieniu kosza."],
      ryzyko: "wysokie", ryzyko_opis: "Wysokie ryzyko — w katalogu mogą być dane i konfiguracja używane przez działające programy.", odwracalne: "tak",
      cofniecie: "Do czasu czyszczenia kosza katalog można przywrócić w eksploratorze plików (Kosz).", szczegoly: [{ etykieta: "Katalog", wartosc: cialo.cel.sciezka }],
      wygasa_s: scenariusz.wygasa_s,
    };
  }
  const zatrzymanie = cialo && cialo.akcja === "zatrzymaj-usluge";
  const krytycznyKontener = cialo && cialo.akcja === "restartuj-kontener" && cialo.cel.kontener === "nexus-api-1";
  const skutekKrytyczny = "Restart kontenera nexus-api-1 przerwie połączenia z jego usługą na czas ponownego uruchomienia.";
  return {
    ok: true,
    token,
    krytyczne: krytycznyKontener ? skutekKrytyczny : undefined,
    opis: `Wykonać akcję ${cialo && cialo.akcja}${cialo && cialo.cel && cialo.cel.jednostka ? " na jednostce " + cialo.cel.jednostka : ""} na serwerze ${cialo && cialo.serwer}?`,
    skutek: "Skutek próbny.",
    ostrzezenia: krytycznyKontener ? ["Obiekt krytyczny dla serwera. " + skutekKrytyczny] : zatrzymanie
      ? ["Usługa zostanie zatrzymana.", "Razem z nią zostaną zatrzymane usługi, które jej wymagają: danaco-worker-probny.service."]
      : ["Czynność zostanie wykonana na serwerze próbnym."],
    ryzyko: restartSerwera ? "wysokie" : "srednie",
    ryzyko_opis: restartSerwera ? "Wysokie ryzyko — przerywa pracę całego serwera." : "Średnie ryzyko — usługa na chwilę przestanie odpowiadać.",
    odwracalne: restartSerwera ? "nie" : "czesciowo",
    cofniecie: "Opis możliwości cofnięcia z serwera próbnego.",
    szczegoly: zatrzymanie
      ? [{ etykieta: "Stan", wartosc: "działa" }, { etykieta: "Zatrzymają się razem z nią", wartosc: "danaco-worker-probny.service" }, { etykieta: "Witryny kierujące do niej ruch", wartosc: "panel.example.pl" }]
      : [{ etykieta: "Stan", wartosc: "dziala" }],
    wygasa_s: scenariusz.wygasa_s,
  };
}

// Opis okna zatwierdzenia naprawy z kolejki w kształcie usługi (akcje._opis_z_pozycji): szczegóły planu pozycji znalezionej w sekcji `repair_queue` stanu próbnego.
const NAZWY_RYZYKA_KOLEJKI = { niskie: "Niskie", srednie: "Średnie", wysokie: "Wysokie" };
function przygotowanieKolejki(cialo, token) {
  const pozycje = Object.values((stan && stan.serwery) || {}).flatMap((s) => (s.repair_queue ? [...s.repair_queue.ready, ...s.repair_queue.running, ...s.repair_queue.recent] : []));
  const p = pozycje.find((x) => x.id === cialo.queue_id);
  if (!p) return null;
  const plan = p.plan;
  const kontrole = plan.verify.map((k) => `${k.name}: ${k.expected} (po ${k.settle_s} s, do ${k.deadline_s} s)`).join("; ") || "brak";
  const cofniecie = plan.undo ? plan.undo.description : plan.undo_reason;
  return {
    ok: true, token, opis: `Zatwierdzić naprawę „${p.name}”?`, skutek: plan.command, ostrzezenia: [plan.command], ryzyko: plan.risk,
    ryzyko_opis: `${NAZWY_RYZYKA_KOLEJKI[plan.risk]} ryzyko — ${plan.risk_reason}`, odwracalne: plan.undo ? "tak" : "nie", cofniecie,
    szczegoly: [{ etykieta: "Problem", wartosc: p.problem }, { etykieta: "Naprawa", wartosc: p.name }, { etykieta: "Polecenie", wartosc: plan.command }, { etykieta: "Kontrola skutku", wartosc: kontrole },
      { etykieta: "Cofnięcie", wartosc: cofniecie }],
    wygasa_s: scenariusz.wygasa_s,
  };
}

function przygotowaniePozostalosci(cialo, token) {
  const grupy = porzadekProbny.grupy.filter((g) => g.pozostalosc && g.mozna_zakonczyc && (cialo.cel.wszystkie === true || g.id === cialo.cel.grupa));
  const procesy = grupy.reduce((a, g) => a + g.procesy, 0);
  return {
    ok: true, token, opis: `Zakończyć ${procesy} procesów (${grupy.length === 1 ? grupy[0].nazwa : grupy.length + " grup"}) na serwerze ${cialo.serwer}?`, skutek: "Procesy zostaną zakończone.",
    ostrzezenia: ["Każdy proces dostanie najpierw prośbę o zakończenie. Jeśli nie zareaguje w ciągu 10 sekund, zostanie zakończony siłą i nie zapisze swoich danych."],
    ryzyko: "niskie", ryzyko_opis: "Niskie ryzyko — to procesy po zakończonej sesji i nikt na nie nie czeka.", odwracalne: "nie", cofniecie: "Zakończonych procesów nie da się wznowić.",
    szczegoly: [{ etykieta: "Grupy", wartosc: grupy.map((g) => g.nazwa).join("; ") }, { etykieta: "Procesów razem", wartosc: `${procesy}, pamięć 520,0 MiB` },
      ...grupy.flatMap((g) => g.czlonkowie.map((c) => ({ etykieta: "PID " + c.pid, wartosc: c.nazwa + ", pamięć 90,0 MiB, działa od 16 godz." })))],
    wygasa_s: scenariusz.wygasa_s,
  };
}

// Dziennik akcji w kształcie odpowiedzi usługi (repair_history.py): seria usunięć z kosza jest już jednym wpisem z listą elementów.
// Czasy liczone od startu mocka: wpis ma ten sam czas w każdej odpowiedzi, jak w prawdziwym dzienniku.
const POCZATEK_DZIENNIKA = Date.now();
function wpisyDziennika() {
  const teraz = POCZATEK_DZIENNIKA;
  const czas = (min) => new Date(teraz - min * 60000).toISOString().replace(/\.\d+Z$/, "Z");
  const elementyKosza = [
    { zrodlo: "/srv/dane/stary-projekt", wynik: "ok" },
    { zrodlo: "/srv/dane/raport.pdf", wynik: "ok" },
    { zrodlo: "/srv/dane/zniknal.txt", wynik: "blad:wpis-zniknal", komunikat: "Ten wpis już zniknął z kosza." },
  ];
  const wyciszenia = scenariusz.dziennikAlarmy ? [
    { czas: czas(1), akcja: "wycisz-alarm", serwer: "danaco-nexus", cel: { alarm: "zadanie:danaco-aio-kopia.timer:blad:krytyczny", na: "rano" }, zrodlo: "10.77.0.10", wynik: "ok", zdarzenie: "wykonanie", komunikat: "Alarm wyciszony do 2026-10-11 o 08:00: Kopia zapasowa nie została wykonana." },
    { czas: czas(2), akcja: "wycisz-alarm", serwer: "danaco-nexus", cel: { alarm: "dysk:/danaco-nexus:krytyczny", na: "4h" }, zrodlo: "10.77.0.10", wynik: "ok", zdarzenie: "wykonanie", komunikat: "Alarm wyciszony do 2026-10-10 o 18:00: Dysk /danaco-nexus jest zapełniony." },
    { czas: czas(3), akcja: "zdejmij-wyciszenie-alarmu", serwer: "danaco-nexus", cel: { alarm: "dysk:/danaco-nexus:krytyczny" }, zrodlo: "10.77.0.10", wynik: "ok", zdarzenie: "wykonanie", komunikat: "Wyciszenie zdjęte. Powiadomienia o tym alarmie wróciły." },
  ] : [];
  return [
    ...wyciszenia,
    { czas: czas(5), akcja: "restart-uslugi", serwer: "danaco-nexus", cel: { jednostka: "danaco-poczta.service" }, zrodlo: "10.77.0.10", wynik: "ok", zdarzenie: "wykonanie", komunikat: "Usługa działa ponownie." },
    { czas: czas(6), akcja: "restart-uslugi", serwer: "danaco-nexus", cel: { jednostka: "danaco-poczta.service" }, zrodlo: "10.77.0.10", wynik: "odmowa:zle-haslo", zdarzenie: "haslo", komunikat: "Nieprawidłowe hasło." },
    { czas: czas(7), akcja: "restart-uslugi", serwer: "danaco-nexus", cel: { jednostka: "danaco-poczta.service" }, zrodlo: "10.77.0.10", wynik: "ok", zdarzenie: "przygotuj" },
    { czas: czas(20), akcja: "kosz-usun", serwer: "danaco-nexus", cel: { liczba: 1210, udane: 1209, nieudane: 1, elementy: elementyKosza }, zrodlo: "10.77.0.10", wynik: "czesciowo", zdarzenie: "wykonanie",
      komunikat: "Ten wpis już zniknął z kosza.", seria: { wpisow: 1210, od: czas(21) } },
    { czas: czas(30), akcja: "pliki-usun", serwer: "danaco-nexus", cel: { sciezka: "/srv/dane/stary.log" }, zrodlo: "10.77.0.10", wynik: "ok", zdarzenie: "wykonanie" },
    { czas: czas(40), akcja: "asystent-polecenie", serwer: "danaco-nexus", cel: { rozmowa: "d9d4ea3228ec39cd", polecenie: "systemctl status danaco-poczta.service --no-pager" }, zrodlo: "asystent", wynik: "ok", zdarzenie: "wykonanie" },
    { czas: czas(50), akcja: "pliki-zapisz", serwer: "danaco-nexus", cel: { sciezka: "/srv/dane/notatki.txt" }, zrodlo: "10.77.0.10", wynik: "ok", zdarzenie: "wykonanie" },
    { czas: czas(90), akcja: "zakoncz-proces", serwer: "danaco-server", cel: { pid: 4242, start: "77" }, zrodlo: "10.77.0.10", wynik: "ok", zdarzenie: "wykonanie", komunikat: "Proces zakończony." },
    { czas: czas(100), akcja: "uruchom-zadanie-teraz", serwer: "danaco-server", cel: { jednostka: "danaco-aio-kopia.timer" }, zrodlo: "10.77.0.10", wynik: "ok", zdarzenie: "wykonanie" },
    { czas: czas(600), akcja: "zwolnij-pamiec-podreczna", serwer: "danaco-nexus", cel: {}, zrodlo: "10.77.0.10", wynik: "ok", zdarzenie: "wykonanie", komunikat: "Pamięć podręczna zwolniona." },
    { czas: czas(700), akcja: "sprawdz-dostep", serwer: "danaco-nexus", cel: {}, zrodlo: "10.77.0.10", wynik: "ok", zdarzenie: "wykonanie" },
    { czas: czas(800), akcja: "porzadek-procesow", serwer: "danaco-nexus", cel: {}, zrodlo: "10.77.0.10", wynik: "ok", zdarzenie: "wykonanie" },
  ];
}
// Filtry jak w usłudze: tylko naprawy, wpis bez serwera pasuje do każdego serwera, liczby akcji przy filtrze serwera.
// Warianty `dziennik`: „pusty”, „drugi-serwer” (wszystkie wpisy z danaco-server), „oba” (najnowszy wpis z danaco-server).
function historiaNapraw(zapytanie) {
  const p = new URLSearchParams(zapytanie || "");
  const rodzaj = (w) => (w.wynik === "ok" || w.wynik === "czesciowo" ? w.wynik : "nieudane");
  const zrodlowe = scenariusz.dziennik === "pusty" ? [] : wpisyDziennika().map((w, i) => (scenariusz.dziennik === "drugi-serwer" || (scenariusz.dziennik === "oba" && i === 0) ? Object.assign({}, w, { serwer: "danaco-server" }) : w));
  const idKolejki = "rep-20261021060000-aaaaaaaa";
  const zKolejki = scenariusz.dziennikKolejka ? [{
    czas: new Date(POCZATEK_DZIENNIKA - 2 * 60000).toISOString().replace(/\.\d+Z$/, "Z"), akcja: "restart-uslugi", serwer: "danaco-nexus", cel: { jednostka: "danaco-zapis-kontrola.service" },
    zrodlo: "przeglądarka", wynik: "ok", zdarzenie: "wykonanie", komunikat: "Usługa działa ponownie.", kolejka: idKolejki,
    przebieg: { kolejka: idKolejki, podsumowanie: { poziom: "ok", tekst: "Potwierdzona", opis: null } },
  }] : [];
  const wszystkie = [...zKolejki, ...zrodlowe].filter((w) => w.zdarzenie === "wykonanie" || (w.zdarzenie === "haslo" && w.wynik !== "ok"));
  const naprawy = wszystkie.filter((w) => !p.get("serwer") || !w.serwer || w.serwer === p.get("serwer"));
  const akcje = {};
  for (const w of naprawy) akcje[w.akcja] = (akcje[w.akcja] || 0) + 1;
  const wybrane = naprawy.filter((w) => (!p.get("akcja") || w.akcja === p.get("akcja")) && (!p.get("wynik") || rodzaj(w) === p.get("wynik"))
    && (!p.get("kolejka") || (p.get("kolejka") === "1") === Boolean(w.kolejka)));
  const limit = Number(p.get("limit") || 300);
  return { ok: true, wpisy: wybrane.slice(0, limit), wiecej: wybrane.length > limit, akcje, serwery: [...new Set(wszystkie.map((w) => w.serwer))].sort(), niepelna: false };
}

function szczegolyZadania(cialo) {
  const teraz = Date.now();
  const czas = (min) => new Date(teraz - min * 60000).toISOString().replace(/\.\d+Z$/, "Z");
  const przebiegi = [
    { id: "a".repeat(32), poczatek: czas(120), koniec: czas(119), czas_trwania_s: 8.2, wynik: "blad", opis: "program zadania zakończył pracę z błędem (kod wyjścia 3)" },
    { id: "b".repeat(32), poczatek: czas(1560), koniec: czas(1559), czas_trwania_s: 0.4, wynik: "sukces", opis: null },
    { id: "c".repeat(32), poczatek: czas(2990), koniec: null, czas_trwania_s: null, wynik: "nieznany", opis: null },
  ];
  const dziennik = [
    { czas: czas(120), tekst: "Starting danaco-aio-kopia.service - Danaco: kopia zapasowa AIO...", poziom: "info", zrodlo: "systemd" },
    { czas: czas(119.9), tekst: "pg_dump: error: connection to server failed password=•••", poziom: "blad", zrodlo: "zadanie" },
    { czas: czas(119.5), tekst: "uwaga: zbiór danych niepełny", poziom: "uwaga", zrodlo: "zadanie" },
    { czas: czas(119), tekst: "danaco-aio-kopia.service: Failed with result 'exit-code'.", poziom: "blad", zrodlo: "systemd" },
  ];
  return { ok: true, zadanie: cialo.zadanie, usluga: cialo.zadanie.replace(".timer", ".service"), przebiegi: scenariusz.zadania === "pusty" ? [] : przebiegi, dziennik: scenariusz.zadania === "pusty" ? [] : dziennik,
    dziennik_przebieg: "a".repeat(32), pobrano: czas(0) };
}

// Zarządzanie serwerem: odczyty na żądanie (konta, zapora, dziennik, kontenery, witryny, dyski) w kształcie odpowiedzi usługi.
const iso0 = (minuty) => new Date(Date.now() - minuty * 60000).toISOString().replace(/\.\d+Z$/, "Z");
// Stan zmian bezpieczeństwa (blokady adresów, Fail2ban, usunięte konta) zerowany razem ze scenariuszem; zmiany widać w kolejnych odczytach, jak w prawdziwej usłudze.
function noweBezpieczenstwo() {
  return { blokady: [], fail2ban: { sshd: ["203.0.113.7", "2001:db8::5"], recidive: [] }, usuniete: [] };
}
let bezpieczenstwo = noweBezpieczenstwo();
const AKCJE_BEZPIECZENSTWA = ["zablokuj-adres-w-zaporze", "zdejmij-blokade-fail2ban", "usun-konto", "ustaw-haslo-konta", "dodaj-klucz-ssh"];
function kontaProbne() {
  const konto = (nazwa, uid, pola) => Object.assign({
    nazwa, uid, grupa_glowna: nazwa, grupy: [], powloka: "/bin/bash", dom: "/home/" + nazwa, powloka_logowania: true, zablokowane: false, haslo: "ustawione",
    ostatnie_logowanie: null, ostatnie_logowanie_zrodlo: null, klucze: 0, klucze_w_obszarze_dostep: false, krytyczne: null, krytyczne_usuniecie: null,
  }, pola);
  const wszystkie = [
      konto("root", 0, { grupa_glowna: "root", krytyczne_usuniecie: "Konto root jest kontem właściciela albo usługi Danaco: jego usunięcie może odciąć Cię od serwera i zatrzymać usługi, które na nim działają.", krytyczne: "To konto właściciela serwera (root, admin, agent): zmiana jego dostępu może odciąć Cię od serwera i od programów, które z niego korzystają.", klucze: 1, klucze_w_obszarze_dostep: true, haslo: "brak" }),
      konto("admin", 1001, { grupy: ["docker", "sudo", "danaco-programs-write"], krytyczne_usuniecie: "Konto admin jest kontem właściciela albo usługi Danaco: jego usunięcie może odciąć Cię od serwera i zatrzymać usługi, które na nim działają.", krytyczne: "To konto właściciela serwera (root, admin, agent): zmiana jego dostępu może odciąć Cię od serwera i od programów, które z niego korzystają.", klucze: 9, klucze_w_obszarze_dostep: true, ostatnie_logowanie: iso0(30), ostatnie_logowanie_zrodlo: "192.0.2.50" }),
      konto("anna-kowalska", 1005, { grupy: ["docker", "druzyna"], klucze: 2, ostatnie_logowanie: iso0(60 * 30), ostatnie_logowanie_zrodlo: "198.51.100.7" }),
      konto("jan", 1006, { powloka: "/usr/sbin/nologin", powloka_logowania: false, zablokowane: true, haslo: "brak" }),
      konto("danaco-nexus-2-languagetool", 64283, { powloka: "/usr/sbin/nologin", powloka_logowania: false, krytyczne: "To konto usługi Danaco: usługi działające na tym koncie mogą przestać działać albo stracić dostęp do swoich plików.", krytyczne_usuniecie: "To konto usługi Danaco: usługi działające na tym koncie mogą przestać działać albo stracić dostęp do swoich plików." }),
    ];
  return {
    konta: wszystkie.filter((k) => !bezpieczenstwo.usuniete.includes(k.nazwa)),
    grupy: [
      { nazwa: "docker", gid: 116, czlonkowie: ["admin", "anna-kowalska"], wrazliwa: true }, { nazwa: "druzyna", gid: 1100, czlonkowie: ["anna-kowalska"], wrazliwa: false },
      { nazwa: "sudo", gid: 27, czlonkowie: ["admin"], wrazliwa: true, uwaga: "Grupa sudo daje uprawnienia administratora (wpis w sudoers): każdy jej członek może wykonywać polecenia jako root." }, { nazwa: "danaco-programs-write", gid: 978, czlonkowie: ["admin"], wrazliwa: false },
    ],
    powloki: ["/bin/bash", "/bin/sh", "/usr/sbin/nologin"], pobrano: iso0(0),
  };
}
function zaporaProbna() {
  const regula = (numery, cel, zrodlo, komentarz, pola) => Object.assign({
    id: `${cel} | ALLOW IN | ${zrodlo} | ${komentarz || ""}`, numery, cel, dzialanie: "ALLOW", kierunek: "IN", zrodlo, komentarz: komentarz || null,
    port: (cel.match(/^(\d+)/) || [])[1] || null, protokol: (cel.match(/\/(tcp|udp)/) || [])[1] || null, interfejs: (cel.match(/ on (\S+)/) || [])[1] || null, ipv4: true, ipv6: true, krytyczna: null,
    cel_opis: cel.replace(/\s+on\s+(\S+)/, " na łączu $1"), zrodlo_opis: zrodlo === "Anywhere" ? "każdy adres" : zrodlo,
  }, pola);
  const blokady = bezpieczenstwo.blokady.map((b, i) => regula([20 + i], "Anywhere", b.adres, b.komentarz, {
    id: `Anywhere | DENY IN | ${b.adres} | ${b.komentarz || ""}`, dzialanie: "DENY", ipv4: !b.adres.includes(":"), ipv6: b.adres.includes(":"), cel_opis: "Każdy port",
  }));
  const fail2ban = scenariusz.fail2ban === "brak"
    ? { dostepny: false, powod: "Fail2ban nie jest zainstalowany na tym serwerze.", wiezienia: [] }
    : { dostepny: true, powod: null, pobrano: iso0(0), wiezienia: Object.entries(bezpieczenstwo.fail2ban).map(([nazwa, zablokowane]) => ({
      nazwa, zablokowane, teraz_zablokowanych: zablokowane.length, lacznie_zablokowanych: 10, teraz_nieudanych: 0, lacznie_nieudanych: 40 })) };
  const port = (kontener, projekt, portHosta, portKontenera, zasieg, adresy, odciety = false) => ({
    kontener, projekt, port_hosta: portHosta, port_kontenera: portKontenera, protokol: "tcp", adresy, zasieg, zasieg_opublikowany: odciety ? "swiat" : zasieg,
    odciety_przez_zapore_docker: odciety, omija_zapore: zasieg !== "lokalnie" && !odciety,
  });
  const portyOdciete = [port("nexus-caddy-1", "nexus", 443, 443, "swiat", ["0.0.0.0"]), port("nexus-redis-1", "nexus", 6379, 6379, "siec-prywatna", ["0.0.0.0"], true),
    port("nexus-db-1", "nexus", 5432, 5432, "lokalnie", ["0.0.0.0"], true), port("nexus-api-1", "nexus", 8990, 8080, "lokalnie", ["127.0.0.1"])];
  const docker = scenariusz.docker === "niedostepny"
    ? { dostepny: false, powod: "Docker nie odpowiada albo brak dostępu do jego gniazda.", porty: [] }
    : { dostepny: true, powod: null, pobrano: iso0(0), porty: scenariusz.docker === "puste" ? [] : scenariusz.docker === "odciete" ? portyOdciete : [
      port("nexus-caddy-1", "nexus", 443, 443, "swiat", ["0.0.0.0", "::"]), port("nexus-vpn-1", null, 8081, 8080, "siec-prywatna", ["10.77.0.2"]), port("nexus-api-1", "nexus", 8990, 8080, "lokalnie", ["127.0.0.1"])] };
  return {
    fail2ban, docker,
    aktywna: scenariusz.zapora !== "wylaczona", domyslne: { incoming: "deny", outgoing: "allow", routed: "deny", logowanie: "on (low)" },
    reguly: scenariusz.zapora === "wylaczona" ? [] : [
      ...blokady,
      regula([1, 8], "22/tcp", "Anywhere", null, { krytyczna: "Reguła obejmuje port SSH: po jej usunięciu nie połączysz się z serwerem przez SSH." }),
      regula([2, 9], "80/tcp", "Anywhere", "Caddy HTTP"), regula([3, 10], "443/tcp", "Anywhere", "Caddy HTTPS"),
      regula([4], "51820/udp", "Anywhere", "WireGuard siec prywatna", { ipv6: false, krytyczna: "Reguła dotyczy WireGuard albo sieci prywatnej serwerów: po jej usunięciu serwery stracą ze sobą łączność." }),
      regula([5, 11], "9180/tcp on danaco-vrack", "Anywhere", "danaco-diagnostic", { krytyczna: "Reguła obejmuje port diagnostyki: po jej usunięciu strona przestanie być dostępna w sieci prywatnej." }),
      regula([6], "25/tcp", "198.51.100.0/24", "poczta z biura", { ipv6: false }),
    ],
    pobrano: iso0(0),
  };
}
function dziennikProbny(p) {
  const wszystkie = [];
  for (let i = 0; i < 230; i += 1) {
    const priorytet = i % 17 === 0 ? 3 : (i % 7 === 0 ? 4 : 6);
    wszystkie.push({
      czas: iso0(i * 0.5), priorytet, poziom: priorytet <= 3 ? "blad" : (priorytet === 4 ? "uwaga" : "info"), zrodlo: i % 3 === 0 ? "ssh.service" : "danaco-diagnostic.service", pid: String(1000 + i),
      tekst: i === 2 ? "<img src=x onerror=window.__xss=1> wpis z kodem HTML" : (i === 4 ? "uwierzytelnienie password=••• zakończone" : `wpis próbny numer ${i}`),
    });
  }
  const strona = Number.isInteger(p.strona) ? p.strona : 1;
  const wybrane = wszystkie.filter((w) => (!p.jednostka || w.zrodlo === p.jednostka) && w.priorytet <= (Number.isInteger(p.poziom) ? p.poziom : 7) && (!p.szukaj || w.tekst.toLowerCase().includes(String(p.szukaj).toLowerCase())));
  const koniec = p.before || p.kotwica || iso0(0);
  if (Number.isInteger(p.limit)) {
    // Porcje (feature/list-paging): `limit`, `offset`, `before`; `total` jest null (jak w usłudze bez szukania tekstu w pełnym odczycie).
    const offset = Number.isInteger(p.offset) ? p.offset : 0;
    return { wpisy: wybrane.slice(offset, offset + p.limit), strona: null, jest_wiecej: wybrane.length > offset + p.limit, has_more: wybrane.length > offset + p.limit, offset, limit: p.limit, total: null,
      before: koniec, kotwica: koniec, zakres: { od: iso0(60), do: koniec }, pobrano: iso0(0) };
  }
  return { wpisy: wybrane.slice((strona - 1) * 100, strona * 100), strona, jest_wiecej: wybrane.length > strona * 100, kotwica: koniec, zakres: { od: iso0(60), do: koniec }, pobrano: iso0(0) };
}
function dziennikKontenera(p) {
  const wszystkie = [];
  for (let i = 0; i < 300; i += 1) {
    wszystkie.push({ czas: iso0((300 - i) * 0.1), strumien: i % 9 === 0 ? "stderr" : "stdout", tekst: i === 3 ? "połączenie z bazą token=••• odrzucone" : `wiersz kontenera numer ${i}` });
  }
  const pasujace = wszystkie.filter((w) => !p.szukaj || w.tekst.toLowerCase().includes(String(p.szukaj).toLowerCase()));
  return { kontener: p.kontener, wiersze: pasujace.slice(-(Number.isInteger(p.wiersze) ? p.wiersze : 200)), pobrano: iso0(0) };
}
function witrynyProbne() {
  const cert = (host, dni, pola) => Object.assign({ host, stan: dni < 0 ? "krytyczne" : (dni < 14 ? "uwaga" : "ok"), komunikat: null, wazny_do: iso0(-dni * 1440), dni, wystawca: "YE1" }, pola);
  // Domeny i adres strony jak w witryny_caddy._domena_i_adres: bez IP, portów bez nazwy i wildcardów.
  const domeny = (adresy) => adresy.filter((a) => /^(https?:\/\/)?[a-z][a-z0-9.-]*\.[a-z]+$/.test(a)).map((a) => a.replace(/^https?:\/\//, ""));
  const witryna = (adresy, plik, rodzaj, cel, certyfikaty) => ({ adresy, plik, sciezka_pliku: "/etc/caddy/" + plik, katalog: null, rodzaj, cel, certyfikaty,
    domeny: domeny(adresy), adres_strony: domeny(adresy).length ? "https://" + domeny(adresy)[0] + "/" : null });
  return {
    witryny: [
      ...(scenariusz.witrynyMonitoring ? [witryna(["danaco-nexus.pl", "www.danaco-nexus.pl"], "danaco-nexus.caddy", "proxy", "127.0.0.1:8200", [cert("danaco-nexus.pl", 60), cert("www.danaco-nexus.pl", 60)])] : []),
      witryna(["http://127.0.0.1:8079"], "Caddyfile", "odpowiedz", null, []),
      witryna(["app.example.pl", "www.example.pl"], "aplikacja.caddy", "proxy", "127.0.0.1:8100", [cert("app.example.pl", 9), cert("www.example.pl", 71)]),
      Object.assign(witryna(["stara.example.pl"], "stara.caddy", "pliki", null, [cert("stara.example.pl", -3)]), { katalog: "/srv/dane/projekt" }),
      witryna(["poczta.example.pl"], "poczta.caddy", "przekierowanie", null, [cert("poczta.example.pl", 0, { stan: "blad", dni: null, wazny_do: null, wystawca: null, komunikat: "Caddy nie podał certyfikatu (TimeoutError)." })]),
      witryna(["zdrowa.example.pl"], "zdrowa.caddy", "proxy", "unix//run/zdrowa.sock", [cert("zdrowa.example.pl", 81)]),
    ],
    pobrano: iso0(0), prog_dni: 14,
  };
}
let pomiarKatalogu = null;
let usunieteKatalogi = new Set();
let zakonczoneProcesy = new Set();
function montowaniaProbne() {
  const GIB = 1024 ** 3;
  const m = (cel, zrodlo, typ, opcje, rozmiar, uzyte, pola) => Object.assign({
    cel, zrodlo, typ, opcje, tylko_odczyt: opcje.split(",").includes("ro"), wirtualny: false, rozmiar_b: rozmiar, uzyte_b: uzyte, wolne_b: rozmiar === null ? null : rozmiar - uzyte,
    uzycie_proc: rozmiar ? Math.round((uzyte / rozmiar) * 1000) / 10 : null,
  }, pola);
  return {
    montowania: [
      m("/", "/dev/md3", "ext4", "rw,relatime,stripe=256", 29 * GIB, 15 * GIB), m("/boot", "/dev/md2", "ext4", "ro,noexec,relatime", 1 * GIB, 0.5 * GIB),
      m("/danaco-nexus", "/dev/md4", "xfs", "rw,relatime,noexec", 3000 * GIB, 900 * GIB), m("/mnt/udzial-komputera-z-bardzo-dluga-nazwa", "//192.0.2.20/dokumenty", "cifs", "rw,relatime,vers=3.1.1", 500 * GIB, 120 * GIB),
      m("/sys", "sysfs", "sysfs", "rw,nosuid,nodev,noexec", 0, 0, { wirtualny: true }), m("/proc", "proc", "proc", "rw,nosuid", 0, 0, { wirtualny: true }),
    ],
    pominiete: 29, pobrano: iso0(0),
  };
}
function pomiarProbny(cialo, rodzaj) {
  const p = cialo.parametry || {};
  if (rodzaj === "start") {
    if (p.sciezka === "/nie-ma") return { ok: false, kod: "nie-katalog", komunikat: "Tej ścieżki nie ma na serwerze albo nie jest katalogiem." };
    pomiarKatalogu = { id: "0123456789ab", sciezka: p.sciezka, wywolania: 0 };
    return { ok: true, id: pomiarKatalogu.id, sciezka: p.sciezka, limit_s: 90 };
  }
  if (!pomiarKatalogu || p.id !== pomiarKatalogu.id) return { ok: false, kod: "nie-ma", komunikat: "Tego pomiaru nie ma już na serwerze. Uruchom go jeszcze raz." };
  pomiarKatalogu.wywolania += 1;
  const trwa = pomiarKatalogu.wywolania < 2;
  const GIB = 1024 ** 3;
  const korzen = pomiarKatalogu.sciezka === "/" ? "" : pomiarKatalogu.sciezka;
  const wpisy = [{ sciezka: korzen + "/projekty", rozmiar_b: 6 * GIB }, { sciezka: korzen + "/kosz", rozmiar_b: 2.5 * GIB }, { sciezka: korzen + "/pamiec-podreczna", rozmiar_b: 0.5 * GIB }]
    .filter((w) => !usunieteKatalogi.has(w.sciezka));
  return {
    ok: true, id: pomiarKatalogu.id, sciezka: pomiarKatalogu.sciezka, trwa, przerwany: !trwa && pomiarKatalogu.sciezka === "/dlugi", razem_b: trwa ? null : 10 * GIB, bezposrednio_b: trwa ? null : 1 * GIB,
    wpisy: trwa ? [] : wpisy, pobrano: iso0(0),
  };
}
// Pełna lista procesów (odczyt „procesy-lista”): kilkadziesiąt procesów z sekretami zasłoniętymi tak jak w usłudze; wyszukiwanie po nazwie, koncie, poleceniu i PID.
// Wariant scenariusz.procesyLista: "blad" (odmowa odczytu) albo "ucieta" (lista ucięta do limitu).
function procesyListyProbne() {
  const GIB0 = 1024 ** 3;
  const wiersz = (pid, nazwa, uzytkownik, polecenie, pola) => Object.assign({
    pid, start: String(90000 + pid), uzytkownik, nazwa, polecenie, stan: "S", od: iso0(180), wiek_s: 10800, cpu_proc: null, pamiec_b: (2000 - pid % 1000) * 1024 * 1024, swap_b: 0, grupa: "session-4.scope (" + uzytkownik + ")",
    powod: null, skutek: "Niezapisane dane tego procesu przepadną.", akcje: ["zakoncz-proces"], krytyczny: false, krytyczny_rodzaj: null, niemozliwe: null, niemozliwe_rodzaj: null, ryzyko: "srednie", rola: "zwykly",
    ppid: 1, rodzic_nazwa: "systemd", watki: 2, potomne: 0, cpu_10min_proc: null, katalog_roboczy: "/srv/dane/" + nazwa.replace(/\W+/g, "-"), jadro: false,
  }, pola);
  const lista = [
    wiersz(4001, "nginx", "root", "nginx: master process /usr/sbin/nginx -g daemon on;", { grupa: "nginx.service", rola: "glowny-uslugi", ryzyko: "wysokie", akcje: ["zakoncz-proces"], krytyczny: true, krytyczny_rodzaj: "usluga-krytyczna", skutek: "Zakończenie głównego procesu usługi nginx.service zatrzyma obsługę stron, dopóki usługa nie zostanie uruchomiona ponownie.", katalog_roboczy: "/" }),
    wiersz(4002, "node serwer.js", "aplikacja", "/usr/bin/node serwer.js --port 3000 --token •••", { pamiec_b: 3 * GIB0, katalog_roboczy: "/srv/dane/aplikacja" }),
    wiersz(4003, "psql", "postgres", "psql -h baza.example -U uzytkownik -W •••", { grupa: "postgresql.service" }),
    wiersz(4004, "python3 skrypt.py", "admin", "/usr/bin/python3 /srv/dane/skrypt.py --klucz ••• " + "--dlugi-parametr-".repeat(14) + "koniec", { polecenie_pelne: "/usr/bin/python3 /srv/dane/skrypt.py --klucz ••• " + "--dlugi-parametr-".repeat(14) + "koniec --jeszcze-dluzej", pamiec_b: 900 * 1024 * 1024 }),
    ...Array.from({ length: 50 }, (_, i) => wiersz(5000 + i, "pomocnik-" + (i + 1), i % 2 ? "admin" : "agent", "/usr/local/bin/pomocnik-" + (i + 1) + " --tryb szybki", { pamiec_b: (400 - i) * 1024 * 1024 })),
  ].filter((p) => !zakonczoneProcesy.has(p.pid));
  const jadro = [wiersz(2, "kthreadd", "root", "[kthreadd]", { grupa: "wątki jądra", akcje: [], krytyczny: false, niemozliwe: "To wątek jądra systemu, a nie zwykły program — nie da się go zakończyć.", niemozliwe_rodzaj: "watek-jadra", ryzyko: "wysokie", pamiec_b: 0, katalog_roboczy: "/", jadro: true })];
  return { lista: lista.sort((a, b) => b.pamiec_b - a.pamiec_b), jadro };
}
function listaProcesowProbna(cialo) {
  if (scenariusz.procesyLista === "blad") return { ok: false, kod: "blad-wykonania", komunikat: "Nie udało się odczytać listy procesów z systemu." };
  const p = cialo.parametry || {};
  const { lista, jadro } = procesyListyProbne();
  const widoczne = p.jadro === true ? lista.concat(jadro) : lista;
  const slowa = String(p.szukaj || "").toLowerCase().split(/\s+/).filter(Boolean);
  const pasujace = widoczne.filter((w) => slowa.every((slowo) => [w.nazwa, w.uzytkownik, w.polecenie, String(w.pid)].join(" ").toLowerCase().includes(slowo)));
  const ucieta = scenariusz.procesyLista === "ucieta";
  return {
    ok: true, szukaj: String(p.szukaj || ""), jadro: p.jadro === true, razem: ucieta ? 604 : widoczne.length, pasuje: ucieta ? 604 : pasujace.length, pokazano: pasujace.length,
    ucieto: ucieta, procesy: pasujace, pobrano: iso0(0),
  };
}
// Sprawdzenie ustawień Caddy (scenariusz.caddySprawdzenie: "ok" | "blad" | "odmowa") i strony na żądanie (scenariusz.stronaTeraz: "ok" | "odmowa").
function sprawdzenieCaddyProbne() {
  if (scenariusz.caddySprawdzenie === "odmowa") return { ok: false, kod: "cel-niedozwolony", komunikat: "Na tym serwerze nie ma usługi Caddy." };
  const blad = scenariusz.caddySprawdzenie === "blad" ? {
    komunikat: "Plik /etc/caddy/witryny/aplikacja.caddy, wiersz 2: nieznana dyrektywa „reverse_proxyy”. Komunikat Caddy: /etc/caddy/witryny/aplikacja.caddy:2: unrecognized directive: reverse_proxyy",
    opis: "nieznana dyrektywa „reverse_proxyy”", plik: "/etc/caddy/witryny/aplikacja.caddy", wiersz: 2, tekst_caddy: "/etc/caddy/witryny/aplikacja.caddy:2: unrecognized directive: reverse_proxyy",
  } : null;
  return { ok: true, poprawne: !blad, plik_ustawien: "/etc/caddy/Caddyfile", blad, jednostka: "danaco-caddy.service", dziala: true, sprawdzono: iso0(0) };
}
function stronaTerazProbna(cialo) {
  const id = cialo.parametry && cialo.parametry.id;
  if (scenariusz.stronaTeraz === "odmowa") return { ok: false, kod: "cel-niedozwolony", komunikat: `Serwer ${cialo.serwer} nie sprawdza tej strony ani usługi. Mogła zniknąć z konfiguracji; odśwież widok.` };
  const blad = id === "https:e-kancelaria.app";
  return {
    ok: true, id, sprawdzajacy: cialo.serwer, droga: "zewnatrz", stan: blad ? "blad" : "ok",
    powody: blad ? ["Serwer odmówił połączenia — usługa na tym porcie nie działa."] : [], kod: blad ? null : 200, czas_ms: blad ? null : 64, certyfikat_dni: blad ? null : 58,
    certyfikat_do: blad ? null : iso0(-58 * 1440), dns_zgodny: true, dns_adresy: ["203.0.113.10"], sprawdzono: iso0(0), co_ile_s: 120,
  };
}
// Historia minionych alarmów w kształcie odczytu `alarmy-historia` (alert_history.py): każdy serwer oddaje własne wpisy od najnowszego;
// scenariusz.alarmyHistoria "pusta" daje listę bez wpisów.
function historiaAlarmowProbna(serwer) {
  const czas = (min) => new Date(POCZATEK_DZIENNIKA - min * 60000).toISOString().replace(/\.\d+Z$/, "Z");
  const wpis = (id, poziom, obszar, tekst, odMin, doMin) => ({ id, poziom, obszar, tekst, od: czas(odMin), do: czas(doMin) });
  const wpisy = {
    "danaco-nexus": [
      wpis("dysk:/danaco-nexus:ostrzezenie", "ostrzezenie", "dysk", "Dysk /danaco-nexus jest zapełniony w 83% (zostało 90 GiB).", 300, 200),
      wpis("usluga:danaco-poczta.service:ostrzezenie", "ostrzezenie", "usluga", "Usługa danaco-poczta.service zatrzymała się z błędem.", 1500, 1480),
      wpis("zadanie:danaco-aio-kopia.timer:blad:krytyczny", "krytyczny", "zadanie", "Kopia zapasowa nie została wykonana.", 3000, 2900),
    ],
    "danaco-server": [wpis("kopie:brak:krytyczny", "krytyczny", "kopie", "Serwer nie ma udanej kopii zapasowej.", 600, 540)],
  };
  licznik.historiaAlarmow = (licznik.historiaAlarmow || []).concat([serwer]);
  return { serwer, zebrano: czas(0), trwajace: 2, wpisy: scenariusz.alarmyHistoria === "pusta" ? [] : (wpisy[serwer] || []) };
}
function odczytZarzadzania(cialo) {
  switch (cialo && cialo.odczyt) {
    case "alarmy-historia": return Object.assign({ ok: true }, historiaAlarmowProbna(cialo.serwer));
    case "caddy-sprawdzenie": return sprawdzenieCaddyProbne();
    case "strona-sprawdzenie": return stronaTerazProbna(cialo);
    case "konta": return Object.assign({ ok: true }, kontaProbne());
    case "zapora": return Object.assign({ ok: true }, zaporaProbna());
    case "witryny": return Object.assign({ ok: true }, witrynyProbne());
    case "montowania": return Object.assign({ ok: true }, montowaniaProbne());
    case "pomiar-start": return pomiarProbny(cialo, "start");
    case "pomiar-wynik": return pomiarProbny(cialo, "wynik");
    case "procesy-lista": return listaProcesowProbna(cialo);
    case "kontener-dziennik": return Object.assign({ ok: true }, dziennikKontenera(cialo.parametry || {}));
    case "dziennik": return Object.assign({ ok: true }, dziennikProbny(cialo.parametry || {}));
    default: return { ok: false, kod: "zle-zadanie", komunikat: "Nieznany odczyt." };
  }
}

function wykonanieBezpieczenstwa(zadanie, wynik, cialo, akcja) {
  const cel = celeTokenow[cialo.token] || {};
  licznik.bezpieczenstwo = { akcja, cel, pola: Object.keys(cialo).sort() };
  let komunikat = "Akcja została wykonana.";
  if (akcja === "zablokuj-adres-w-zaporze") {
    bezpieczenstwo.blokady.unshift({ adres: cel.adres, komentarz: cel.komentarz });
    komunikat = `Adres ${cel.adres} został zablokowany w zaporze.`;
  } else if (akcja === "usun-regule-zapory") {
    bezpieczenstwo.blokady = bezpieczenstwo.blokady.filter((b) => `Anywhere | DENY IN | ${b.adres} | ${b.komentarz || ""}` !== cel.regula);
    komunikat = "Reguła została usunięta.";
  } else if (akcja === "zdejmij-blokade-fail2ban") {
    bezpieczenstwo.fail2ban[cel.wiezienie] = bezpieczenstwo.fail2ban[cel.wiezienie].filter((a) => a !== cel.adres);
    komunikat = `Blokada Fail2ban z adresu ${cel.adres} została zdjęta.`;
  } else if (akcja === "usun-konto") {
    bezpieczenstwo.usuniete.push(cel.konto);
    komunikat = `Konto ${cel.konto} zostało usunięte, a jego katalog domowy /home/${cel.konto} trafił do kosza.`;
  } else if (akcja === "ustaw-haslo-konta") {
    komunikat = `Hasło konta ${cel.konto} zostało ustawione.`;
  } else if (akcja === "dodaj-klucz-ssh") {
    komunikat = `Dodano klucz do konta ${cel.konto}.`;
  }
  return odpowiedz(zadanie, wynik, 200, { ok: true, komunikat, szczegoly: {} });
}

function wykonanie(zadanie, wynik, cialo) {
  licznik.wykonaj += 1;
  const s = scenariusz.wykonaj;
  const akcja = cialo && akcjeTokenow[cialo.token];
  const celAkcji = cialo && celeTokenow[cialo.token];
  if (s === "ok" && (AKCJE_BEZPIECZENSTWA.includes(akcja) || (akcja === "usun-regule-zapory" && celAkcji && String(celAkcji.regula).includes("| DENY IN |")))) return wykonanieBezpieczenstwa(zadanie, wynik, cialo, akcja);
  if (s === "ok" && AKCJE_DOSTEPU.includes(akcja)) {
    licznik.wykonanieDostepu = { akcja, pola: Object.keys(cialo).sort() };
    return odpowiedz(zadanie, wynik, 200, { ok: true, komunikat: "Dostęp przywrócony (2 zmiany).", szczegoly: {}, wiersze: ["Konto admin: dodano klucz danaco-admin@danaco-pc.", "Przywrócono plik ustawień sshd 40-danaco-root-sftp.conf."] });
  }
  if (s === "ok" && akcja === "usun-katalog") {
    const cel = celeTokenow[cialo.token];
    (licznik.usunKatalog = licznik.usunKatalog || []).push({ cel, pola: Object.keys(cialo).sort() });
    usunieteKatalogi.add(cel.sciezka);
    return odpowiedz(zadanie, wynik, 200, { ok: true, komunikat: `Katalog ${cel.sciezka} trafił do kosza. Można go przywrócić z kosza przed jego najbliższym czyszczeniem.`, szczegoly: { sciezka: cel.sciezka } });
  }
  if (s === "ok" && akcja === "zakoncz-proces") {
    const cel = celeTokenow[cialo.token];
    (licznik.zakonczProces = licznik.zakonczProces || []).push(cel);
    zakonczoneProcesy.add(cel.pid);
    return odpowiedz(zadanie, wynik, 200, { ok: true, komunikat: `Proces został zakończony po prośbie o zakończenie (po 0,3 s).`, szczegoly: { pid: cel.pid, sygnal: "SIGTERM" } });
  }
  if (s === "ok" && akcja === "zakoncz-pozostalosci") {
    licznik.zakonczPozostalosci = { cel: celeTokenow[cialo.token], pola: Object.keys(cialo).sort() };
    return odpowiedz(zadanie, wynik, 200, { ok: true, komunikat: "Zakończono 11 procesów z 11 — PID 4100, 4101, 4200.", szczegoly: { grupy: 2, zakonczone: 11, po_prosbie: 10, silowo: 1, nadal_dzialaja: 0, pominiete: 0 } });
  }
  if (s === "ok") {
    return odpowiedz(zadanie, wynik, 200, { ok: true, komunikat: "Akcja została wykonana.", szczegoly: { jednostka: "danaco-caddy.service", stan: "active", pod_stan: "running" } });
  }
  if (s === "zerwij") return zadanie.socket.destroy();
  if (s === "blad-z-dziennikiem") {
    return odpowiedz(zadanie, wynik, 409, {
      ok: false, kod: "blad-wykonania", komunikat: "Usługa nie uruchomiła się — start zakończył się błędem. Poniżej ostatnie wpisy jej dziennika.",
      dziennik: ["2026-10-07T10:00:00+0200 host usluga[1]: Błąd: brak pliku ustawień", "2026-10-07T10:00:01+0200 host systemd[1]: usluga.service: Failed with result 'exit-code'."],
    });
  }
  return odpowiedz(zadanie, wynik, 409, { ok: false, kod: s, komunikat: `Komunikat usługi dla kodu ${s}.` });
}

http.createServer((zadanie, wynik) => {
  if (zadanie.method === "OPTIONS") return odpowiedz(zadanie, wynik, 204, "");
  let tresc = "";
  // Treść jako UTF-8 z dekoderem, który skleja znaki rozdzielone między kawałki (porcje edytora plików to tekst wielobajtowy).
  zadanie.setEncoding("utf8");
  zadanie.on("data", (kawalek) => { tresc += kawalek; });
  zadanie.on("end", () => {
    let cialo = null;
    try { cialo = tresc ? JSON.parse(tresc) : null; } catch (blad) { cialo = null; }
    const [adresBezZapytania, zapytanie] = zadanie.url.split("?");
    if (asystentStub.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik })) return;
    if (terminalStub.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik })) return;
    if (gitStub.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz })) return;
    if (sesjeStub.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik, katalog: path.dirname(process.argv[3]) })) return;
    if (utrzymanieStub.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik, katalog: path.dirname(process.argv[3]) })) return;
    if (maszynyStub.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik, stan: () => stan })) return;
    if (obszaryStub.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik })) return;
    if (narzedziaStub.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik })) return;
    if (scannerMock.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik })) return;
    if (naprawyStub.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik })) return;
    if (printerMock.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik })) return;
    if (projectsMock.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik, katalog: path.dirname(process.argv[3]) })) return;
    if (connectivityStub.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik })) return;
    if (logowaniaStub.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik })) return;
    if (sessionsMock.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik, katalog: path.dirname(process.argv[3]) })) return;
    if (previewBrowserMock.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik })) return;
    if (salesMock.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik, katalog: path.dirname(process.argv[3]) })) return;
    if (cloudMock.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik, katalog: path.dirname(process.argv[3]) })) return;
    if (configStub.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik, katalog: path.dirname(process.argv[3]) })) return;
    if (platformsStub.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik, katalog: path.dirname(process.argv[3]) })) return;
    if (edytorStub.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik, pliki: () => pliki, czasPliku })) return;
    if (przywracanieStub.obsluz(zadanie, wynik, adresBezZapytania, cialo, tresc, { odpowiedz, naglowki, scenariusz, licznik, katalog: path.dirname(process.argv[3]) })) return;
    if (adresBezZapytania === "/api/strony/szczegoly") {
      licznik.szczegoly += 1;
      if (scenariusz.sesja === "wygasla") return odpowiedz(zadanie, wynik, 401, { ok: false, kod: "sesja-wygasla", komunikat: "Zaloguj się, żeby zobaczyć stan serwerów." });
      if (scenariusz.szczegoly === "blad") return odpowiedz(zadanie, wynik, 500, { ok: false, kod: "blad-wykonania", komunikat: "Wewnętrzny błąd." });
      return odpowiedz(zadanie, wynik, 200, { ok: true, szczegoly: szczegolyStron[new URLSearchParams(zapytanie).get("cel")] || {} });
    }
    if (adresBezZapytania.startsWith("/api/odwiedziny/")) return odwiedzinyStub(zadanie, wynik, adresBezZapytania.slice("/api/odwiedziny/".length), new URLSearchParams(zapytanie || ""));
    if (adresBezZapytania === "/api/pliki/wyslij") {
      const p2 = new URLSearchParams(zapytanie);
      const katalog = p2.get("katalog");
      const s = (katalog === "/" ? "" : katalog) + "/" + p2.get("nazwa");
      if (s in pliki.pliki && p2.get("nadpisz") !== "1") return odpowiedz(zadanie, wynik, 409, { ok: false, kod: "istnieje", komunikat: `${s} już istnieje.` });
      if (!(s in pliki.pliki)) pliki[katalog].push(p2.get("nazwa"));
      pliki.pliki[s] = tresc;
      licznik.wyslany = { sciezka: s, rozmiar: tresc.length, nadpisz: p2.get("nadpisz") };
      return odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: s, rozmiar: tresc.length });
    }
    if (adresBezZapytania === "/api/poczta/zalacznik/plik") {
      wynik.writeHead(200, { "Content-Type": "application/octet-stream", "Content-Disposition": "attachment; filename=\"oferta.pdf\"", "Access-Control-Allow-Origin": zadanie.headers.origin || "*" });
      return wynik.end("%PDF-1.4");
    }
    if (adresBezZapytania.startsWith("/api/poczta/")) return obslugaPoczty(zadanie, wynik, adresBezZapytania, cialo);
    if (adresBezZapytania === "/api/pliki/plik") {
      if (/token-podgladu/.test(zapytanie || "")) {
        const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+M8AAAMBAQDJ/pLvAAAAAElFTkSuQmCC", "base64");
        wynik.writeHead(200, { "Content-Type": "image/png", "Content-Disposition": 'inline; filename="logo.png"', "Access-Control-Allow-Origin": zadanie.headers.origin || "*" });
        return wynik.end(png);
      }
      wynik.writeHead(200, { "Content-Type": "application/octet-stream", "Content-Disposition": 'attachment; filename="plik.txt"' });
      return wynik.end("zawartosc");
    }
    if (zadanie.method === "GET" && (zadanie.url === "/" || zadanie.url in PLIKI_APLIKACJI)) {
      const [zrodlo, typ] = zadanie.url === "/" ? [path.join(path.dirname(process.argv[3]), scenariusz.plik_strony || "zywa.html"), "text/html; charset=utf-8"]
        : [path.join(KATALOG_APLIKACJI, PLIKI_APLIKACJI[zadanie.url][0]), PLIKI_APLIKACJI[zadanie.url][1]];
      licznik.pobrania = licznik.pobrania || {};
      licznik.pobrania[zadanie.url] = (licznik.pobrania[zadanie.url] || 0) + 1;
      wynik.writeHead(200, { "Content-Type": typ, "Cache-Control": "no-store" });
      const tresc = fs.readFileSync(zrodlo);
      // Jak w usłudze: wersja programu wpisana w skrypt zmienia jego bajty, więc przeglądarka instaluje go na nowo.
      return wynik.end(zadanie.url === "/service-worker.js" ? tresc.toString("utf8").replace("{{VERSION}}", scenariusz.wersja || "stub") : tresc);
    }
    if (zadanie.method === "GET" && zadanie.url === "/edytor.js") {
      licznik.pakietEdytora = (licznik.pakietEdytora || 0) + 1;
      if (scenariusz.edytor === "brak") return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "stan-niegotowy", komunikat: "Edytor nie jest dostępny." });
      wynik.writeHead(200, Object.assign(naglowki(zadanie), { "Content-Type": "text/javascript; charset=utf-8", "Cache-Control": "no-cache" }));
      return wynik.end(fs.readFileSync(PAKIET_EDYTORA));
    }
    if (zadanie.method === "GET" && (zadanie.url === "/terminal.js" || zadanie.url === "/terminal-licencje.txt")) {
      licznik.pakietTerminala = (licznik.pakietTerminala || 0) + 1;
      if (scenariusz.terminal_pakiet === "brak") return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "stan-niegotowy", komunikat: "Terminal nie jest dostępny." });
      const licencje = zadanie.url === "/terminal-licencje.txt";
      wynik.writeHead(200, Object.assign(naglowki(zadanie), { "Content-Type": licencje ? "text/plain; charset=utf-8" : "text/javascript; charset=utf-8", "Cache-Control": "no-cache" }));
      return wynik.end(fs.readFileSync(licencje ? LICENCJE_TERMINALA : PAKIET_TERMINALA));
    }
    // Pakiety widoków na żądanie (Danaco Config, Hooki, Wydania i Koszty): kod składa ten sam program, co w usłudze.
    if (zadanie.method === "GET" && zadanie.url.split("?")[0] === "/api/pakiet") {
      const nazwa = decodeURIComponent((zadanie.url.split("?")[1] || "").replace(/^nazwa=/, ""));
      if (!/^[a-z]+(?:-[a-z]+)*$/.test(nazwa)) return odpowiedz(zadanie, wynik, 400, { ok: false, kod: "zle-zadanie", komunikat: "Nie znam takiego pakietu widoków." });
      if (!PAKIETY_PROBNE[nazwa]) {
        const aplikacja = path.join(__dirname, "..", "..");
        PAKIETY_PROBNE[nazwa] = JSON.parse(require("child_process").execFileSync("python3", ["-B", "-c", "import json, sys; from danaco_diagnostic.interface_assembly import arkusz_pakietu, zloz_pakiet; sys.stdout.write(json.dumps({'kod': zloz_pakiet('template/index.html', sys.argv[1]), 'arkusz': arkusz_pakietu('template/index.html', sys.argv[1])}))", nazwa], { cwd: aplikacja, env: Object.assign({}, process.env, { PYTHONPATH: aplikacja }), encoding: "utf8", maxBuffer: 16 * 1024 * 1024 }));
      }
      return odpowiedz(zadanie, wynik, 200, { ok: true, nazwa, wersja: "stub", kod: PAKIETY_PROBNE[nazwa].kod, arkusz: PAKIETY_PROBNE[nazwa].arkusz });
    }
    if (zadanie.url.split("?")[0] === "/api/activity-log") {
      const zapytanie = zadanie.url.split("?")[1] || "";
      licznik.zapytaniaHistoriiCzynnosci = (licznik.zapytaniaHistoriiCzynnosci || []).concat([zapytanie]);
      if (scenariusz.activity_log === "blad") return odpowiedz(zadanie, wynik, 500, { ok: false, kod: "blad-wykonania", komunikat: "Wewnętrzny błąd." });
      const [kod, tresc] = odpowiedzHistoriiCzynnosci(zapytanie, scenariusz.activity_log);
      return odpowiedz(zadanie, wynik, kod, tresc);
    }
    if (zadanie.url.split("?")[0] === "/api/akcje/dziennik") {
      licznik.dziennik += 1;
      licznik.zapytaniaDziennika = (licznik.zapytaniaDziennika || []).concat([zadanie.url.split("?")[1] || ""]);
      if (scenariusz.dziennik === "blad") return odpowiedz(zadanie, wynik, 500, { ok: false, kod: "blad-wykonania", komunikat: "Wewnętrzny błąd." });
      return odpowiedz(zadanie, wynik, 200, historiaNapraw(zadanie.url.split("?")[1]));
    }
    switch (zadanie.url) {
      case "/_plik":
        // Zmiana pliku „na serwerze” poza stroną: nowa treść i nowy czas zmiany.
        pliki.pliki[cialo.sciezka] = cialo.tresc;
        czasPliku[cialo.sciezka] = (czasPliku[cialo.sciezka] || 1) + 1;
        return odpowiedz(zadanie, wynik, 200, { ok: true });
      case "/_scenariusz":
        scenariusz = Object.assign(scenariusz, cialo);
        dodawanie = null;
        pliki = nowePliki();
        bezpieczenstwo = noweBezpieczenstwo();
        zamontowanaKopia = null;
        wpisyKosza = noweWpisyKosza();
        pliki["/danaco-nexus/danaco-trash/danaco-nexus/danaco-projects/x/2026-10-07T07-30-00-12-23_stary-projekt"] = ["a.txt"];
        pliki.pliki["/danaco-nexus/danaco-trash/danaco-nexus/danaco-projects/x/2026-10-07T07-30-00-12-23_stary-projekt/a.txt"] = "z kosza\n";
        noweStareKatalogi();
        urzadzeniaPush = [];
        kluczeUrzadzen = [];
        pomiarKatalogu = null;
        usunieteKatalogi = new Set();
        zakonczoneProcesy = new Set();
        poczta = nowyStanPoczty();
        narzedziaStub.zeruj();
        przywracanieStub.zeruj();
        printerMock.zeruj();
        projectsMock.zeruj();
        connectivityStub.zeruj();
        scannerMock.zeruj();
        sessionsMock.zeruj();
        edytorStub.zeruj();
        salesMock.zeruj();
        cloudMock.zeruj();
        licznik = { przygotuj: 0, wykonaj: 0, stan: 0, szczegoly: 0, dziennik: 0, zaloguj: 0, wyloguj: 0, aktywnosc: 0, autoryzacja: null, ostatnieWykonanie: null, odwiedziny: [] };
        return odpowiedz(zadanie, wynik, 200, { ok: true });
      case "/_ustaw":
        scenariusz = Object.assign(scenariusz, cialo);
        return odpowiedz(zadanie, wynik, 200, { ok: true });
      case "/_stan":
        stan = cialo;
        return odpowiedz(zadanie, wynik, 200, { ok: true });
      case "/_licznik":
        return odpowiedz(zadanie, wynik, 200, licznik);
      case "/api/zdrowie":
        licznik.zdrowie = (licznik.zdrowie || 0) + 1;
        return odpowiedz(zadanie, wynik, 200, { ok: true, serwer: "danaco-nexus", wersja_programu: scenariusz.wersja || "stub", wersja_kontraktu: 1, akcje_mozliwe: true, akcje_powod: null });
      case "/api/stan":
        licznik.stan += 1;
        licznik.autoryzacja = zadanie.headers.authorization || null;
        if (scenariusz.sesja === "wygasla") return odpowiedz(zadanie, wynik, 401, { ok: false, kod: "sesja-wygasla", komunikat: "Zaloguj się, żeby zobaczyć stan serwerów." });
        if (scenariusz.stan === "blad") return odpowiedz(zadanie, wynik, 500, { ok: false, kod: "blad-wykonania", komunikat: "Wewnętrzny błąd." });
        if (scenariusz.stan === "smieci") return odpowiedz(zadanie, wynik, 200, "<html>to nie jest JSON</html>");
        if (scenariusz.stan === "zerwij") return zadanie.socket.destroy();
        return odpowiedz(zadanie, wynik, 200, stan);
      case "/api/procesy/porzadek":
        licznik.porzadek = (licznik.porzadek || 0) + 1;
        licznik.ostatniePorzadek = cialo;
        if (scenariusz.porzadek === "blad") return odpowiedz(zadanie, wynik, 502, { ok: false, kod: "serwer-niedostepny", komunikat: "Brak połączenia SSH z serwerem danaco-server." });
        if (scenariusz.porzadek === "zerwij") return zadanie.socket.destroy();
        if (scenariusz.porzadek === "pusty") return odpowiedz(zadanie, wynik, 200, Object.assign({}, porzadekProbny, { grupy: [], projekty: [], podsumowanie: { grupy: 0, pozostalosci: { grupy: 0, procesy: 0, pamiec_b: 0 }, bezczynne: 0 } }));
        return odpowiedz(zadanie, wynik, 200, Object.assign({ ok: true }, porzadekProbny));
      case "/api/dostep/sprawdz":
        licznik.dostep = (licznik.dostep || 0) + 1;
        if (scenariusz.dostep === "blad") return odpowiedz(zadanie, wynik, 500, { ok: false, kod: "blad-wykonania", komunikat: "Nie udało się sprawdzić dostępu." });
        return odpowiedz(zadanie, wynik, 200, { ok: true, serwer: cialo && cialo.serwer, dostep: Object.assign({}, DOSTEP_PROBNY[scenariusz.dostep] || DOSTEP_PROBNY.roznice, { serwer: cialo && cialo.serwer }) });
      case "/api/zadania/szczegoly":
        licznik.szczegolyZadania = (licznik.szczegolyZadania || 0) + 1;
        licznik.ostatnieSzczegolyZadania = cialo;
        if (scenariusz.zadania === "blad") return odpowiedz(zadanie, wynik, 502, { ok: false, kod: "serwer-niedostepny", komunikat: "Brak połączenia SSH z serwerem danaco-server." });
        if (scenariusz.zadania === "nieznane") return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "zadanie-nieznane", komunikat: "Zadania nie ma na tym serwerze." });
        if (scenariusz.zadania === "zerwij") return zadanie.socket.destroy();
        return odpowiedz(zadanie, wynik, 200, szczegolyZadania(cialo));
      case "/api/zarzadzanie/odczyt": {
        licznik.odczytyZarzadzania = (licznik.odczytyZarzadzania || 0) + 1;
        licznik.ostatniOdczytZarzadzania = cialo;
        if (scenariusz.zarzadzanie === "blad") return odpowiedz(zadanie, wynik, 502, { ok: false, kod: "serwer-niedostepny", komunikat: "Brak połączenia SSH z serwerem danaco-server." });
        if (scenariusz.zarzadzanie === "zerwij") return zadanie.socket.destroy();
        const dane = odczytZarzadzania(cialo);
        return odpowiedz(zadanie, wynik, dane.ok ? 200 : 400, dane);
      }
      case "/api/akcje/przygotuj":
        licznik.przygotuj += 1;
        licznik.ostatniePrzygotowanie = cialo;
        if (scenariusz.przygotuj === "ok") return odpowiedz(zadanie, wynik, 200, przygotowanie(cialo));
        if (scenariusz.przygotuj === "smieci") return odpowiedz(zadanie, wynik, 502, "<html>Bad gateway</html>");
        if (scenariusz.przygotuj === "zerwij") return zadanie.socket.destroy();
        return odpowiedz(zadanie, wynik, 409, { ok: false, kod: scenariusz.przygotuj, komunikat: `Komunikat usługi dla kodu ${scenariusz.przygotuj}.` });
      case "/api/akcje/wykonaj":
        licznik.ostatnieWykonanie = { haslo: !!(cialo && cialo.haslo), autoryzacja: zadanie.headers.authorization || null };
        licznik.wykonania = (licznik.wykonania || []).concat([{ akcja: akcjeTokenow[cialo.token] || null, cel: celeTokenow[cialo.token] || null, kolejka: kolejkiTokenow[cialo.token] || null, tryb: cialo.tryb || null }]);
        return wykonanie(zadanie, wynik, cialo);
      case "/api/sesja/zaloguj":
        licznik.zaloguj += 1;
        if (cialo && cialo.haslo === "zablokowane") return odpowiedz(zadanie, wynik, 423, { ok: false, kod: "haslo-zablokowane", komunikat: "Logowanie jest zablokowane po 5 błędnych hasłach. Ustaw nowe hasło linkiem z e-maila albo przez „Nie pamiętam hasła”." });
        if (cialo && cialo.haslo === "dobre") return odpowiedz(zadanie, wynik, 200, { ok: true, krok: "drugi", logowanie: "wstepne-" + licznik.zaloguj, klucz_dostepu: null, kod_email: true, email: "w***l@example.pl" });
        return odpowiedz(zadanie, wynik, 403, { ok: false, kod: "zle-haslo", komunikat: "Nieprawidłowe hasło." });
      case "/api/sesja/kod/wyslij":
        licznik.kodWyslany = (licznik.kodWyslany || 0) + 1;
        return odpowiedz(zadanie, wynik, 200, { ok: true, email: "w***l@example.pl" });
      case "/api/sesja/kod":
        if (cialo && cialo.kod === "123456") return odpowiedz(zadanie, wynik, 200, { ok: true, sesja: "sesja-" + licznik.zaloguj, bezczynnosc_s: 3600 });
        return odpowiedz(zadanie, wynik, 403, { ok: false, kod: "kod-zly", komunikat: "Kod jest nieprawidłowy." });
      case "/api/sesja/reset/kod":
        licznik.reset = (licznik.reset || 0) + 1;
        return odpowiedz(zadanie, wynik, 200, { ok: true, logowanie: "reset-1", klucz_dostepu: null, email: "w***l@example.pl" });
      case "/api/sesja/reset/bilet":
        licznik.bilet = (licznik.bilet || 0) + 1;
        if (cialo && cialo.bilet === "bilet-1") return odpowiedz(zadanie, wynik, 200, { ok: true, logowanie: "reset-bilet", klucz_dostepu: null, bez_kodu: true });
        return odpowiedz(zadanie, wynik, 410, { ok: false, kod: "bilet-niewazny", komunikat: "Link do zmiany hasła wygasł albo został już użyty. Wybierz „Nie pamiętam hasła”." });
      case "/api/sesja/reset":
        if (cialo && cialo.logowanie === "reset-bilet" && cialo.kod === null && typeof cialo.nowe === "string" && cialo.nowe.length >= 8) return odpowiedz(zadanie, wynik, 200, { ok: true, sesja: "sesja-reset", bezczynnosc_s: 3600 });
        if (cialo && cialo.kod === "123456" && typeof cialo.nowe === "string" && cialo.nowe.length >= 8) return odpowiedz(zadanie, wynik, 200, { ok: true, sesja: "sesja-reset", bezczynnosc_s: 3600 });
        return odpowiedz(zadanie, wynik, 403, { ok: false, kod: "kod-zly", komunikat: "Kod jest nieprawidłowy." });
      case "/api/profil":
        return odpowiedz(zadanie, wynik, 200, { ok: true, email: "wlasciciel@example.pl", urzadzenia: [{ id: "u1", nazwa: "Komputer z Windows", dodano: "2026-10-06T19:00:00Z", ostatnio: null }], sesje: [{ id: "s1", zrodlo: "10.77.0.10", utworzono: "2026-10-06T19:00:00Z", ostatnio: "2026-10-06T19:10:00Z", opis: "", biezaca: true }, { id: "s2", zrodlo: "178.43.193.50", utworzono: "2026-10-06T18:00:00Z", ostatnio: "2026-10-06T18:10:00Z", opis: "", biezaca: false }], dodawanie_urzadzen: scenariusz.dodawanieUrzadzen === true });
      case "/api/profil/urzadzenie/opcje":
        return odpowiedz(zadanie, wynik, 200, { ok: true, opcje: {
          challenge: "AAECAwQFBgcICQoLDA0ODw", rp: { id: "localhost", name: "Stan serwerów Danaco" },
          user: { id: "ZGFuYWNvLXdsYXNjaWNpZWw", name: "wlasciciel@example.pl", displayName: "Właściciel" },
          pubKeyCredParams: [{ type: "public-key", alg: -7 }, { type: "public-key", alg: -257 }],
          authenticatorSelection: { residentKey: "preferred", userVerification: "required" }, attestation: "none",
          excludeCredentials: kluczeUrzadzen.map((id) => ({ type: "public-key", id })), timeout: 60000,
        } });
      case "/api/profil/urzadzenie":
        if (!cialo || !cialo.odpowiedz || typeof cialo.odpowiedz.id !== "string") return odpowiedz(zadanie, wynik, 400, { ok: false, kod: "klucz-niepoprawny", komunikat: "Brak odpowiedzi uwierzytelniacza." });
        licznik.urzadzenia = (licznik.urzadzenia || 0) + 1;
        kluczeUrzadzen.push(cialo.odpowiedz.id);
        return odpowiedz(zadanie, wynik, 200, { ok: true, urzadzenie: { id: cialo.odpowiedz.id, nazwa: cialo.nazwa, dodano: "2026-10-07T10:00:00Z" } });
      case "/api/profil/haslo":
        licznik.zmianaHasla = cialo;
        if (cialo && cialo.obecne === "dobre") return odpowiedz(zadanie, wynik, 200, { ok: true, wylogowane: 1 });
        return odpowiedz(zadanie, wynik, 403, { ok: false, kod: "zle-haslo", komunikat: "Nieprawidłowe hasło." });
      case "/api/profil/email/kod":
        licznik.emailKod = cialo;
        if (!cialo || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cialo.email || "")) return odpowiedz(zadanie, wynik, 400, { ok: false, kod: "email-niepoprawny", komunikat: "Podaj poprawny adres e-mail." });
        return odpowiedz(zadanie, wynik, 200, { ok: true, email: cialo.email });
      case "/api/profil/email":
        licznik.emailZmiana = cialo;
        if (cialo && cialo.kod === "123456") return odpowiedz(zadanie, wynik, 200, { ok: true });
        return odpowiedz(zadanie, wynik, 403, { ok: false, kod: "kod-zly", komunikat: "Kod jest nieprawidłowy." });
      case "/api/profil/sesja/wyloguj":
        licznik.wylogowanaSesja = cialo && cialo.id;
        return odpowiedz(zadanie, wynik, 200, { ok: true });
      case "/api/profil/powiadomienia":
        return odpowiedz(zadanie, wynik, 200, { ok: true, dostepne: true, klucz_publiczny: KLUCZ_PUBLICZNY_PROBNY, urzadzenia: urzadzeniaPush });
      case "/api/profil/powiadomienia/subskrypcja": {
        const adres = cialo && cialo.subskrypcja && cialo.subskrypcja.endpoint;
        if (typeof adres !== "string" || !adres.startsWith("https://")) return odpowiedz(zadanie, wynik, 400, { ok: false, kod: "subskrypcja-niepoprawna", komunikat: "Przeglądarka podała niepoprawne dane powiadomień." });
        licznik.subskrypcja = cialo;
        const idPush = crypto.createHash("sha256").update(adres).digest("hex").slice(0, 24);
        urzadzeniaPush = urzadzeniaPush.filter((u) => u.id !== idPush).concat([{ id: idPush, nazwa: cialo.nazwa, dodano: "2026-10-07T10:00:00Z", ostatnio: null }]);
        return odpowiedz(zadanie, wynik, 200, { ok: true, id: idPush });
      }
      case "/api/profil/powiadomienia/usun":
        licznik.usunietePowiadomienia = cialo && cialo.id;
        urzadzeniaPush = urzadzeniaPush.filter((u) => u.id !== (cialo && cialo.id));
        return odpowiedz(zadanie, wynik, 200, { ok: true });
      case "/api/profil/powiadomienia/proba":
        licznik.proba = (licznik.proba || 0) + 1;
        if (!urzadzeniaPush.length) return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma", komunikat: "Powiadomienia nie są włączone na żadnym urządzeniu." });
        return odpowiedz(zadanie, wynik, 200, { ok: true, wyslano: urzadzeniaPush.length, usunieto: 0, bledy: [] });
      case "/api/sesja/wyloguj":
        licznik.wyloguj += 1;
        return odpowiedz(zadanie, wynik, 200, { ok: true });
      case "/api/serwery/dodawanie":
        return odpowiedz(zadanie, wynik, 200, { ok: true, dodawanie: postepDodawania() });
      case "/api/serwery/dodaj":
        licznik.dodanie = cialo;
        if (!cialo || !/^[a-z][a-z0-9-]{1,40}$/.test(cialo.nazwa || "")) return odpowiedz(zadanie, wynik, 400, { ok: false, kod: "nazwa-niepoprawna", komunikat: "Nazwa może zawierać tylko małe litery, cyfry i myślniki (np. danaco-backup)." });
        dodawanie = { nazwa: cialo.nazwa, adres: cialo.adres, konto: cialo.konto, etap: "dostep", wynik: "trwa", kod: null, komunikat: null, klucz_publiczny: null };
        return odpowiedz(zadanie, wynik, 200, { ok: true, dodawanie });
      case "/api/serwery/usun":
        licznik.usuniety = cialo && cialo.nazwa;
        return odpowiedz(zadanie, wynik, 200, { ok: true });
      case "/api/pliki/lista": {
        const s = cialo && cialo.sciezka;
        if (odmowaKopii(zadanie, wynik, s)) return;
        if (!Array.isArray(pliki[s])) return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma", komunikat: `Nie ma ${s}.` });
        const wpisy = pliki[s].map((n) => wpisPliku(s, n)).sort((a, b) => (a.typ === "katalog" ? 0 : 1) - (b.typ === "katalog" ? 0 : 1) || a.nazwa.localeCompare(b.nazwa));
        return odpowiedz(zadanie, wynik, 200, oznaczKopie(s, Object.assign({ ok: true, sciezka: s, wpisy, razem: wpisy.length, obcieto: false }, s.startsWith("/danaco-nexus/danaco-trash/") ? { kosz: true } : {})));
      }
      case "/api/pliki/tekst": {
        const s = cialo && cialo.sciezka;
        if (odmowaKopii(zadanie, wynik, s)) return;
        if (edytorStub.duzy.ma(s)) return odpowiedz(zadanie, wynik, 413, { ok: false, kod: "za-duzy", komunikat: "Plik jest za duży do edycji na stronie (limit 2 MiB). Pobierz go." });
        if (pliki.pliki[s] === null) return odpowiedz(zadanie, wynik, 409, { ok: false, kod: "plik-binarny", komunikat: "To nie jest plik tekstowy. Możesz go pobrać." });
        if (typeof pliki.pliki[s] !== "string") return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma", komunikat: `Nie ma ${s}.` });
        return odpowiedz(zadanie, wynik, 200, oznaczKopie(s, Object.assign({ ok: true, sciezka: s, tresc: pliki.pliki[s], zmieniono_ns: String(czasPliku[s] || 1), rozmiar: pliki.pliki[s].length }, s.startsWith("/danaco-nexus/danaco-trash/") ? { kosz: true } : {}, s.startsWith("/etc/sudoers") ? { krytyczny: true } : {})));
      }
      case "/api/pliki/zapisz": {
        const s = cialo.sciezka;
        licznik.proby = (licznik.proby || 0) + 1;
        if (s.startsWith("/etc/sudoers")) {
          if (/BŁĄD/.test(cialo.tresc)) return odpowiedz(zadanie, wynik, 422, { ok: false, kod: "walidacja-nieudana", komunikat: "Program visudo odrzucił zmianę (kod 1); plik nie został zapisany.\n/tmp/sudoers: błąd składni w wierszu 1" });
        }
        if (cialo.zmieniono_ns !== null && cialo.zmieniono_ns !== String(czasPliku[s] || 1)) return odpowiedz(zadanie, wynik, 409, { ok: false, kod: "plik-zmieniony", komunikat: "Plik zmienił się po otwarciu. Otwórz go ponownie, żeby nie nadpisać zmian." });
        const nowy = !(s in pliki.pliki);
        pliki.pliki[s] = cialo.tresc;
        czasPliku[s] = (czasPliku[s] || 1) + 1;
        const katalog = s.slice(0, s.lastIndexOf("/")) || "/";
        if (nowy) pliki[katalog].push(s.slice(s.lastIndexOf("/") + 1));
        licznik.zapis = cialo;
        return odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: s, zmieniono_ns: String(czasPliku[s]), rozmiar: cialo.tresc.length });
      }
      case "/api/pliki/katalog": {
        const s = cialo.sciezka;
        const katalog = s.slice(0, s.lastIndexOf("/")) || "/";
        pliki[s] = [];
        pliki[katalog].push(s.slice(s.lastIndexOf("/") + 1));
        return odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: s });
      }
      case "/api/pliki/nazwa": {
        const s = cialo.sciezka;
        const katalog = s.slice(0, s.lastIndexOf("/")) || "/";
        const stara = s.slice(s.lastIndexOf("/") + 1);
        pliki[katalog] = pliki[katalog].map((n) => (n === stara ? cialo.nowa : n));
        const nowa = (katalog === "/" ? "" : katalog) + "/" + cialo.nowa;
        kopiujDrzewo(s, nowa);
        usunBezRodzica(s);
        dopiszHistorie([s, nowa], "pliki-nazwa", { z: s, do: nowa });
        return odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: nowa });
      }
      case "/api/pliki/usun": {
        const s = cialo.sciezka;
        if (s.startsWith("/etc/caddy/") && !cialo.trwale) return odpowiedz(zadanie, wynik, 409, { ok: false, kod: "bez-kosza", komunikat: `${s} nie trafi do kosza na tym serwerze — usunięcie byłoby trwałe.` });
        const katalog = s.slice(0, s.lastIndexOf("/")) || "/";
        pliki[katalog] = pliki[katalog].filter((n) => n !== s.slice(s.lastIndexOf("/") + 1));
        licznik.usunietyPlik = s;
        dopiszHistorie([s], "pliki-usun", { z: s, trwale: !!cialo.trwale });
        return odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: s, kosz: !cialo.trwale });
      }
      case "/api/pliki/pobierz":
        if (cialo.podglad) { licznik.podglad = cialo.sciezka; return odpowiedz(zadanie, wynik, 200, { ok: true, token: "token-podgladu" }); }
        licznik.pobierany = cialo.sciezka;
        return odpowiedz(zadanie, wynik, 200, { ok: true, token: "token-pobrania" });
      case "/api/pliki/wlasciwosci": {
        (licznik.wlasciwosci = licznik.wlasciwosci || []).push(cialo.sciezka);
        if (odmowaKopii(zadanie, wynik, cialo.sciezka)) return;
        const opis = opisWlasciwosci(cialo.sciezka);
        if (opis) oznaczKopie(cialo.sciezka, opis);
        if (scenariusz.wlasciwosci === "blad") return odpowiedz(zadanie, wynik, 403, { ok: false, kod: "brak-dostepu", komunikat: `Brak dostępu do ${cialo.sciezka}.` });
        return opis ? odpowiedz(zadanie, wynik, 200, Object.assign({ ok: true }, opis)) : odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma", komunikat: `Nie ma ${cialo.sciezka}.` });
      }
      case "/api/pliki/wlasciwosci/rozmiar": {
        licznik.rozmiarKatalogu = (licznik.rozmiarKatalogu || 0) + 1;
        if (scenariusz.rozmiar === "blad") return odpowiedz(zadanie, wynik, 504, { ok: false, kod: "blad-wykonania", komunikat: "Serwer danaco-nexus nie odpowiedział na czas." });
        const liczby = policzDrzewo(cialo.sciezka);
        const czesciowy = scenariusz.rozmiar === "czesciowy";
        return odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: cialo.sciezka, rozmiar_b: 123456 + liczby.pliki, na_dysku_b: 262144, pliki: liczby.pliki, katalogi: liczby.katalogi - 1, dowiazania: 1, inne: 0,
          pominiete_montowania: czesciowy ? 1 : 0, bledy: 0, przerwane: czesciowy, powod: czesciowy ? "limit-czasu" : null, czas_s: czesciowy ? 30 : 0.1 });
      }
      case "/api/pliki/wlasciwosci/suma": {
        licznik.suma = (licznik.suma || 0) + 1;
        if (scenariusz.suma === "blad") return odpowiedz(zadanie, wynik, 413, { ok: false, kod: "za-duzy", komunikat: "Plik jest za duży, żeby policzyć sumę na stronie (limit 4 GiB)." });
        const tresc = pliki.pliki[cialo.sciezka] || "";
        return odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: cialo.sciezka, sha256: require("crypto").createHash("sha256").update(tresc).digest("hex"), rozmiar_b: tresc.length, czas_s: 0.1, zmienil_sie: scenariusz.suma === "zmieniony" });
      }
      case "/api/pliki/historia": {
        licznik.historia = (licznik.historia || 0) + 1;
        if (scenariusz.historia === "blad") return odpowiedz(zadanie, wynik, 500, { ok: false, kod: "blad-wykonania", komunikat: "Wewnętrzny błąd." });
        const wpisy = pliki.historia.filter((w) => w.sciezki.includes(cialo.sciezka)).map(({ sciezki: _pomijane, ...reszta }) => reszta);
        return odpowiedz(zadanie, wynik, 200, { ok: true, wpisy });
      }
      case "/api/pliki/przenies":
      case "/api/pliki/kopiuj":
      case "/api/pliki/spakuj": {
        const rodzaj = adresBezZapytania.slice(adresBezZapytania.lastIndexOf("/") + 1);
        (licznik.operacjeNaWpisie = licznik.operacjeNaWpisie || []).push(Object.assign({ rodzaj }, cialo));
        const wykonaj = () => {
          const [status, tresc] = operacjaNaWpisie(rodzaj, cialo);
          if (status === 200 && tresc.status !== "konflikt" && !Array.isArray(cialo.nazwy)) dopiszHistorie([cialo.sciezka, tresc.cel], "pliki-" + rodzaj, { z: cialo.sciezka, do: tresc.cel });
          odpowiedz(zadanie, wynik, status, tresc);
        };
        return scenariusz.opoznienieOperacji ? setTimeout(wykonaj, scenariusz.opoznienieOperacji) : wykonaj();
      }
      case "/api/pliki/uprawnienia/odczyt":
        return odpowiedz(zadanie, wynik, 200, { ok: true, wpisy: cialo.sciezki.map(opisUprawnien), konta: ["root", "admin", "agent"], grupy: ["root", "danaco-projekty", "danaco-admini"] });
      case "/api/pliki/uprawnienia/podglad": {
        const liczby = cialo.rekurencja ? policzDrzewo(cialo.sciezka) : (Array.isArray(pliki[cialo.sciezka]) ? { pliki: 0, katalogi: 1 } : { pliki: 1, katalogi: 0 });
        const przed = opisUprawnien(cialo.sciezka);
        const migawka = (w, g, o) => ({ wlasciciel: w, grupa: g, prawa: "0" + o });
        const token = "token-podgladu-" + (licznik.tokenyUprawnien = (licznik.tokenyUprawnien || 0) + 1);
        const { token_podgladu: _pomijany, ...parametry } = cialo;
        pliki.tokenyUprawnien[token] = JSON.stringify(parametry);
        const uwagi = cialo.prawa === "777" ? [{ kod: "bity-specjalne-zdjete", liczba: 1, przyklady: [cialo.sciezka] }] : [];
        return odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: cialo.sciezka, rekurencja: !!cialo.rekurencja, wpisy: liczby, do_zmiany: liczby, niepelny: false, ino: 7, dev: 1, uwagi,
          pominiete: { dowiazania: cialo.rekurencja ? 1 : 0, twarde_dowiazania: cialo.rekurencja ? 2 : 0, inne_systemy: 0, chronione: 0, specjalne: 0, zbyt_gleboko: 0 },
          bylo: migawka(przed.wlasciciel, przed.grupa, przed.oktalnie), bedzie: migawka(cialo.wlasciciel || przed.wlasciciel, cialo.grupa || przed.grupa, cialo.prawa || przed.oktalnie),
          ostrzezenia: ostrzezeniaUprawnien(cialo.sciezka), token_podgladu: token, wazny_s: 300 });
      }
      case "/api/pliki/uprawnienia/ustaw": {
        (licznik.uprawnienia = licznik.uprawnienia || []).push(cialo);
        const { token_podgladu: token, ...parametry } = cialo;
        const zapisany = pliki.tokenyUprawnien[token];
        delete pliki.tokenyUprawnien[token];
        if (zapisany !== JSON.stringify(parametry)) return odpowiedz(zadanie, wynik, 409, { ok: false, kod: "podglad-niewazny", komunikat: "Podgląd wygasł albo zmiany różnią się od podglądu. Pokaż zmiany jeszcze raz." });
        const przed = opisUprawnien(cialo.sciezka);
        const stan = pliki.uprawnienia[cialo.sciezka] = Object.assign({ wlasciciel: przed.wlasciciel, grupa: przed.grupa, oktalnie: przed.oktalnie, acl: przed.acl.wpisy }, pliki.uprawnienia[cialo.sciezka]);
        if (cialo.wlasciciel) stan.wlasciciel = cialo.wlasciciel;
        if (cialo.grupa) stan.grupa = cialo.grupa;
        if (cialo.prawa) stan.oktalnie = cialo.prawa;
        for (const o of cialo.acl || []) {
          stan.acl = stan.acl.filter((e) => !(e.rodzaj === o.rodzaj && e.nazwa === o.nazwa));
          if (o.dzialanie === "ustaw") stan.acl.push({ rodzaj: o.rodzaj, nazwa: o.nazwa, prawa: o.prawa });
        }
        const liczby = cialo.rekurencja ? policzDrzewo(cialo.sciezka) : (Array.isArray(pliki[cialo.sciezka]) ? { pliki: 0, katalogi: 1 } : { pliki: 1, katalogi: 0 });
        const jest = opisUprawnien(cialo.sciezka);
        const bledy = cialo.rekurencja && cialo.zawartosc && cialo.zawartosc.prawa_plikow === "600" ? [{ sciezka: cialo.sciezka + "/glowny.txt", kod: "eperm", komunikat: "Operacja niedozwolona" }] : [];
        const wolno = cialo.sciezka.endsWith("notatki.txt") ? 1500 : 0;
        return setTimeout(() => odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: cialo.sciezka, rekurencja: !!cialo.rekurencja, wpisy: liczby, zmieniono: liczby, bledy, liczba_bledow: bledy.length,
          pominiete: { dowiazania: 0, twarde_dowiazania: 0, inne_systemy: 0, chronione: 0, specjalne: 0, zbyt_gleboko: 0 }, niepelny: false, uwagi: [],
          dziennik_cofania: "/danaco-nexus/danaco-services/logs/danaco-diagnostic/production/uprawnienia-cofanie-probne.jsonl",
          bylo: { wlasciciel: przed.wlasciciel, grupa: przed.grupa, prawa: "0" + przed.oktalnie }, jest: { wlasciciel: jest.wlasciciel, grupa: jest.grupa, prawa: "0" + jest.oktalnie } }), wolno);
      }
      case "/api/pliki/szukaj": {
        licznik.szukanie = cialo;
        const wyniki = Object.keys(pliki.pliki).filter((s) => s.startsWith(cialo.sciezka === "/" ? "/" : cialo.sciezka + "/") && s.slice(s.lastIndexOf("/") + 1).toLowerCase().includes(cialo.wzor.toLowerCase()))
          .map((s) => Object.assign(wpisPliku(s.slice(0, s.lastIndexOf("/")) || "/", s.slice(s.lastIndexOf("/") + 1)), { sciezka: s }));
        return odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: cialo.sciezka, wzor: cialo.wzor, wyniki, przerwane: false });
      }
      case "/api/kopie/punkt/stan":
        licznik.stanPunktu = (licznik.stanPunktu || 0) + 1;
        return odpowiedz(zadanie, wynik, 200, { ok: true, zamontowany: widokZamontowanejKopii(), bezczynnosc_s: 900, katalog: KORZEN_KOPII });
      case "/api/kopie/punkt/montuj": {
        (licznik.montowania = licznik.montowania || []).push(cialo);
        const punkt = punktKopii(cialo.id);
        const wykonaj = () => {
          if (scenariusz.kopie === "fuse") return odpowiedz(zadanie, wynik, 502, { ok: false, kod: "fuse-niezgodny", komunikat: "Agent Veeam nie zamontuje punktu: serwer ma bibliotekę FUSE w wersji 3.18, a agent oczekuje 3.16. Potrzebna jest zgodna biblioteka FUSE dla agenta Veeam; do tego czasu punktu nie da się przeglądać." });
          if (!punkt) return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma-punktu", komunikat: "Takiej wersji kopii (restore pointu) już nie ma. Odśwież listę." });
          if (punkt.uszkodzony) return odpowiedz(zadanie, wynik, 409, { ok: false, kod: "punkt-uszkodzony", komunikat: "Ten restore point jest oznaczony jako uszkodzony, więc nie można go zamontować." });
          if (zamontowanaKopia && zamontowanaKopia.id !== punkt.id) return odpowiedz(zadanie, wynik, 409, { ok: false, kod: "inny-punkt-zamontowany", komunikat: "Na tym serwerze jest już zamontowany inny punkt kopii. Odmontuj go, żeby zamontować ten." });
          if (!zamontowanaKopia) zamontujKopie(punkt);
          return odpowiedz(zadanie, wynik, 200, { ok: true, status: "zamontowano", czas_montowania_s: 0.2, zamontowany: widokZamontowanejKopii(), bezczynnosc_s: 900, katalog: KORZEN_KOPII });
        };
        return scenariusz.opoznienieMontowania ? setTimeout(wykonaj, scenariusz.opoznienieMontowania) : wykonaj();
      }
      case "/api/kopie/punkt/odmontuj": {
        licznik.odmontowania = (licznik.odmontowania || 0) + 1;
        const bylo = zamontowanaKopia;
        odmontujKopie();
        return odpowiedz(zadanie, wynik, 200, { ok: true, status: bylo ? "odmontowano" : "nie-bylo", punkt: bylo && bylo.id, utworzono: bylo && bylo.utworzono });
      }
      case "/api/kopie/punkt/przywroc/podglad": {
        (licznik.planyPrzywracania = licznik.planyPrzywracania || []).push(cialo);
        const [status, tresc] = planKopii(cialo);
        return odpowiedz(zadanie, wynik, status, tresc);
      }
      case "/api/kopie/punkt/przywroc": {
        (licznik.przywracania = licznik.przywracania || []).push(cialo);
        const wykonaj = () => {
          const [status, tresc] = przywrocZKopii(cialo);
          odpowiedz(zadanie, wynik, status, tresc);
        };
        return scenariusz.opoznieniePrzywracania ? setTimeout(wykonaj, scenariusz.opoznieniePrzywracania) : wykonaj();
      }
      case "/api/kopie/punkt/porownaj": {
        (licznik.porownania = licznik.porownania || []).push(cialo);
        const [status, tresc] = porownajZKopia(cialo);
        return odpowiedz(zadanie, wynik, status, tresc);
      }
      case "/_kopia-wygasla":
        odmontujKopie();
        return odpowiedz(zadanie, wynik, 200, { ok: true });
      case "/api/kosz/lista":
        licznik.listaKosza = (licznik.listaKosza || 0) + 1;
        if (scenariusz.kosz === "brak-kosza") return odpowiedz(zadanie, wynik, 200, { ok: true, dostepny: false, wpisy: [], korzenie: [] });
        if (scenariusz.kosz === "pusty") return odpowiedz(zadanie, wynik, 200, { ok: true, dostepny: true, wpisy: [], korzenie: ["/danaco-nexus/danaco-trash"], teraz: new Date().toISOString() });
        return odpowiedz(zadanie, wynik, 200, { ok: true, dostepny: true, wpisy: wpisyKosza, obcieto: false, korzenie: ["/danaco-nexus/danaco-trash"], teraz: new Date().toISOString(), nastepne_czyszczenie: wpisyKosza[0] ? wpisyKosza[0].wygasa : null });
      case "/api/kosz/rozmiar": {
        licznik.rozmiaryKosza = cialo.sciezki;
        const rozmiary = {};
        for (const s of cialo.sciezki) rozmiary[s] = s in rozmiaryKatalogowKosza ? rozmiaryKatalogowKosza[s] : null;
        return odpowiedz(zadanie, wynik, 200, { ok: true, rozmiary, przerwane: false });
      }
      case "/api/kosz/przywroc": {
        licznik.przywroc = cialo;
        const wyniki = [];
        for (const sciezka of cialo.wpisy) {
          const wpis = wpisyKosza.find((w) => w.sciezka === sciezka);
          if (!wpis || scenariusz.kosz === "zniknal") {
            wpisyKosza = wpisyKosza.filter((w) => w.sciezka !== sciezka);
            wyniki.push({ wpis: sciezka, status: "zniknal", kod: "wpis-zniknal", komunikat: "Ten wpis już zniknął z kosza — kosz opróżnia się automatycznie." });
            continue;
          }
          let cel = wpis.zrodlo;
          const istnieje = (s) => s in pliki.pliki || Array.isArray(pliki[s]);
          if (istnieje(cel)) {
            const proponowana = wpis.nazwa.replace(/(\.[^.]+)?$/, " (przywrócone 2026-10-07 12-30)$1");
            if (cialo.konflikt === "zapytaj") { wyniki.push({ wpis: sciezka, status: "konflikt", cel, proponowana_nazwa: proponowana }); continue; }
            if (cialo.konflikt === "nowa-nazwa") cel = wpis.katalog_zrodlowy + "/" + proponowana;
          }
          if (wpis.typ === "katalog") pliki[cel] = []; else pliki.pliki[cel] = "przywrócone\n";
          const katalog = cel.slice(0, cel.lastIndexOf("/")) || "/";
          if (Array.isArray(pliki[katalog]) && !pliki[katalog].includes(cel.slice(cel.lastIndexOf("/") + 1))) pliki[katalog].push(cel.slice(cel.lastIndexOf("/") + 1));
          wpisyKosza = wpisyKosza.filter((w) => w.sciezka !== sciezka);
          wyniki.push({ wpis: sciezka, status: "przywrocono", cel });
        }
        return odpowiedz(zadanie, wynik, 200, { ok: true, wyniki });
      }
      case "/api/kosz/usun": {
        licznik.usunietoZKosza = cialo.wpisy;
        const wyniki = cialo.wpisy.map((sciezka) => {
          const wpis = wpisyKosza.find((w) => w.sciezka === sciezka);
          if (!wpis) return { wpis: sciezka, status: "zniknal", kod: "wpis-zniknal", komunikat: "Ten wpis już zniknął z kosza — kosz opróżnia się automatycznie." };
          wpisyKosza = wpisyKosza.filter((w) => w.sciezka !== sciezka);
          return { wpis: sciezka, status: "usunieto", zrodlo: wpis.zrodlo };
        });
        return odpowiedz(zadanie, wynik, 200, { ok: true, wyniki });
      }
      case "/api/kosz/oproznij": {
        licznik.oproznienia = (licznik.oproznienia || []).concat([cialo]);
        if (scenariusz.kosz === "oproznij-odmowa") return odpowiedz(zadanie, wynik, 409, { ok: false, kod: "blad-wykonania", komunikat: "Serwer odmówił opróżnienia kosza — nic nie zostało usunięte." });
        const czesciowo = scenariusz.kosz === "oproznij-czesciowo";
        const obcieto = scenariusz.kosz === "oproznij-obcieto";
        const wyniki = (obcieto ? wpisyKosza.slice(0, -1) : wpisyKosza).map((w, i) => (czesciowo && i === 0
          ? { wpis: w.sciezka, status: "blad", kod: "usuwanie-nieudane", komunikat: `Nie udało się usunąć ${w.nazwa} z kosza.` }
          : { wpis: w.sciezka, status: "usunieto", zrodlo: w.zrodlo }));
        wpisyKosza = czesciowo ? wpisyKosza.slice(0, 1) : (obcieto ? wpisyKosza.slice(-1) : []);
        return odpowiedz(zadanie, wynik, 200, { ok: true, wyniki, obcieto });
      }
      case "/api/sesja/aktywnosc":
        licznik.aktywnosc += 1;
        return odpowiedz(zadanie, wynik, 200, { ok: true });
      default:
        return odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma", komunikat: "Nie ma takiej ścieżki." });
    }
  });
}).listen(nasluch.startsWith("fd:") ? { fd: Number(nasluch.slice(3)) } : { port: Number(nasluch), host: "127.0.0.1" });
