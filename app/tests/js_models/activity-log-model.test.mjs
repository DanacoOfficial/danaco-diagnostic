// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy logiki strony „Historia czynności” bez DOM: filtry w adresie, zapytanie do usługi, nazwy, wyniki, odnośniki cofnięcia i wiersze CSV.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/components/activity-log/activity-log-model.js";

const NAZWY = { "restart-uslugi": "Ponowne uruchomienie usługi", "pliki-zapisz": "Zapis pliku", "pliki-usun": "Usunięcie do kosza", "kosz-przywroc": "Przywrócenie z kosza" };

const ADRESY = {
  obszar: (n, id) => "#/serwer/" + n + "/" + id, konfiguracja: (n) => "#/serwer/" + n + "/konfiguracja", danacoConfig: (k) => "#/danaco-config" + (k ? "/" + k : ""),
  wydania: () => "#/wydania", drukarka: (k) => "#/drukarka/" + k, usluga: (n, j) => "#/serwer/" + n + "/uslugi/" + j, kontener: (n, k) => "#/serwer/" + n + "/kontenery/" + k,
  katalog: (n, s) => "#/serwer/" + n + "/pliki" + s.slice(0, s.lastIndexOf("/")),
};

function wpis(poprawki) {
  return Object.assign({
    id: "danaco-nexus:0123456789abcdef", time: "2026-10-21T08:05:25Z", server: "danaco-server", actor: "owner", source: "repair", action: "restart-uslugi", target: "a.service",
    result: "ok", details: { zdarzenie: "wykonanie", wynik: "ok", komunikat: "Usługa uruchomiona ponownie.", adres: "10.77.0.10", cel: { jednostka: "a.service" } }, undo_ref: null,
  }, poprawki);
}

test("filtr z adresu: tylko znane nazwy i poprawne wartości, reszta wraca do pustych", () => {
  const f = m.czynnosciFiltrZAdresu("serwer=danaco-server&rodzaj=file&wynik=denied&osoba=server%3Adanaco-nexus&od=2026-10-01&do=2026-10-21&q=restart&sortuj=action&kierunek=asc&strona=3&na_stronie=100&panel=danaco-nexus%3Aabc");
  assert.deepEqual(f, { serwer: "danaco-server", rodzaj: "file", wynik: "denied", osoba: "server:danaco-nexus", od: "2026-10-01", do: "2026-10-21", q: "restart", sortuj: "action", kierunek: "asc", strona: "3", na_stronie: "100", panel: "danaco-nexus:abc" });
  assert.deepEqual(m.czynnosciFiltrZAdresu(""), m.CZYNNOSCI_FILTR_PUSTY);
  assert.deepEqual(m.czynnosciFiltrZAdresu("serwer=../etc&rodzaj=zly&wynik=dobry&osoba=a b&od=wczoraj&sortuj=kolor&kierunek=bok&strona=0&na_stronie=999&q=" + "x".repeat(101)), m.CZYNNOSCI_FILTR_PUSTY);
});

test("filtr z adresu: odwrócony zakres dat i nieistniejąca data są odrzucane", () => {
  const odwrocony = m.czynnosciFiltrZAdresu("od=2026-10-21&do=2026-10-01");
  assert.deepEqual([odwrocony.od, odwrocony.do], ["", ""]);
  assert.equal(m.czynnosciFiltrZAdresu("od=2026-13-45").od, "");
});

test("adres z filtra pomija wartości puste i domyślne, a odczyt adresu zwraca ten sam filtr", () => {
  assert.equal(m.czynnosciZapytanieAdresu(m.CZYNNOSCI_FILTR_PUSTY), "");
  const f = Object.assign({}, m.CZYNNOSCI_FILTR_PUSTY, { serwer: "danaco-nexus", rodzaj: "trash", q: "stary plik", strona: "2", sortuj: "result", kierunek: "asc" });
  const zapytanie = m.czynnosciZapytanieAdresu(f);
  assert.equal(zapytanie, "serwer=danaco-nexus&rodzaj=trash&q=stary+plik&sortuj=result&kierunek=asc&strona=2");
  assert.deepEqual(m.czynnosciFiltrZAdresu(zapytanie), f);
});

test("rozmiar strony: domyślnie 15 czynności (strona do 3500 px), inny rozmiar trafia do adresu i wraca z niego", () => {
  assert.equal(m.CZYNNOSCI_FILTR_PUSTY.na_stronie, "15");
  assert.deepEqual(m.CZYNNOSCI_NA_STRONIE, ["15", "50", "100", "200"]);
  assert.equal(m.czynnosciFiltrZAdresu("na_stronie=25").na_stronie, "15");
  const pelna = Object.assign({}, m.CZYNNOSCI_FILTR_PUSTY, { na_stronie: "50" });
  assert.equal(m.czynnosciZapytanieAdresu(pelna), "na_stronie=50");
  assert.deepEqual(m.czynnosciFiltrZAdresu("na_stronie=50"), pelna);
});

