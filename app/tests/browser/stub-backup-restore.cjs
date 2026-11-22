// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Mock tras `/api/backup-restore/*` i akcji `przywroc-z-kopii` dla serwera próbnego API (`stub-api.cjs`): źródła, punkty, drzewo, podgląd, różnica, szukanie, historia.
// Dane kopii plikowych pochodzą z pliku backup-restore.json obok stanu, zapisanego przez test z prawdziwego kodu (`backup_restore.py`); obraz maszyny (Veeam) jest
// dopisany tu, razem z otwieraniem punktu (`/api/kopie/punkt/montuj` i `odmontuj` — tylko gdy `scenariusz.br_montowanie`). Bez pliku moduł niczego nie obsługuje.
// Warianty: scenariusz.br = "blad" (502 na odczytach) albo "wolne" (opóźnienie 600 ms); scenariusz.br_wykonaj = "blad" (przywrócenie kończy się błędem).
const fs = require("fs");
const path = require("path");

let dane = null;
let wczytano = false;
let zamontowany = null;
let historia = [];
let tokeny = {};
let numerTokenu = 0;

const ID_VEEAM_1 = "816bb4df-d6d7-478b-b34a-1150ac0e7861";
const ID_VEEAM_2 = "e0943815-04fb-483d-9b2c-df1e0622929e";
const ID_VEEAM_USZKODZONY = "dead0000-9679-4a79-938e-2e8b3bc149fc";
const GIB = 1024 ** 3;
const DRZEWO_VEEAM = {
  "/": [["etc", "directory"], ["home", "directory"], ["var", "directory"]],
  "/etc": [["fstab", "file", 412], ["hosts", "file", 233], ["ssh", "directory"], ["hostname", "file", 15]],
  "/etc/ssh": [["sshd_config", "file", 3280]],
  "/home": [["notatki.txt", "file", 1200]],
  "/var": [["log", "directory"]],
  "/var/log": [["syslog", "file", 4096]],
};
const TRESC_VEEAM = {
  "/etc/fstab": "# /etc/fstab: statyczne informacje o systemach plików\nUUID=abc / ext4 defaults 0 1\n",
  "/etc/hosts": "127.0.0.1 localhost\n10.77.0.1 danaco-server\n",
  "/etc/hostname": "danaco-nexus\n",
  "/etc/ssh/sshd_config": "PermitRootLogin no\nPasswordAuthentication no\n",
  "/home/notatki.txt": "notatki z kopii\n",
  "/var/log/syslog": "Oct 21 00:00:01 danaco-nexus CRON[1]: start\n",
};

function wczytaj(katalog) {
  if (!wczytano) {
    wczytano = true;
    const plik = path.join(katalog, "backup-restore.json");
    dane = fs.existsSync(plik) ? JSON.parse(fs.readFileSync(plik, "utf8")) : null;
  }
  return dane;
}

const iso = (ms) => new Date(ms).toISOString().replace(/\.\d+Z$/, "Z");

function punktyVeeam() {
  const teraz = Date.now();
  const wpis = (id, godzin, typ, przeslane, przetworzone, uszkodzony) => ({
    id: "veeam:" + id, source: "veeam", created: iso(teraz - godzin * 3600000), kind: "image", type: typ, corrupt: !!uszkodzony, size_bytes: przeslane, processed_bytes: przetworzone, files: null, names: [],
    content: "Obraz całej maszyny (" + (typ === "full" ? "pełna" : "przyrostowa") + ")" + (zamontowany === id ? " — otwarty tylko do odczytu" : ""), mounted: zamontowany === id, job: "vspc-danaco-nexus-14d_retention",
  });
  return [wpis(ID_VEEAM_1, 14, "increment", 14 * GIB, 700 * GIB), wpis(ID_VEEAM_2, 38, "increment", 9 * GIB, 698 * GIB), wpis(ID_VEEAM_USZKODZONY, 200, "full", null, null, true)];
}

function zrodloVeeam(punkty) {
  return { id: "veeam", name: "Obraz maszyny (Veeam)", kind: "image", description: "Obraz całej maszyny wysyłany co noc do chmury OVHcloud; zadaniami zarządza portal kopii (tryb tylko do odczytu), więc strona ich nie uruchamia.",
    format: "Veeam Agent for Linux: kopia pełna i przyrostowa, kompresja Lz4", retention: "według zadania w portalu (zwykle 14 dni)", timer: null, directory: null, error: null, points: punkty.length,
    latest: punkty.reduce((a, p) => (p.created > a ? p.created : a), ""), size_bytes: punkty.reduce((s, p) => s + (p.size_bytes || 0), 0) };
}

