// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Naprawy z karty alarmu: model bez DOM (pakiet na żądanie „repairs”) ----------
   Z alarmu, stanu serwera i odczytów wyboru wylicza, jakie naprawy zaproponować (cel akcji, napis przycisku, kroki po naprawie) oraz buduje kontekst okna
   naprawy. Opis, polecenie, ryzyko i cofnięcie podaje usługa diagnostyki przy przygotowaniu; tutaj są tylko cele akcji. */
const GIB = 1024 ** 3;
export const PROG_KOSZA_B = 10 * GIB;
export const OKNA = {
  "veeam-job-start": ["Uruchomić kopię zapasową?", "Uruchom kopię"],
  "veeam-difference-storage-create": ["Założyć katalog pamięci różnicowej kopii?", "Załóż katalog"],
  "veeam-difference-storage-remove": ["Usunąć pusty katalog pamięci różnicowej?", "Usuń katalog"],
  "zombie-reap": ["Poprosić program nadrzędny o odebranie zakończonego procesu?", "Wyślij sygnał"],
  "io-throttle": ["Ograniczyć zapis procesu na dysk?", "Ogranicz zapis"],
  "io-throttle-restore": ["Cofnąć ograniczenie zapisu?", "Cofnij ograniczenie"],
  "disk-cleanup-run": ["Uruchomić sprzątanie pamięci podręcznych?", "Uruchom sprzątanie"],
  "disk-cleanup-restore": ["Przywrócić pliki usunięte sprzątaniem?", "Przywróć z kosza"],
  "trash-empty": ["Opróżnić kosz na stałe?", "Opróżnij kosz"],
  "config-deploy-area": ["Wdrożyć obszar konfiguracji serwera?", "Wdróż obszar"],
  "config-deploy-restore": ["Cofnąć wdrożenie obszaru konfiguracji?", "Cofnij wdrożenie"],
  "zakoncz-proces": ["Zakończyć proces?", "Zakończ"],
  "restart-uslugi": ["Uruchomić usługę ponownie?", "Uruchom ponownie"],
};
export const COFNIECIA = {
  "veeam-difference-storage-create": "veeam-difference-storage-remove", "io-throttle": "io-throttle-restore", "disk-cleanup-run": "disk-cleanup-restore", "config-deploy-area": "config-deploy-restore",
};

/* Kontekst okna naprawy (`otworzOknoAkcji`): tytuł i przycisk z tabeli OKNA, reszta z odpowiedzi usługi; `nastepne` to kroki po wykonaniu. */
export function kontekstNaprawy(serwer, akcja, cel, nastepne) {
  const [tytul, przycisk] = OKNA[akcja];
  return {
    serwer, akcja, cel, kicker: "Naprawa", tytul, przycisk, tytulSukcesu: "Naprawa wykonana", tytulBledu: "Naprawa się nie udała", fakty: [["Serwer", serwer]],
    coSieStanie: ["Usługa przygotuje naprawę i pokaże dokładne polecenie, kontrole skutku i sposób cofnięcia."], ryzyko: { poziom: "srednie", powod: "Ocenę ryzyka podaje usługa diagnostyki." },
    cofniecie: "Sposób cofnięcia podaje usługa diagnostyki.", ostrzezenia: [], nastepne,
  };
}

/* Kroki po wykonaniu naprawy (opisy, bez funkcji): cofnięcie z identyfikatorem przebiegu z wyniku oraz kroki dodatkowe, których warunek `gdy(dane)` jest spełniony. */
export function krokiPoNaprawie(akcja, dodatkowe) {
  return (dane) => {
    const szczegoly = dane && dane.szczegoly && typeof dane.szczegoly === "object" ? dane.szczegoly : {};
    const lista = (Array.isArray(dodatkowe) ? dodatkowe : []).filter((k) => k && (!k.gdy || k.gdy(dane))).map((k) => ({ tekst: k.tekst, akcja: k.akcja, cel: k.cel }));
    if (COFNIECIA[akcja] && szczegoly.przebieg) lista.push({ tekst: "Przygotuj cofnięcie", akcja: COFNIECIA[akcja], cel: { przebieg: szczegoly.przebieg } });
    return lista;
  };
}

