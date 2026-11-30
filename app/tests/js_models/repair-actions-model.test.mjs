// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy modelu napraw z karty alarmu (bez DOM): cele akcji z alarmu i stanu serwera, odczyty wyboru, kontekst okna i kroki po naprawie.
import { test } from "node:test";
import assert from "node:assert/strict";
import { COFNIECIA, OKNA, PROG_KOSZA_B, kontekstNaprawy, krokiPoNaprawie, planNaprawy } from "../../template/components/repair-actions/repair-actions-model.js";

const brakWyboru = () => ({ dane: null, blad: null });
const wybory = (mapa) => (serwer, odczyt) => mapa[serwer + "|" + odczyt] || { dane: null, blad: null };
const klucze = (plan) => plan.pozycje.map((p) => p.klucz);
const przyciski = (plan) => plan.pozycje.filter((p) => p.akcja);

test("kopia: brak katalogu migawek w alarmie daje naprawę katalogu, inaczej uruchomienie zadania", () => {
  const st = { kopie: { zadania: [{ nazwa: "zadanie-14d" }] } };
  const katalog = { id: "kopie:brak:krytyczny", tekst: "Ostatnia próba nie udała się: nie ma katalogu pamięci różnicowej kopii (/danaco-nexus/danaco-cache/system/backup-snapshots)." };
  const plan = planNaprawy(katalog, "danaco-nexus", st, brakWyboru);
  assert.deepEqual(przyciski(plan).map((p) => [p.akcja, p.cel]), [["veeam-difference-storage-create", { katalog: "/danaco-nexus/danaco-cache/system/backup-snapshots" }]]);
  assert.deepEqual(plan.pozycje[0].dodatkowe, [{ akcja: "veeam-job-start", cel: { zadanie: "zadanie-14d" }, tekst: "Przygotuj uruchomienie kopii" }]);
  const zwykla = planNaprawy({ id: "kopie:nieudana:ostrzezenie", tekst: "Ostatnia próba nie udała się: Gateway is not available." }, "danaco-nexus", st, brakWyboru);
  assert.deepEqual(przyciski(zwykla).map((p) => [p.akcja, p.cel]), [["veeam-job-start", { zadanie: "zadanie-14d" }]]);
});

test("kopia: bez zadania w stanie nie ma przycisku", () => {
  assert.deepEqual(planNaprawy({ id: "kopie:brak:krytyczny", tekst: "x" }, "danaco-nexus", { kopie: { zadania: [] } }, brakWyboru).pozycje, []);
  assert.deepEqual(planNaprawy({ id: "kopie:agent:ostrzezenie", tekst: "x" }, "danaco-nexus", {}, brakWyboru).pozycje, []);
});

test("zombie: cel z numeru zombie, numeru i czasu startu rodzica; krok dodatkowy tylko gdy rodzic nie odebrał", () => {
  const st = { procesy: { zombie: [{ pid: 922974, nazwa: "sudo", rodzic: { pid: 4000, start: "55555", nazwa: "ccd-cli" } }, { pid: 5, rodzic: null }] } };
  const plan = planNaprawy({ id: "proces:zombie-922974:informacja", cel: 922974 }, "danaco-server", st, brakWyboru);
  const p = przyciski(plan)[0];
  assert.deepEqual([p.akcja, p.cel], ["zombie-reap", { pid: 922974, rodzic_pid: 4000, rodzic_start: "55555" }]);
  const kroki = krokiPoNaprawie(p.akcja, p.dodatkowe);
  assert.deepEqual(kroki({ skutek: "ok", szczegoly: {} }), []);
  assert.deepEqual(kroki({ skutek: "brak", szczegoly: {} }), [{ tekst: "Przygotuj zakończenie programu nadrzędnego", akcja: "zakoncz-proces", cel: { pid: 4000, start: "55555" } }]);
  assert.deepEqual(planNaprawy({ id: "proces:zombie-5:informacja" }, "danaco-server", st, brakWyboru).pozycje, []);
  assert.deepEqual(planNaprawy({ id: "proces:zombie-9:informacja" }, "danaco-server", st, brakWyboru).pozycje, []);
});