function wpisVeeam(sciezka, nazwa, typ, rozmiar) {
  return { name: nazwa, path: (sciezka === "/" ? "" : sciezka) + "/" + nazwa, type: typ, size_bytes: typ === "file" ? rozmiar : null, modified: iso(Date.now() - 5 * 86400000) };
}

const idPunktuVeeam = (id) => (String(id).startsWith("veeam:") ? String(id).slice(6) : null);
const blad = (kod, komunikat, status) => [status, { ok: false, kod, komunikat }];

function odpowiedzVeeam(operacja, cialo) {
  const id = idPunktuVeeam(cialo.point);
  if (!id) return null;
  if (zamontowany === null) return blad("punkt-niezamontowany", "Ta kopia obrazu maszyny nie jest otwarta. Otwórz ją przyciskiem „Przeglądaj” (łączenie z chmurą trwa kilka minut).", 409);
  if (zamontowany !== id) return blad("inny-punkt-zamontowany", "Otwarty jest inny punkt kopii. Odmontuj go albo otwórz ten, który chcesz przeglądać.", 409);
  const punkt = { id: cialo.point, source: "veeam", created: iso(Date.now() - 14 * 3600000), kind: "image" };
  if (operacja === "drzewo") {
    const lista = DRZEWO_VEEAM[cialo.path || "/"];
    if (!lista) return blad("nie-ma", "Nie ma takiego katalogu w kopii.", 404);
    return [200, { ok: true, point: punkt, path: cialo.path || "/", entries: lista.map((w) => wpisVeeam(cialo.path || "/", w[0], w[1], w[2])), total: lista.length, truncated: false }];
  }
  if (operacja === "podglad") {
    const tresc = TRESC_VEEAM[cialo.path];
    if (tresc === undefined) return blad("nie-ma", "Nie ma takiego pliku w kopii.", 404);
    return [200, { ok: true, point: punkt, path: cialo.path, size_bytes: tresc.length, modified: iso(Date.now() - 5 * 86400000), truncated: false, format: null, sha256: "a".repeat(64), binary: false, content: tresc, masked: 0 }];
  }
  if (operacja === "porownaj") {
    const tresc = TRESC_VEEAM[cialo.path];
    if (tresc === undefined) return blad("nie-ma", "Nie ma takiego pliku w kopii.", 404);
    return [200, { ok: true, point: punkt, path: cialo.path, target: cialo.path, target_exists: true, differs: true, diff: "--- kopia z " + punkt.created + "\n+++ obecny\n@@ -1,2 +1,2 @@\n " + tresc.split("\n")[0] + "\n-" + (tresc.split("\n")[1] || "") + "\n+zmienione od czasu kopii", added: 1, removed: 1, truncated: false, binary: false, masked: 0, sha256_copy: "a".repeat(64), sha256_target: "b".repeat(64) }];
  }
  return null;
}

function szukajWVeeam(wzorzec) {
  if (zamontowany === null) return [];
  const lower = wzorzec.toLowerCase();
  const wyniki = [];
  for (const [katalog, lista] of Object.entries(DRZEWO_VEEAM)) {
    for (const w of lista) if (w[0].toLowerCase().includes(lower)) wyniki.push(Object.assign(wpisVeeam(katalog, w[0], w[1], w[2]), { point: "veeam:" + zamontowany, source: "veeam", created: iso(Date.now() - 14 * 3600000) }));
  }
  return wyniki;
}