const przycisk = (klucz, tekst, opis, akcja, cel, dodatkowe) => ({ klucz, tekst, opis, akcja, cel, dodatkowe });
const notatka = (klucz, tekst) => ({ klucz, notatka: tekst });
const lista = (x) => (Array.isArray(x) ? x : []);

function naprawaKopii(a, st) {
  const zadanie = lista(st && st.kopie && st.kopie.zadania)[0];
  const katalog = /katalogu pamięci różnicowej kopii \((\/[^)\s]+)\)/.exec(a.tekst || "");
  const start = zadanie ? { akcja: "veeam-job-start", cel: { zadanie: zadanie.nazwa }, tekst: "Przygotuj uruchomienie kopii" } : null;
  if (katalog) {
    return [przycisk("katalog", "Przygotuj naprawę: katalog migawek", "Zakłada brakujący katalog pamięci różnicowej kopii. Wymaga potwierdzenia.", "veeam-difference-storage-create", { katalog: katalog[1] }, [start])];
  }
  if (!zadanie) return [];
  return [przycisk("kopia", "Przygotuj naprawę: uruchom kopię", "Uruchamia zadanie kopii poza harmonogramem, jeśli nie trwa kopia i błąd nie jest „Snapshot overflow”. Wymaga potwierdzenia.", "veeam-job-start", { zadanie: zadanie.nazwa })];
}

function naprawaZombie(st, pid) {
  const zombie = lista(st && st.procesy && st.procesy.zombie).find((z) => z.pid === pid);
  const rodzic = zombie && zombie.rodzic;
  if (!rodzic || typeof rodzic.start !== "string") return [];
  const dalej = { gdy: (d) => Boolean(d) && d.skutek === "brak", akcja: "zakoncz-proces", cel: { pid: rodzic.pid, start: rodzic.start }, tekst: "Przygotuj zakończenie programu nadrzędnego" };
  return [przycisk("zombie", "Przygotuj naprawę", "Prosi program nadrzędny o odebranie zakończonego procesu (SIGCHLD). Wymaga potwierdzenia.", "zombie-reap", { pid, rodzic_pid: rodzic.pid, rodzic_start: rodzic.start }, [dalej])];
}

function naprawaDysku(a, st) {
  const punkt = typeof a.cel === "string" && a.cel.startsWith("/") ? a.cel : null;
  const wynik = [przycisk("sprzatanie", "Przygotuj sprzątanie", "Pokazuje plan sprzątania pamięci podręcznych i usuwa je przez kosz. Wymaga potwierdzenia.", "disk-cleanup-run", punkt ? { obszar: "wszystkie", punkt } : { obszar: "wszystkie" })];
  if (a.poziom === "krytyczny" && st && st.kosz && st.kosz.rozmiar_b > PROG_KOSZA_B) {
    wynik.push(przycisk("kosz", "Przygotuj opróżnienie kosza", "Opróżnia kosz na stałe (nieodwracalne). Wymaga potwierdzenia.", "trash-empty", {}));
  }
  return wynik;
}

function naprawaZapisu(wybierz, serwer) {
  const w = wybierz(serwer, "io-throttle-select");
  const wybrany = w && w.dane && w.dane.wybrany;
  if (!w || !w.dane) return [notatka("io-szukam", w && w.blad ? "Nie udało się wskazać procesu do ograniczenia." : "Szukam procesu z największym zapisem…")];
  if (!wybrany) return [notatka("io-brak", "Brak procesu, którego zapis wolno ograniczyć.")];
  return [przycisk("io", "Przygotuj naprawę: ogranicz zapis", "Ogranicza zapis procesu " + wybrany.nazwa + " (PID " + wybrany.pid + "). Wymaga potwierdzenia.", "io-throttle", wybrany.propozycja.cel)];
}