test("zapytanie do usługi: filtry, sortowanie, strona i identyfikatory czynności z nazw na stronie", () => {
  const f = Object.assign({}, m.CZYNNOSCI_FILTR_PUSTY, { rodzaj: "file", q: "zapis", strona: "2", na_stronie: "25", sortuj: "server", kierunek: "asc", panel: "x" });
  const p = new URLSearchParams(m.czynnosciZapytanieApi(f, NAZWY, false));
  assert.deepEqual(Object.fromEntries(p), { rodzaj: "file", q: "zapis", q_akcje: "pliki-zapisz", sortuj: "server", kierunek: "asc", strona: "2", na_stronie: "25" });
  assert.equal(p.has("panel"), false);
  const eksport = new URLSearchParams(m.czynnosciZapytanieApi(f, NAZWY, true));
  assert.deepEqual(Object.fromEntries(eksport), { rodzaj: "file", q: "zapis", q_akcje: "pliki-zapisz", sortuj: "server", kierunek: "asc", eksport: "1" });
  assert.equal(m.czynnosciZapytanieApi(m.CZYNNOSCI_FILTR_PUSTY, NAZWY, false), "?sortuj=time&kierunek=desc&strona=1&na_stronie=15");
});

test("szukanie po czytelnej nazwie obejmuje też nazwy zdarzeń i ma limit", () => {
  assert.deepEqual(m.czynnosciIdentyfikatoryDoSzukania("logowanie", NAZWY), ["logowanie", "wylogowanie"]);
  assert.deepEqual(m.czynnosciIdentyfikatoryDoSzukania("KOSZ", NAZWY), ["kosz-przywroc", "pliki-usun"]);
  assert.deepEqual(m.czynnosciIdentyfikatoryDoSzukania("", NAZWY), []);
  const duzo = Object.fromEntries(Array.from({ length: 100 }, (_, i) => ["akcja-" + i, "Wspólna nazwa " + i]));
  assert.equal(m.czynnosciIdentyfikatoryDoSzukania("wspólna", duzo).length, 60);
});

test("filtr aktywny: sortowanie i strona nie liczą się jako filtr", () => {
  assert.equal(m.czynnosciFiltrAktywny(m.CZYNNOSCI_FILTR_PUSTY), false);
  assert.equal(m.czynnosciFiltrAktywny(Object.assign({}, m.CZYNNOSCI_FILTR_PUSTY, { sortuj: "action", strona: "4" })), false);
  assert.equal(m.czynnosciFiltrAktywny(Object.assign({}, m.CZYNNOSCI_FILTR_PUSTY, { od: "2026-10-01" })), true);
});

test("nazwy czynności, osób i rodzajów: czytelne, bez identyfikatorów technicznych", () => {
  assert.equal(m.czynnosciEtykietaAkcji(wpis({}), NAZWY), "Ponowne uruchomienie usługi");
  assert.equal(m.czynnosciEtykietaAkcji(wpis({ action: "logowanie" }), NAZWY), "Logowanie");
  assert.equal(m.czynnosciEtykietaAkcji(wpis({ action: "polecenie-podpisane" }), NAZWY), "Polecenie od serwera");
  assert.equal(m.czynnosciEtykietaAkcji(wpis({ action: "naprawa-zatwierdzona", details: { akcja_naprawy: "restart-uslugi" } }), NAZWY), "Naprawa zatwierdzona: Ponowne uruchomienie usługi");
  assert.equal(m.czynnosciEtykietaAkcji(wpis({ action: "weryfikacja", details: {} }), NAZWY), "Weryfikacja naprawy");
  assert.equal(m.czynnosciEtykietaAkcji(wpis({ action: "cofniecie", details: { akcja_naprawy: "nie-znam" } }), NAZWY), "Cofnięcie naprawy");
  assert.equal(m.czynnosciEtykietaAkcji(wpis({ action: "pliki-usun", details: { cel: { trwale: true } } }), NAZWY), "Usunięcie na stałe");
  assert.equal(m.czynnosciEtykietaAkcji(wpis({ action: "pliki-usun" }), NAZWY), "Usunięcie do kosza");
  assert.equal(m.czynnosciEtykietaAkcji(wpis({ action: "nie-znam-takiej" }), NAZWY), "Inne działanie");
  assert.equal(m.czynnosciEtykietaAkcji(wpis({ action: "constructor" }), NAZWY), "Inne działanie");
  assert.deepEqual(["owner", "agent", "assistant", "anonymous", "system", "server:danaco-nexus", null].map(m.czynnosciEtykietaOsoby),
    ["Właściciel", "Agent lokalny", "Asystent AI", "Nieuwierzytelniony", "Diagnostic", "Serwer danaco-nexus", "—"]);
  assert.equal(m.czynnosciEtykietaRodzaju("config"), "Danaco Config");
  assert.equal(m.czynnosciEtykietaRodzaju("nic"), "Inne");
});