function odczyt(d, operacja, cialo, scenariusz) {
  if (scenariusz.br === "blad") return blad("serwer-niedostepny", "Brak połączenia SSH z serwerem " + cialo.serwer + ".", 502);
  const veeam = punktyVeeam();
  if (operacja === "zrodla") return [200, { ok: true, server: cialo.serwer, sources: [zrodloVeeam(veeam), ...d.sources.sources], fetched: iso(Date.now()), restore_directory: "/danaco-nexus/danaco-services/danaco-diagnostic/data/przywrocone-kopie" }];
  if (operacja === "punkty") {
    const wszystkie = [...veeam, ...d.points.points].sort((a, b) => (a.created < b.created ? 1 : -1));
    return [200, { ok: true, server: cialo.serwer, points: cialo.source ? wszystkie.filter((p) => p.source === cialo.source) : wszystkie, errors: [], fetched: iso(Date.now()) }];
  }
  if (operacja === "historia") return [200, { ok: true, wpisy: historia }];
  const wynikVeeam = ["drzewo", "podglad", "porownaj"].includes(operacja) ? odpowiedzVeeam(operacja, cialo) : null;
  if (wynikVeeam) return wynikVeeam;
  if (operacja === "drzewo") {
    const drzewo = (d.trees[cialo.point] || {})[cialo.path || "/"];
    return drzewo ? [200, Object.assign({ ok: true }, drzewo)] : blad("nie-ma", "Nie ma takiego katalogu w kopii.", 404);
  }
  if (operacja === "podglad") {
    const podglad = (d.previews[cialo.point] || {})[cialo.path];
    return podglad ? [200, Object.assign({ ok: true }, podglad)] : blad("nie-ma", "Nie ma takiego pliku w kopii.", 404);
  }
  if (operacja === "porownaj") {
    const klucz = cialo.path + "|" + (cialo.target || "");
    const wynik = (d.compares[cialo.point] || {})[klucz];
    if (!wynik) return blad("brak-celu", "Ta kopia nie ma odpowiednika na serwerze. Wskaż plik, z którym mam ją porównać.", 400);
    return wynik.ok === false ? [400, wynik] : [200, Object.assign({ ok: true }, wynik)];
  }
  if (operacja === "szukaj") {
    const baza = d.searches[String(cialo.pattern).toLowerCase()] || { pattern: cialo.pattern, results: [], scanned_points: 5, scanned_entries: 40, truncated: false, skipped: [], fetched: iso(Date.now()) };
    const wyniki = [...baza.results, ...szukajWVeeam(String(cialo.pattern))].filter((r) => !cialo.source || r.source === cialo.source);
    const pominiete = zamontowany === null ? [{ source: "veeam", message: "Nie przeszukano 3 punktów obrazu maszyny, bo nie są otwarte (otwarty może być jeden naraz)." }] : [];
    return [200, Object.assign({ ok: true }, baza, { results: wyniki, skipped: pominiete })];
  }
  return blad("operacja-nieznana", "Nieznana operacja.", 400);
}