function naprawaPamieci(wybierz, serwer) {
  const w = wybierz(serwer, "memory-consumer-select");
  const wybrany = w && w.dane && w.dane.wybrany;
  if (!w || !w.dane) return [notatka("pamiec-szukam", w && w.blad ? "Nie udało się wskazać procesu zajmującego pamięć." : "Szukam procesu zajmującego pamięć…")];
  if (!wybrany) return [notatka("pamiec-brak", "Brak procesu, który można bezpiecznie zakończyć albo uruchomić ponownie.")];
  const p = wybrany.propozycja;
  return [przycisk("pamiec", "Przygotuj naprawę: " + (p.akcja === "restart-uslugi" ? "restart usługi" : "zakończ proces"), p.opis + ". Wymaga potwierdzenia.", p.akcja, p.cel)];
}

function naprawaKonfiguracji(wybierz, serwer) {
  const w = wybierz(serwer, "config-deploy-areas");
  if (!w || !w.dane) return [notatka("konfig-szukam", w && w.blad ? "Nie udało się sprawdzić obszarów konfiguracji." : "Sprawdzam obszary konfiguracji…")];
  const obszary = lista(w.dane.obszary);
  if (!obszary.length) return [notatka("konfig-brak", "Brak plików do wdrożenia: różnice dotyczą plików poza wykazem.")];
  return obszary.map((o) => przycisk("konfig|" + o.obszar, "Przygotuj naprawę: " + o.obszar, "Wdraża " + o.plikow + " plików obszaru " + o.obszar + " z repozytorium konfiguracji. Wymaga hasła.", "config-deploy-area", { obszar: o.obszar }));
}

/* Plan napraw dla alarmu: lista opisów przycisków i notatek oraz serwer, na którym naprawa się wykona. `wybierz(serwer, odczyt)` zwraca `{ dane, blad }` odczytu wyboru
   (i uruchamia jego pobranie), więc model sam niczego nie pobiera. */
export function planNaprawy(a, nazwa, st, wybierz) {
  const id = String(a.id || "");
  const zombie = /^proces:zombie-(\d+):/.exec(id);
  const pamiecPodreczna = /^kontrola:disk-usage:pamiec-([a-z0-9-]+):/.exec(id);
  const konfiguracja = /^kontrola:danaco-config:wdrozenie-(danaco-[a-z]+)-danaco-server-config:/.exec(id);
  if (id.startsWith("kopie:")) return { serwer: nazwa, pozycje: naprawaKopii(a, st) };
  if (zombie) return { serwer: nazwa, pozycje: naprawaZombie(st, Number(zombie[1])) };
  if (id.startsWith("dysk:psi-io_full10:")) return { serwer: nazwa, pozycje: naprawaZapisu(wybierz, nazwa) };
  if (id.startsWith("dysk:")) return { serwer: nazwa, pozycje: naprawaDysku(a, st) };
  if (id.startsWith("pamiec:")) return { serwer: nazwa, pozycje: /^pamiec:(dostepna|wymiana|psi-pamiec_full10):/.test(id) ? naprawaPamieci(wybierz, nazwa) : [] };
  if (pamiecPodreczna) {
    return { serwer: nazwa, pozycje: [przycisk("pamiec-podreczna", "Przygotuj sprzątanie", "Pokazuje plan sprzątania tej pamięci podręcznej i usuwa ją przez kosz. Wymaga potwierdzenia.", "disk-cleanup-run", { obszar: pamiecPodreczna[1] })] };
  }
  if (konfiguracja) return { serwer: konfiguracja[1], pozycje: naprawaKonfiguracji(wybierz, konfiguracja[1]) };
  return { serwer: nazwa, pozycje: [] };
}