test("wynik jako plakietka: poziom, powód odmowy i komunikat", () => {
  assert.deepEqual(m.czynnosciEtykietaWyniku(wpis({})), { poziom: "ok", tekst: "Wykonano", opis: "Usługa uruchomiona ponownie." });
  assert.equal(m.czynnosciEtykietaWyniku(wpis({ result: "partial", details: {} })).tekst, "Wykonano częściowo");
  const zleHaslo = m.czynnosciEtykietaWyniku(wpis({ result: "denied", details: { wynik: "odmowa:zle-haslo", komunikat: "Hasło jest niepoprawne." } }));
  assert.deepEqual(zleHaslo, { poziom: "uwaga", tekst: "Odmowa: złe hasło", opis: "Hasło jest niepoprawne." });
  const podpis = m.czynnosciEtykietaWyniku(wpis({ result: "denied", details: { wynik: "odmowa:zly-podpis" } }));
  assert.deepEqual([podpis.poziom, podpis.tekst], ["krytyczne", "Odmowa: zły podpis"]);
  const blad = m.czynnosciEtykietaWyniku(wpis({ result: "failed", details: { wynik: "blad:konflikt-zapisu" } }));
  assert.deepEqual([blad.poziom, blad.tekst], ["krytyczne", "Błąd: plik zmieniony"]);
  assert.equal(m.czynnosciEtykietaWyniku(wpis({ result: "failed", details: { wynik: "blad:cos-nowego" } })).tekst, "Błąd");
  assert.equal(m.czynnosciEtykietaWyniku(null).tekst, "Błąd");
});

test("odnośniki cofnięcia prowadzą do istniejących mechanizmów, a bez budowniczego adresu ich nie ma", () => {
  const cofniecie = (typ, serwer, ref) => m.czynnosciOdnosnikCofniecia({ type: typ, server: serwer, ref }, ADRESY);
  assert.deepEqual(cofniecie("trash-restore", "danaco-nexus", "/srv/x"), { tekst: "Przywróć z kosza", adres: "#/serwer/danaco-nexus/kosz", opis: "Otwiera kosz tego serwera, w którym przywracasz usunięty plik." });
  assert.equal(cofniecie("config-revert", "danaco-nexus", "abc1234").adres, "#/serwer/danaco-nexus/konfiguracja");
  assert.equal(cofniecie("config-history", "danaco-nexus", "abc1234").adres, "#/danaco-config/historia");
  assert.match(cofniecie("config-history", "danaco-nexus", "abc1234def").opis, /Zatwierdzenie abc1234\./);
  assert.equal(cofniecie("release-rollback", "danaco-nexus", null).adres, "#/wydania");
  assert.equal(cofniecie("printer-config", "danaco-nexus", "20261021T083000-a1b2c3").adres, "#/drukarka/konfiguracja");
  assert.equal(cofniecie("backup-unmount", "danaco-server", "p1").adres, "#/serwer/danaco-server/kopie");
  assert.equal(cofniecie("inverse-action", "danaco-server", "konta").adres, "#/serwer/danaco-server/konta");
  assert.equal(cofniecie("inverse-action", "danaco-server", null), null);
  assert.equal(cofniecie("nieznane", "danaco-server", null), null);
  assert.equal(m.czynnosciOdnosnikCofniecia(null, ADRESY), null);
  assert.equal(m.czynnosciOdnosnikCofniecia({ type: "trash-restore", server: "danaco-nexus" }, {}), null);
  for (const odnosnik of ["Przywróć z kosza", "Cofnij zmianę", "Cofnij wydanie", "Cofnij w drukarce", "Odmontuj punkt", "Cofnij w obszarze"]) assert.ok(odnosnik.split(" ").length <= 3);
});