function przygotowanie(cialo) {
  const cel = cialo.cel;
  const token = "br-token-" + (++numerTokenu);
  tokeny[token] = cel;
  const naMiejsce = cel.mode === "na-miejsce";
  return {
    ok: true, token, opis: `Przywrócić ${cel.paths.length} wpisów z kopii z 20.10.2026 na serwerze ${cialo.serwer}?`, skutek: "x",
    ostrzezenia: [naMiejsce ? "Obecna wersja trafi do kosza serwera, a na jej miejsce wróci wersja z kopii z 20.10.2026." : "Wersja z kopii trafi obok dawnego miejsca pod nazwą z dopiskiem „.przywrocone-2026-10-20”. Nic nie jest nadpisywane.", "Po skopiowaniu liczona jest suma kontrolna SHA-256 źródła i kopii; niezgodność kończy się błędem."],
    ryzyko: naMiejsce ? "srednie" : "niskie", ryzyko_opis: naMiejsce ? "Średnie ryzyko — obecne wersje wpisów zostaną zastąpione wersjami z kopii (trafią do kosza)." : "Niskie ryzyko — powstają tylko nowe wpisy obok dawnych; nic nie jest nadpisywane.",
    odwracalne: "tak", cofniecie: naMiejsce ? "Poprzednia wersja jest w koszu serwera." : "Przywróconą kopię można usunąć w eksploratorze plików.",
    szczegoly: [{ etykieta: "Kopia z", wartosc: "2026-10-20 (test)" }, { etykieta: "Tryb", wartosc: naMiejsce ? "na miejsce, obecna wersja do kosza" : "obok, bez nadpisywania" }, ...cel.paths.slice(0, 3).map((p, i) => ({ etykieta: "Wpis " + (i + 1), wartosc: p + " → " + p + ".przywrocone-2026-10-20" }))],
    wygasa_s: 120,
  };
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  const { odpowiedz, licznik, scenariusz } = pomocnicy;
  if (adres === "/api/akcje/przygotuj" && cialo && cialo.akcja === "przywroc-z-kopii") {
    (licznik.przygotowaniaPrzywracania = licznik.przygotowaniaPrzywracania || []).push(cialo.cel);
    odpowiedz(zadanie, wynik, 200, przygotowanie(cialo));
    return true;
  }
  if (adres === "/api/akcje/wykonaj" && cialo && tokeny[cialo.token]) {
    const cel = tokeny[cialo.token];
    delete tokeny[cialo.token];
    (licznik.wykonaniaPrzywracania = licznik.wykonaniaPrzywracania || []).push(cel);
    if (scenariusz.br_wykonaj === "blad") {
      odpowiedz(zadanie, wynik, 500, { ok: false, kod: "blad-wykonania", komunikat: "Przywrócono 0 z " + cel.paths.length + " wpisów z kopii z 20.10.2026. Nie udało się: " + cel.paths[0] + ": Brak miejsca na dysku." });
      return true;
    }
    historia.unshift({ time: iso(Date.now()), result: "ok", message: "Przywrócono " + cel.paths.length + " wpisów z kopii z 20.10.2026; sumy kontrolne SHA-256 zgodne.", point: cel.point, mode: cel.mode, paths: cel.paths, count: cel.paths.length, directory: cel.directory || null });
    odpowiedz(zadanie, wynik, 200, { ok: true, komunikat: "Przywrócono " + cel.paths.length + " wpisów z kopii z 20.10.2026; sumy kontrolne SHA-256 zgodne.", szczegoly: { punkt: cel.point, tryb: cel.mode, wpisy: cel.paths.length, w_koszu: cel.mode === "na-miejsce" ? cel.paths.length : 0 },
      wiersze: cel.paths.map((p) => p + " → " + p + ".przywrocone-2026-10-20 (SHA-256 4b5c6e85a6f8… zgodna)") });
    return true;
  }
  if (scenariusz.br_montowanie && adres === "/api/kopie/punkt/montuj") {
    (licznik.montowaniaPrzywracania = licznik.montowaniaPrzywracania || []).push(cialo);
    const wykonaj = () => {
      zamontowany = cialo.id;
      odpowiedz(zadanie, wynik, 200, { ok: true, status: "zamontowano", czas_montowania_s: 0.2, zamontowany: { id: cialo.id, woluminy: ["etc"], katalog: "/montaz", odmontowanie_za_s: 900 }, bezczynnosc_s: 900, katalog: "/montaz" });
    };
    if (scenariusz.opoznienieMontowania) setTimeout(wykonaj, scenariusz.opoznienieMontowania); else wykonaj();
    return true;
  }
  if (scenariusz.br_montowanie && adres === "/api/kopie/punkt/odmontuj") {
    const bylo = zamontowany;
    zamontowany = null;
    odpowiedz(zadanie, wynik, 200, { ok: true, status: bylo ? "odmontowano" : "nie-bylo", punkt: bylo, utworzono: null });
    return true;
  }
  const dopasowanie = /^\/api\/backup-restore\/([a-z-]+)$/.exec(adres);
  if (!dopasowanie) return false;
  const d = wczytaj(pomocnicy.katalog);
  if (!d) return false;
  (licznik.odczytyPrzywracania = licznik.odczytyPrzywracania || []).push({ operacja: dopasowanie[1], cialo });
  const [status, odp] = odczyt(d, dopasowanie[1], cialo || {}, scenariusz);
  if (scenariusz.br === "wolne") setTimeout(() => odpowiedz(zadanie, wynik, status, odp), 600); else odpowiedz(zadanie, wynik, status, odp);
  return true;
}

function zeruj() {
  zamontowany = null;
  historia = [{ time: iso(Date.now() - 86400000), result: "ok", message: "Przywrócono 1 wpis z kopii z 19.10.2026; sumy kontrolne SHA-256 zgodne.", point: "aio-baza:test", mode: "obok", paths: ["/danaco_aio-Sun.dump"], count: 1, directory: null }];
  tokeny = {};
}

zeruj();
module.exports = { obsluz, zeruj };
