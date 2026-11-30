// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Pulpit: „Co wymaga uwagi” bez DOM (testy w node): grupy krytyczne / ostrzeżenia / informacje, widoczne porcje, wiersze do działań zbiorczych ----------
   Wiersz: { id (identyfikator panelu), serwer, poziom (krytyczny | ostrzezenie | informacja), tekst, rada, od (ms), alarm (obiekt alarmu albo null przy braku łączności),
   wyciszony ({ od, do } albo null), naprawa (pozycja kolejki napraw gotowa do zatwierdzenia albo null) }. Stan listy w adresie po „?”: `q`, `f` (serwer, poziom), `more` (rozwinięte grupy albo `all`). */
export const PULPIT_GRUPY_UWAGI = [
  { id: "krytyczne", label: "Krytyczne", state: "krytyczne", limit: 5, poziomy: ["krytyczny"] },
  { id: "ostrzezenia", label: "Ostrzeżenia", state: "uwaga", limit: 5, poziomy: ["ostrzezenie"] },
  { id: "informacje", label: "Informacje", state: "info", limit: 3, poziomy: ["informacja"] },
];

/* Grupa wiersza: poziom nieznany (spoza trzech) trafia do ostrzeżeń, żeby żaden alarm nie zniknął z listy. */
export function pulpitGrupaPoziomu(poziom) {
  const grupa = PULPIT_GRUPY_UWAGI.find((g) => g.poziomy.includes(poziom));
  return grupa ? grupa.id : "ostrzezenia";
}

/* Identyfikator panelu szczegółów wiersza: serwer i alarm (te same identyfikatory alarmów mogą być na obu serwerach). */
export function pulpitIdPanelu(serwer, idAlarmu) {
  return serwer + "|" + idAlarmu;
}

/* Układ grup: dla każdej grupy wiersze po filtrach, widoczna porcja (limit grupy albo wszystkie przy filtrze, `more` i `all`), liczba ukrytych. Puste grupy znikają. */
export function pulpitUkladGrup(wiersze, stan) {
  const rozwiniete = stan.more === "all" ? "all" : (Array.isArray(stan.more) ? stan.more : []);
  const filtrowane = (stan.q && stan.q.trim() !== "") || Object.keys(stan.filters || {}).length > 0;
  return PULPIT_GRUPY_UWAGI.map((grupa) => {
    const wszystkie = wiersze.filter((w) => pulpitGrupaPoziomu(w.poziom) === grupa.id);
    const otwarta = rozwiniete === "all" || rozwiniete.includes(grupa.id) || filtrowane;
    const widoczne = otwarta ? wszystkie : wszystkie.slice(0, grupa.limit);
    return { id: grupa.id, label: grupa.label, state: grupa.state, wiersze: widoczne, razem: wszystkie.length, ukryte: wszystkie.length - widoczne.length, rozwinieta: rozwiniete === "all" || rozwiniete.includes(grupa.id), limit: grupa.limit };
  }).filter((grupa) => grupa.razem > 0);
}

/* Które wiersze zaznaczenia obejmuje działanie zbiorcze: wyciszenie dotyczy krytycznych alarmów jeszcze niewyciszonych, zatwierdzenie — alarmów z naprawą gotową w kolejce
   (naprawa powtórzona dla dwóch alarmów jest jedna: liczy się raz). */
export function pulpitDoWyciszenia(wiersze) {
  return wiersze.filter((w) => w.alarm && typeof w.alarm.id === "string" && w.alarm.id && w.poziom === "krytyczny" && !w.wyciszony);
}

export function pulpitDoZatwierdzenia(wiersze) {
  const widziane = new Set();
  return wiersze.filter((w) => {
    if (!w.naprawa || !w.naprawa.id || widziane.has(w.naprawa.id) || pulpitRyzykoNaprawy(w.naprawa) === "wysokie") return false;
    widziane.add(w.naprawa.id);
    return true;
  });
}

/* Ryzyko naprawy z kolejki (`plan.risk`); naprawy o wysokim ryzyku zatwierdza się tylko pojedynczo (jak w Centrum napraw), więc nie wchodzą do działania zbiorczego. */
export function pulpitRyzykoNaprawy(naprawa) {
  const ryzyko = naprawa && naprawa.plan && naprawa.plan.risk;
  return ryzyko === "niskie" || ryzyko === "wysokie" ? ryzyko : "srednie";
}

export function pulpitNajwyzszeRyzyko(naprawy) {
  const poziomy = naprawy.map(pulpitRyzykoNaprawy);
  return poziomy.includes("wysokie") ? "wysokie" : (poziomy.includes("srednie") ? "srednie" : "niskie");
}

/* Opis wyniku działania zbiorczego: „Wyciszono 2 z 3”, z listą błędów, gdy któreś nie wyszło. */
export function pulpitPodsumowanie(czasownik, wyniki) {
  const udane = wyniki.filter((x) => x.ok).length;
  const bledy = wyniki.filter((x) => !x.ok).map((x) => x.nazwa + ": " + (x.komunikat || "bez opisu"));
  return { tekst: czasownik + " " + udane + " z " + wyniki.length, bledy };
}