test("dysk: sprzątanie z punktem, opróżnienie kosza tylko przy alarmie krytycznym i koszu ponad 10 GiB", () => {
  const ostrzezenie = { id: "dysk:/danaco-nexus:ostrzezenie", poziom: "ostrzezenie", cel: "/danaco-nexus" };
  const duzy = { kosz: { rozmiar_b: PROG_KOSZA_B + 1 } };
  assert.deepEqual(przyciski(planNaprawy(ostrzezenie, "danaco-nexus", duzy, brakWyboru)).map((p) => [p.akcja, p.cel]), [["disk-cleanup-run", { obszar: "wszystkie", punkt: "/danaco-nexus" }]]);
  const krytyczny = { ...ostrzezenie, id: "dysk:/danaco-nexus:krytyczny", poziom: "krytyczny" };
  assert.deepEqual(przyciski(planNaprawy(krytyczny, "danaco-nexus", duzy, brakWyboru)).map((p) => p.akcja), ["disk-cleanup-run", "trash-empty"]);
  assert.deepEqual(przyciski(planNaprawy(krytyczny, "danaco-nexus", { kosz: { rozmiar_b: PROG_KOSZA_B } }, brakWyboru)).map((p) => p.akcja), ["disk-cleanup-run"]);
  assert.deepEqual(przyciski(planNaprawy({ id: "dysk:inody:krytyczny", poziom: "krytyczny", cel: "inody" }, "danaco-nexus", {}, brakWyboru))[0].cel, { obszar: "wszystkie" });
});

test("pamięć podręczna: obszar z klucza kontroli", () => {
  const plan = planNaprawy({ id: "kontrola:disk-usage:pamiec-node-kompilacja:ostrzezenie" }, "danaco-nexus", {}, brakWyboru);
  assert.deepEqual(przyciski(plan).map((p) => [p.akcja, p.cel]), [["disk-cleanup-run", { obszar: "node-kompilacja" }]]);
});

test("zapis na dysk: odczyt wyboru — szukam, błąd, brak procesu, przycisk z celem z propozycji", () => {
  const alarm = { id: "dysk:psi-io_full10:ostrzezenie" };
  assert.deepEqual(klucze(planNaprawy(alarm, "danaco-nexus", {}, brakWyboru)), ["io-szukam"]);
  assert.match(planNaprawy(alarm, "danaco-nexus", {}, wybory({ "danaco-nexus|io-throttle-select": { dane: null, blad: "x" } })).pozycje[0].notatka, /Nie udało się/);
  assert.deepEqual(klucze(planNaprawy(alarm, "danaco-nexus", {}, wybory({ "danaco-nexus|io-throttle-select": { dane: { wybrany: null } } }))), ["io-brak"]);
  const cel = { pid: 300, start: "300", limit_mib: 50, urzadzenie: "/dev/md5" };
  const dane = { wybrany: { nazwa: "rsync", pid: 300, propozycja: { akcja: "io-throttle", cel } } };
  const plan = planNaprawy(alarm, "danaco-nexus", {}, wybory({ "danaco-nexus|io-throttle-select": { dane } }));
  assert.deepEqual(przyciski(plan).map((p) => [p.akcja, p.cel]), [["io-throttle", cel]]);
  assert.match(plan.pozycje[0].opis, /rsync \(PID 300\)/);
});

test("pamięć: propozycja z odczytu wyboru (restart usługi albo zakończenie procesu), tylko dla alarmów braku pamięci", () => {
  const odczyt = (propozycja) => wybory({ "danaco-server|memory-consumer-select": { dane: { wybrany: { propozycja } } } });
  const restart = { akcja: "restart-uslugi", cel: { jednostka: "danaco-analysis.service" }, opis: "Uruchom ponownie usługę danaco-analysis.service" };
  const plan = planNaprawy({ id: "pamiec:dostepna:krytyczny" }, "danaco-server", {}, odczyt(restart));
  assert.deepEqual(przyciski(plan).map((p) => [p.akcja, p.cel, p.tekst]), [["restart-uslugi", { jednostka: "danaco-analysis.service" }, "Przygotuj naprawę: restart usługi"]]);
  const koniec = { akcja: "zakoncz-proces", cel: { pid: 9, start: "1" }, opis: "Zakończ proces x (PID 9)" };
  assert.equal(przyciski(planNaprawy({ id: "pamiec:psi-pamiec_full10:ostrzezenie" }, "danaco-server", {}, odczyt(koniec)))[0].tekst, "Przygotuj naprawę: zakończ proces");
  assert.deepEqual(klucze(planNaprawy({ id: "pamiec:dostepna:krytyczny" }, "danaco-server", {}, brakWyboru)), ["pamiec-szukam"]);
  assert.deepEqual(planNaprawy({ id: "pamiec:oom:informacja" }, "danaco-server", {}, odczyt(koniec)).pozycje, []);
  assert.deepEqual(klucze(planNaprawy({ id: "pamiec:dostepna:krytyczny" }, "danaco-server", {}, wybory({ "danaco-server|memory-consumer-select": { dane: { wybrany: null } } }))), ["pamiec-brak"]);
});