test("przejścia do elementu: usługa, kontener i katalog pliku (tylko gdy widok podał budowniczego)", () => {
  assert.deepEqual(m.czynnosciPrzejscia(wpis({}), ADRESY), [{ tekst: "Pokaż usługę", adres: "#/serwer/danaco-server/uslugi/a.service" }]);
  assert.deepEqual(m.czynnosciPrzejscia(wpis({ details: { cel: { kontener: "nexus-minio-1" } } }), ADRESY), [{ tekst: "Pokaż kontener", adres: "#/serwer/danaco-server/kontenery/nexus-minio-1" }]);
  assert.deepEqual(m.czynnosciPrzejscia(wpis({ action: "pliki-zapisz", details: { cel: { sciezka: "/etc/hosts" } } }), ADRESY), [{ tekst: "Pokaż katalog", adres: "#/serwer/danaco-server/pliki/etc" }]);
  assert.deepEqual(m.czynnosciPrzejscia(wpis({ action: "pliki-zapisz", details: { cel: { sciezka: "/etc/hosts" } } }), Object.assign({}, ADRESY, { katalog: null })), []);
  assert.deepEqual(m.czynnosciPrzejscia(wpis({ server: null }), ADRESY), []);
  assert.deepEqual(m.czynnosciPrzejscia(wpis({ details: { cel: { sciezka: "względna" } }, action: "pliki-zapisz" }), ADRESY), []);
});

test("podsumowanie: liczby z odpowiedzi usługi, także dla pustych i uszkodzonych danych", () => {
  assert.deepEqual(m.czynnosciPodsumowanie({ razem: 40, wpisy: [wpis({})], liczniki: { result: { ok: 30, failed: 6, denied: 3, partial: 1 } } }), { razem: 40, problemy: 9, ostatnia: "2026-10-21T08:05:25Z" });
  assert.deepEqual(m.czynnosciPodsumowanie(null), { razem: 0, problemy: 0, ostatnia: null });
  assert.deepEqual(m.czynnosciPodsumowanie({ razem: "x", wpisy: "nie", liczniki: [] }), { razem: 0, problemy: 0, ostatnia: null });
});

test("CSV: nagłówek, czas lokalny i UTC, czytelne nazwy i cofnięcie", () => {
  const wiersze = m.czynnosciWierszeCsv([
    wpis({}),
    wpis({ id: "x", time: "2026-10-21T08:10:00Z", action: "pliki-usun", source: "trash", actor: "assistant", target: "/srv/dane/stary.txt", server: "danaco-nexus",
      undo_ref: { type: "trash-restore", server: "danaco-nexus", ref: "/srv/dane/stary.txt" }, details: { cel: { sciezka: "/srv/dane/stary.txt" }, wynik: "ok" } }),
  ], NAZWY, ADRESY);
  assert.deepEqual(wiersze[0], m.CZYNNOSCI_NAGLOWKI_CSV);
  assert.deepEqual(wiersze[1], ["2026-10-21 10:05:25", "2026-10-21T08:05:25Z", "danaco-server", "Właściciel", "Naprawy", "Ponowne uruchomienie usługi", "a.service", "Wykonano", "Usługa uruchomiona ponownie.", "10.77.0.10", ""]);
  assert.deepEqual(wiersze[2], ["2026-10-21 10:10:00", "2026-10-21T08:10:00Z", "danaco-nexus", "Asystent AI", "Kosz", "Usunięcie do kosza", "/srv/dane/stary.txt", "Wykonano", "", "", "Przywróć z kosza"]);
  assert.equal(wiersze.every((w) => w.length === m.CZYNNOSCI_NAGLOWKI_CSV.length), true);
  assert.deepEqual(m.czynnosciWierszeCsv(null, NAZWY, ADRESY), [m.CZYNNOSCI_NAGLOWKI_CSV]);
});

test("czas lokalny w CSV: strefa polska z czasem letnim i zimowym, uszkodzony czas daje pusty tekst", () => {
  assert.equal(m.czynnosciCzasLokalny("2026-07-01T10:00:00Z"), "2026-07-01 12:00:00");
  assert.equal(m.czynnosciCzasLokalny("2026-12-01T10:00:00Z"), "2026-12-01 11:00:00");
  assert.equal(m.czynnosciCzasLokalny("kiedyś"), "");
  assert.equal(m.czynnosciCzasLokalny(null), "");
});

test("nazwa pliku CSV: serwer albo wszystkie serwery i dzień", () => {
  assert.equal(m.czynnosciNazwaPlikuCsv({ serwer: "danaco-nexus" }, "2026-10-21"), "activity-log-danaco-nexus-2026-10-21.csv");
  assert.equal(m.czynnosciNazwaPlikuCsv({ serwer: "" }, "2026-10-21"), "activity-log-wszystkie-serwery-2026-10-21.csv");
});