test("konfiguracja: serwer z klucza alarmu i przycisk na każdy obszar; alarmy kont i zarządzanych nie dostają naprawy", () => {
  const alarm = { id: "kontrola:danaco-config:wdrozenie-danaco-nexus-danaco-server-config:krytyczny" };
  const dane = { obszary: [{ obszar: "services/code-cli", plikow: 1 }, { obszar: "systemd", plikow: 2 }] };
  const plan = planNaprawy(alarm, "danaco-server", {}, wybory({ "danaco-nexus|config-deploy-areas": { dane } }));
  assert.equal(plan.serwer, "danaco-nexus");
  assert.deepEqual(przyciski(plan).map((p) => [p.akcja, p.cel]), [["config-deploy-area", { obszar: "services/code-cli" }], ["config-deploy-area", { obszar: "systemd" }]]);
  assert.deepEqual(klucze(planNaprawy(alarm, "danaco-server", {}, wybory({ "danaco-nexus|config-deploy-areas": { dane: { obszary: [] } } }))), ["konfig-brak"]);
  assert.deepEqual(klucze(planNaprawy(alarm, "danaco-server", {}, brakWyboru)), ["konfig-szukam"]);
  for (const id of ["kontrola:danaco-config:wdrozenie-danaco-server-danaco-server-config-konta:krytyczny", "kontrola:danaco-config:wdrozenie-danaco-nexus-danaco-code-cli-config-zarzadzane:krytyczny", "kontrola:danaco-config:commity-danaco-config:krytyczny"]) {
    assert.deepEqual(planNaprawy({ id }, "danaco-server", {}, brakWyboru).pozycje, [], id);
  }
});

test("inne alarmy nie dostają naprawy z tego pakietu", () => {
  for (const id of ["usluga:ssh.service:krytyczny", "zadanie:x.timer:blad:ostrzezenie", "siec:vrack:krytyczny", "kontener:x:ostrzezenie", ""]) {
    assert.deepEqual(planNaprawy({ id }, "danaco-nexus", {}, brakWyboru).pozycje, [], id);
  }
});

test("kontekst okna: tytuł i przycisk z tabeli, serwer, cel i kroki; każda akcja z planu ma opis okna", () => {
  const nastepne = () => [];
  const k = kontekstNaprawy("danaco-nexus", "io-throttle", { pid: 3 }, nastepne);
  assert.deepEqual([k.serwer, k.akcja, k.cel, k.tytul, k.przycisk, k.nastepne], ["danaco-nexus", "io-throttle", { pid: 3 }, "Ograniczyć zapis procesu na dysk?", "Ogranicz zapis", nastepne]);
  assert.equal(k.kicker, "Naprawa");
  assert.ok(k.ryzyko.poziom && k.ryzyko.powod && k.cofniecie && Array.isArray(k.fakty) && Array.isArray(k.ostrzezenia));
  for (const akcja of [...Object.keys(COFNIECIA), ...Object.values(COFNIECIA)]) assert.ok(OKNA[akcja], akcja);
  assert.deepEqual(Object.keys(OKNA).sort(), [
    "config-deploy-area", "config-deploy-restore", "disk-cleanup-restore", "disk-cleanup-run", "io-throttle", "io-throttle-restore", "restart-uslugi", "trash-empty",
    "veeam-difference-storage-create", "veeam-difference-storage-remove", "veeam-job-start", "zakoncz-proces", "zombie-reap",
  ]);
});

test("kroki po naprawie: cofnięcie z przebiegu z wyniku tylko dla akcji z cofnięciem", () => {
  const dane = { szczegoly: { przebieg: "rar-20261021000000-abcdef" } };
  assert.deepEqual(krokiPoNaprawie("disk-cleanup-run")(dane), [{ tekst: "Przygotuj cofnięcie", akcja: "disk-cleanup-restore", cel: { przebieg: "rar-20261021000000-abcdef" } }]);
  assert.deepEqual(krokiPoNaprawie("veeam-job-start")(dane), []);
  assert.deepEqual(krokiPoNaprawie("io-throttle")({ szczegoly: {} }), []);
  assert.deepEqual(krokiPoNaprawie("io-throttle")(null), []);
  const dalej = [{ akcja: "veeam-job-start", cel: { zadanie: "z" }, tekst: "Przygotuj uruchomienie kopii" }, null];
  assert.deepEqual(krokiPoNaprawie("veeam-difference-storage-create", dalej)(dane).map((k) => k.akcja), ["veeam-job-start", "veeam-difference-storage-remove"]);
});

test("kontekst nie zawiera funkcji poza krokami i można go serializować do opisu okna", () => {
  const k = kontekstNaprawy("danaco-server", "trash-empty", {});
  assert.equal(JSON.stringify(k).includes("function"), false);
  assert.equal(k.nastepne, undefined);
});
