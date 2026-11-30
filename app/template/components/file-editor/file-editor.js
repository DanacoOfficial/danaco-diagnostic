// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { CZAS, app } from "../../common/stale.js";
import { bajty } from "../../common/formatting.js";
import { h, id, ikona } from "../../common/dom-tree.js";
import { topicLabelOfState } from "../../common/route-registry.js";
import { adresEdycji, adresObszaru, adresPlikow, zParametrami, zmienParametryAdresu } from "../../common/routes.js";
import { wierszeRoznic } from "../../common/differences-model.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { createResource } from "../../common/resource-model.js";
import { komunikat } from "../message/message.js";
import { ukryjDymek } from "../tooltip/tooltip.js";
import { widokRoznic } from "../differences/differences.js";
import { confirmAction } from "../confirm/confirm.js";
import { resourceView } from "../resource-state/resource-state.js";
import { moznaZmieniacSerwery } from "../server-addition/server-addition.js";
import {
  ROZSZERZENIA_OBRAZOW,
  otworzPodgladPdf,
  pobierzPlik,
  rodzicSciezki,
  trescEdytora,
  wczytajEdycje,
  wczytajPodglad,
  zapytaniePlikow,
} from "../explorer/explorer.js";
import { infoKopia, otworzPrzywracanie } from "../backup-point-restore/backup-point-restore.js";
import { odrzucSzkic, przywrocSzkic, zaladujPakietEdytora, zapytajOWyjscieZEdytora } from "../editor/editor.js";
import {
  bladHasla, dodajKarte, idKarty, katalogPlikuEdytora, komunikatZapisu, kartaPoZamknieciu, nazwaPlikuEdytora, naSeparatorPliku, opisFormatowania, opisZmianyNaDysku,
  podsumowaniePodgladu, rodzajFormatowania, ryzykoPodgladu, skrotSumy, trybOdczytu, usunKarte, wczytajKarty, wymagaHasla, wymagaZgodyBezKopii, zapiszKarty,
} from "./file-editor-model.js";
import { czyTrybPorcjowy } from "./file-editor-chunked-model.js";
import { duzyAktywny, duzyNiezapisane, fileEditorChunkedView, odrzucDuzy, zapiszDuzy } from "./file-editor-chunked.js";

/* ---------- Edytor plików w pakiecie na żądanie: szkielet strony (akcja główna „Zapisz”, „Więcej ▾”, karty otwartych plików na `page-tabs`), zapis w oknie `confirm`
   z różnicami, ryzykiem i sumą, wykrycie zmiany pliku na dysku, formatowanie JSON i YAML. Edytor kodu (CodeMirror) i szkic niezapisanych zmian zostają w programie głównym. ---------- */
const EP = { klucz: null, pobieranieStanu: null, timer: null, timerKlucz: null, sprawdzanie: false, przywracanie: false, zapis: null };
const FILE_EDITOR_CONFIRM_ID = "okno-potwierdzenia";
const FILE_EDITOR_SAVE_LABELS = { save: "Zapisz", create: "Utwórz plik", saveWithoutCopy: "Zapisz bez kopii", compareAndSave: "Porównaj i zapisz" };

/* Ctrl+S w widoku edycji przygotowuje zapis także wtedy, gdy fokus nie jest w polu edytora (np. po kliknięciu przycisku); edytor kodu i pole awaryjne obsługują skrót same. */
document.addEventListener("keydown", (e) => {
  if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || String(e.key).toLowerCase() !== "s" || e.defaultPrevented || !edycjaTrwa()) return;
  e.preventDefault();
  if (!document.querySelector("dialog[open]")) prepareFileSave(app.trasa);
});

function magazynKart() {
  try { return window.sessionStorage; } catch (_) { return { getItem: () => null, setItem: () => {} }; }
}

function kartyTrasy(t) {
  return wczytajKarty(magazynKart(), t.serwer);
}

/* Właściwości pliku to panel szczegółów na liście katalogu (Eksplorator, `?panel=<nazwa>`). */
function adresWlasciwosci(serwer, katalog, nazwa) {
  return zParametrami(adresPlikow(serwer, katalog), { panel: nazwa });
}

function adresKarty(serwer, sciezka) {
  return zParametrami(adresEdycji(serwer, sciezka), { karta: idKarty(sciezka) });
}

function pobierzLokalnie(nazwa, tresc) {
  const adres = URL.createObjectURL(new Blob([tresc], { type: "application/octet-stream" }));
  const a = document.createElement("a");
  a.href = adres;
  a.download = nazwa;
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(adres), 10000);
}

function numeryWierszy(tekst) {
  const ile = (tekst.match(/\n/g) || []).length + 1;
  return Array.from({ length: ile }, (_, i) => String(i + 1)).join("\n");
}

function edycjaTrwa() {
  return !!(app.trasa && app.trasa.widok === "edycja");
}

/* ---------- Stan pliku na dysku: możliwość zapisu, ochrona hasłem, odstęp sprawdzania zmian ---------- */
async function pobierzStanEdytora(t) {
  const ed = app.edycja;
  const klucz = ed.klucz;
  EP.pobieranieStanu = klucz;
  const odp = await zapytaniePlikow("/api/file-editor/state", { serwer: t.serwer, sciezka: t.sciezka, zmieniono_ns: ed.dane ? ed.dane.zmieniono_ns : null, suma: true }, CZAS.limitStan * 2);
  if (ed.klucz !== klucz) return;
  EP.pobieranieStanu = null;
  ed.stanPliku = odp.ok ? odp.dane : { zapis: { mozliwy: false, powod: "niedostepne", opis: odp.blad || "Nie udało się sprawdzić, czy plik można zapisać." }, wymaga_hasla: false, blad: true };
  if (edycjaTrwa()) odswiezWidok();
}

function odswiezStanTlem(t) {
  const ed = app.edycja;
  const klucz = ed.klucz;
  zapytaniePlikow("/api/file-editor/state", { serwer: t.serwer, sciezka: t.sciezka, zmieniono_ns: ed.dane ? ed.dane.zmieniono_ns : null }, CZAS.limitStan * 2).then((odp) => {
    if (ed.klucz === klucz && odp.ok) ed.stanPliku = Object.assign({}, ed.stanPliku, odp.dane);
  });
}

/* ---------- Zmiana pliku na dysku w trakcie edycji ---------- */
async function sprawdzZmianePliku() {
  const t = app.trasa;
  const ed = app.edycja;
  if (!edycjaTrwa() || !ed.dane || ed.klucz !== t.serwer + "|" + t.sciezka || EP.sprawdzanie || EP.zapis || ed.zapisywanie || document.hidden) return;
  EP.sprawdzanie = true;
  const klucz = ed.klucz;
  const odp = await zapytaniePlikow("/api/file-editor/state", { serwer: t.serwer, sciezka: t.sciezka, zmieniono_ns: ed.dane.zmieniono_ns }, CZAS.limitStan * 2);
  EP.sprawdzanie = false;
  if (ed.klucz !== klucz || !odp.ok || odp.dane.zmienione !== true) return;
  const znana = ed.zewn && ed.zewn.zmieniono_ns === odp.dane.zmieniono_ns;
  if (znana) return;
  ed.stanPliku = Object.assign({}, ed.stanPliku, { zapis: odp.dane.zapis, ochrona: odp.dane.ochrona, wymaga_hasla: odp.dane.wymaga_hasla });
  if (!ed.zmienione && odp.dane.istnieje) {
    await wczytajWersjeSerwera(t, true);
    return;
  }
  ed.zewn = { zmieniono_ns: odp.dane.zmieniono_ns, istnieje: odp.dane.istnieje, odrzucone: false };
  if (edycjaTrwa()) odswiezWidok();
}

export function mountFileEditor(t) {
  const ed = app.edycja;
  const klucz = t && t.widok === "edycja" ? t.serwer + "|" + t.sciezka : null;
  const gotowe = !!(klucz && ed.dane && ed.klucz === klucz && ed.stanPliku && !ed.dane.kosz && !ed.dane.kopia && ed.stanPliku.zapis && !ed.stanPliku.blad);
  if (!gotowe) {
    if (EP.timer !== null) { clearInterval(EP.timer); EP.timer = null; EP.timerKlucz = null; }
    if (!klucz) EP.klucz = null;
    return;
  }
  if (EP.timerKlucz !== klucz) {
    if (EP.timer !== null) clearInterval(EP.timer);
    const sekundy = Math.max(5, Number(ed.stanPliku.sprawdzanie_s) || 15);
    EP.timer = setInterval(sprawdzZmianePliku, sekundy * 1000);
    EP.timerKlucz = klucz;
  }
  // Adres z `?karta=`: otwarcie z eksploratora nie ma parametru, więc dopisuje się go raz, bez nowego wpisu historii.
  if (!t.parametry || t.parametry.karta !== idKarty(t.sciezka)) zmienParametryAdresu({ karta: idKarty(t.sciezka) });
}

/* ---------- Wczytanie wersji z serwera i konflikt ---------- */
async function wczytajWersjeSerwera(t, cicho) {
  const ed = app.edycja;
  const w = await zapytaniePlikow("/api/pliki/tekst", { serwer: t.serwer, sciezka: t.sciezka }, CZAS.limitStan * 5);
  if (!w.ok) {
    ed.komunikat = { ok: false, tekst: w.blad, kopia: true };
    if (edycjaTrwa()) odswiezWidok();
    return;
  }
  ed.dane = w.dane;
  ed.tresc = w.dane.tresc;
  ed.konflikt = false;
  ed.zewn = null;
  ed.czas = Date.now();
  ed.komunikat = { ok: true, tekst: cicho ? "Plik zmienił się na serwerze, więc wczytano jego nową wersję." : "Wczytano wersję z serwera." };
  if (ed.instancja) ed.instancja.edytor.ustawTresc(w.dane.tresc);
  else ed.zmienione = false;
  odswiezStanTlem(t);
  if (edycjaTrwa()) odswiezWidok();
}

/* ⟳ szkieletu: ponowne wczytanie pliku z serwera; przy niezapisanych zmianach dopiero po potwierdzeniu, bo odrzuca zmiany. */
async function odswiezPlik(t) {
  const ed = app.edycja;
  if (ed.zmienione) {
    const ok = await confirmAction({
      verb: "Wczytaj ponownie", title: "Wczytać plik ponownie?", target: t.sciezka, danger: true,
      risk: { level: "srednie", reason: "Masz niezapisane zmiany: wczytanie wersji z serwera je odrzuci." }, reversible: { value: "no", note: "Niezapisanych zmian nie da się odzyskać." },
    });
    if (!ok) return;
  }
  await wczytajWersjeSerwera(t, false);
}

/* ---------- Zapis: okno potwierdzenia z różnicami ----------
   Okno `confirm` pokazuje ryzyko, „Czy da się cofnąć”, fakty i podgląd „było → będzie”. Różnice, wynik kontroli składni i ostrzeżenia dokładamy do jego treści
   (`fileEditorExtras`): klocek nie ma na to osobnego miejsca (zgłoszenie do klocka), a okno rysuje się od nowa przy błędzie i ponowieniu, więc obserwator dokłada je z powrotem. */
function fileEditorExtras(build) {
  const dialog = id(FILE_EDITOR_CONFIRM_ID);
  const place = () => {
    const body = dialog.querySelector(".window-tresc");
    if (!body || body.querySelector('[data-confirm="extras"]')) return;
    const preview = body.querySelector(".confirm-changes");
    const wrapper = h("div", { klasa: "file-editor-extras", "data-confirm": "extras", klucz: "confirm|dodatki" }, build());
    if (preview) preview.before(wrapper); else body.appendChild(wrapper);
  };
  place();
  const observer = new MutationObserver(place);
  observer.observe(dialog, { childList: true });
  dialog.classList.add("file-editor-confirm");
  const stop = () => { observer.disconnect(); dialog.classList.remove("file-editor-confirm"); };
  dialog.addEventListener("close", stop, { once: true });
  return stop;
}

function fileEditorSyntaxNote(p) {
  const k = p.kontrola;
  if (!k) return null;
  if (k.pominieta) return h("p", { klasa: "przyciszone", klucz: "zapis-kontrola" }, k.pominieta);
  if (k.ok === false) {
    const miejsce = k.wiersz ? " w wierszu " + k.wiersz + (k.kolumna ? ", kolumna " + k.kolumna : "") : "";
    return h("p", { klasa: "field-blad", rola: "alert", klucz: "zapis-kontrola", "data-confirm": "syntax-error" }, ikona("uwaga"), h("span", null, "Kontrola składni (" + (k.rodzaj || "kodowanie") + ") zgłosiła błąd" + miejsce + ": " + (k.komunikat || "niepoprawna treść") + "."));
  }
  return k.rodzaj ? h("p", { klasa: "przyciszone", klucz: "zapis-kontrola" }, ikona("ok"), " Składnia (" + k.rodzaj + ") jest poprawna.") : null;
}

function fileEditorDiffNodes(z, nazwa) {
  const p = z.p;
  const s = podsumowaniePodgladu(p);
  const wiersze = wierszeRoznic((p.roznice && p.roznice.tekst ? p.roznice.tekst : "").split("\n"));
  const uwagi = [];
  if (p.roznice && p.roznice.separator_przed !== p.roznice.separator_po && p.istnieje) uwagi.push("Zapis zmieni zakończenia wierszy (" + String(p.roznice.separator_przed).toUpperCase() + " → " + String(p.roznice.separator_po).toUpperCase() + ").");
  if (p.roznice && p.roznice.koniec_wiersza_przed !== p.roznice.koniec_wiersza_po && p.istnieje) uwagi.push(p.roznice.koniec_wiersza_po ? "Na końcu pliku pojawi się znak nowego wiersza." : "Z końca pliku zniknie znak nowego wiersza.");
  const lista = (klucz, teksty, ikonaNazwa) => (teksty.length ? h("ul", { klasa: "repair-window-lista-ostrzezen", klucz }, teksty.map((u, i) => h("li", { klucz: klucz + "|" + i }, ikona(ikonaNazwa || "uwaga"), h("span", null, u)))) : null);
  return [
    p.zapis && p.zapis.mozliwy === false ? h("p", { klasa: "field-blad", rola: "alert", klucz: "zapis-niemozliwy" }, ikona("uwaga"), h("span", null, p.zapis.opis)) : null,
    s.bezZmian ? h("p", { klasa: "przyciszone", klucz: "zapis-bez-zmian" }, "Treść jest taka sama jak w pliku na serwerze.") : null,
    h("div", { klasa: "file-editor-diff", klucz: "zapis-roznice", "data-confirm": "diff" }, widokRoznic({ klucz: "zapis-roznice", etykieta: "Zmiany w pliku " + nazwa, wiersze, pusty: "Bez zmian w treści." })),
    p.roznice && p.roznice.przyciete ? h("p", { klasa: "differences-uwaga", klucz: "zapis-przyciete" }, "Różnice są obcięte; zapis obejmie całą treść.") : null,
    lista("uwagi-roznic", uwagi),
    fileEditorSyntaxNote(p),
    z.przejeto ? h("p", { klasa: "repair-window-krytyczne", rola: "alert", klucz: "zapis-przejeto" }, ikona("krytyczne"), h("span", null, "Zapis nadpisze zmiany, które ktoś wprowadził w pliku na serwerze po jego otwarciu. Poprzednia wersja z serwera trafi do kosza.")) : null,
    lista("ostrzezenia", Array.isArray(p.ostrzezenia) ? p.ostrzezenia : []),
  ];
}

function fileEditorFacts(t, p) {
  const s = podsumowaniePodgladu(p);
  return [
    ["Serwer", t.serwer],
    ["Zmiany", "+" + s.dodane + " / −" + s.usuniete + " wierszy"],
    s.rozmiary ? ["Rozmiar", s.rozmiary] : null,
    skrotSumy(p.suma_po) ? ["Suma po zapisie", skrotSumy(p.suma_po) + "… (SHA-256)", "mono"] : null,
    ["Poprzednia wersja", s.nowy ? "brak (nowy plik)" : (p.kopia_mozliwa ? "trafi do kosza" : "nie zostanie zachowana")],
  ].filter(Boolean);
}

function fileEditorPreviewRows(p) {
  const r = p.roznice || {};
  const rows = [];
  if (p.istnieje && p.rozmiar_przed !== null && p.rozmiar_przed !== undefined && p.rozmiar_przed !== p.rozmiar_po) rows.push({ id: "rozmiar", label: "Rozmiar", before: p.rozmiar_przed + " B", after: p.rozmiar_po + " B" });
  if (p.istnieje && r.separator_przed !== r.separator_po) rows.push({ id: "zakonczenia", label: "Zakończenia wierszy", before: String(r.separator_przed).toUpperCase(), after: String(r.separator_po).toUpperCase() });
  return rows;
}

function fileEditorSaveReasons(z, p, bezKopii) {
  const powody = [];
  if (bezKopii) powody.push("Serwer nie odłoży poprzedniej wersji do kosza: zapis jej nie zachowa.");
  if (z.przejeto) powody.push("Zapis nadpisze zmiany wprowadzone w pliku na serwerze po jego otwarciu.");
  if (p.ryzyko === "wysokie" && Array.isArray(p.ostrzezenia) && p.ostrzezenia.length) powody.push(p.ostrzezenia[0]);
  if (!powody.length) powody.push(p.istnieje ? "Zmienia się treść jednego pliku; poprzednia wersja trafia do kosza serwera." : "Powstaje nowy plik.");
  return powody.join(" ");
}

/* Zapis po potwierdzeniu: sprawdza hasło i token podglądu, wysyła treść i zapamiętuje wynik w `z` (stan po zapisie ustawia `fileEditorAfterSave`). */
async function fileEditorSaveRequest(z, password) {
  const ed = app.edycja;
  const t = z.t;
  const haslo = wymagaHasla(z.p);
  if (!z.p.token) throw new Error("Podgląd zapisu wygasł. Zamknij okno i zapisz jeszcze raz.");
  const cialo = { serwer: t.serwer, sciezka: t.sciezka, tresc: z.tresc, token: z.p.token };
  if (haslo) cialo.haslo = password;
  if (wymagaZgodyBezKopii(z.p)) cialo.bez_kopii = true;
  z.zapisuje = true;
  ed.zapisywanie = true;
  const odp = await zapytaniePlikow("/api/file-editor/save", cialo, CZAS.limitStan * 12);
  ed.zapisywanie = false;
  z.zapisuje = false;
  if (!odp.ok) {
    if (bladHasla(odp.kod)) throw new Error(komunikatZapisu(odp.kod, odp.blad));
    // Usługa zużywa podgląd po sprawdzeniu hasła, więc każdy inny błąd wymaga ponownego sprawdzenia zmian.
    z.p = Object.assign({}, z.p, { token: null });
    if (odp.kod === "plik-zmieniony") z.konflikt = true;
    throw new Error(komunikatZapisu(odp.kod, odp.blad) + (odp.kod === "plik-zmieniony" ? "" : " Zamknij okno i zapisz jeszcze raz."));
  }
  z.wynik = odp.dane;
}

function fileEditorAfterSave(z) {
  const ed = app.edycja;
  const t = z.t;
  const w = z.wynik;
  app.pliki.klucz = null;
  ed.dane = Object.assign({}, ed.dane, { zmieniono_ns: w.zmieniono_ns, rozmiar: w.rozmiar, nowy: false });
  ed.zewn = null;
  ed.tresc = z.tresc;
  ed.czas = Date.now();
  if (ed.instancja) ed.instancja.edytor.oznaczZapisane(z.tresc);
  else ed.zmienione = trescEdytora() !== z.tresc;
  const sciezkaSzkicu = "danaco-edytor-szkic|" + t.serwer + "|" + t.sciezka;
  try { window.sessionStorage.removeItem(sciezkaSzkicu); } catch (_) { /* szkic jest tylko wygodą */ }
  ed.szkic = null;
  const skrot = skrotSumy(w.suma);
  ed.komunikat = {
    ok: w.suma_zgodna === true,
    tekst: w.suma_zgodna === true
      ? "Zapisano. Suma SHA-256 po zapisie zgodna z zatwierdzoną treścią" + (skrot ? " (" + skrot + "…)" : "") + "."
      : "Zapisano, ale suma pliku po zapisie różni się od zatwierdzonej treści: ktoś mógł zmienić plik równocześnie. Sprawdź jego zawartość.",
    zapisano: { kopia: w.kopia && w.kopia.nazwa ? w.kopia.nazwa : null, pominieta: w.kopia_pominieta === true },
  };
  odswiezStanTlem(t);
  odswiezWidok();
  if (typeof z.poZapisie === "function") z.poZapisie();
}

/* Plik zmienił się po otwarciu w edytorze: okno ostrzega i prowadzi do porównania; „Wczytaj wersję z serwera” i kopia na komputerze zostają pod ręką na stronie. */
async function fileEditorConflict(z) {
  const ed = app.edycja;
  const t = z.t;
  const p = z.p;
  const nazwa = nazwaPlikuEdytora(t.sciezka);
  const usuniety = p.istnieje === false;
  ed.konflikt = true;
  ed.komunikat = { ok: false, tekst: usuniety ? "Plik " + nazwa + " został usunięty z serwera po otwarciu w edytorze." : komunikatZapisu("plik-zmieniony"), kopia: true };
  const ok = await confirmAction({
    verb: FILE_EDITOR_SAVE_LABELS.compareAndSave, title: "Plik zmienił się na serwerze", target: t.sciezka, danger: true,
    risk: { level: "wysokie", reason: usuniety ? "Plik został usunięty po otwarciu w edytorze; zapis utworzy go od nowa." : "Zapis wstrzymano: plik zmienił się po otwarciu. Po porównaniu zapis nadpisze cudze zmiany." },
    reversible: { value: "partly", note: "Poprzednia wersja z serwera trafia do kosza, ale zmian wprowadzonych w międzyczasie nie scalam." },
    facts: [["Serwer", t.serwer], ["Twoje zmiany", "zostają w edytorze"]],
  });
  EP.zapis = null;
  if (!ok) { odswiezWidok(); return false; }
  return prepareFileSave(t, { wersja: p.zmieniono_ns, przejeto: true, poZapisie: z.poZapisie });
}

async function fileEditorSaveConfirm(z) {
  const ed = app.edycja;
  const t = z.t;
  const p = z.p;
  if (p.konflikt) return fileEditorConflict(z);
  const nazwa = nazwaPlikuEdytora(t.sciezka);
  const poziom = ryzykoPodgladu(p);
  const bezKopii = wymagaZgodyBezKopii(p);
  const haslo = wymagaHasla(p);
  const niebezpieczny = poziom === "wysokie" || z.przejeto || bezKopii;
  const stop = fileEditorExtras(() => [fileEditorDiffNodes(z, nazwa)]);
  const ok = await confirmAction({
    verb: bezKopii ? FILE_EDITOR_SAVE_LABELS.saveWithoutCopy : (p.istnieje ? FILE_EDITOR_SAVE_LABELS.save : FILE_EDITOR_SAVE_LABELS.create),
    title: p.istnieje ? "Zapisać zmiany w pliku " + nazwa + "?" : "Utworzyć plik " + nazwa + "?", target: t.sciezka, danger: niebezpieczny,
    risk: { level: niebezpieczny ? "wysokie" : "niskie", reason: fileEditorSaveReasons(z, p, bezKopii) },
    reversible: bezKopii ? { value: "no", note: "Poprzednia wersja nie zostanie zachowana, więc zmiany nie da się cofnąć." }
      : (p.istnieje ? { value: "yes", note: "Poprzednia wersja trafia do kosza serwera; odzyskasz ją z kosza." } : { value: "yes", note: "Nowy plik usuniesz do kosza." }),
    facts: fileEditorFacts(t, p), preview: fileEditorPreviewRows(p),
    password: haslo, onConfirm: ({ password }) => fileEditorSaveRequest(z, password),
  });
  stop();
  EP.zapis = null;
  if (ok) { fileEditorAfterSave(z); return true; }
  if (z.konflikt) {
    ed.konflikt = true;
    ed.komunikat = { ok: false, tekst: komunikatZapisu("plik-zmieniony"), kopia: true };
  }
  odswiezWidok();
  return false;
}

/* Skrót Ctrl+S i przycisk „Zapisz”: pierwszy krok zapisu, który niczego nie zmienia (usługa sprawdza różnice i kontroluje składnię), potem okno potwierdzenia. */
export async function prepareFileSave(t, opcje) {
  const ed = app.edycja;
  if (duzyAktywny(t)) return zapiszDuzy(t, { dodatki: fileEditorExtras });
  if (EP.zapis) return false;
  if (ed.zapisywanie || !ed.dane || ed.dane.kosz || ed.dane.kopia || !t || t.widok !== "edycja") return false;
  if (trybOdczytu(ed.dane, ed.stanPliku).tylko) return false;
  const tresc = trescEdytora();
  ed.tresc = tresc;
  ed.konflikt = false;
  if (new Blob([tresc]).size > 2 * 1024 * 1024) {
    ed.komunikat = { ok: false, tekst: komunikatZapisu("za-duzy"), kopia: true };
    odswiezWidok();
    return false;
  }
  const o = opcje || {};
  const wersja = o.wersja !== undefined ? o.wersja : (ed.dane.zmieniono_ns === undefined ? null : ed.dane.zmieniono_ns);
  const z = { t, tresc, p: null, przejeto: !!o.przejeto, wersja, poZapisie: o.poZapisie || null, zapisuje: false, konflikt: false, wynik: null };
  EP.zapis = z;
  ed.komunikat = null;
  ukryjDymek();
  odswiezWidok();
  const odp = await zapytaniePlikow("/api/file-editor/prepare", { serwer: t.serwer, sciezka: t.sciezka, tresc, zmieniono_ns: wersja }, CZAS.limitStan * 8);
  if (EP.zapis !== z) return false;
  if (!odp.ok) {
    EP.zapis = null;
    ed.komunikat = { ok: false, tekst: komunikatZapisu(odp.kod, odp.blad), kopia: true };
    odswiezWidok();
    return false;
  }
  z.p = odp.dane;
  // Treść identyczna z plikiem: podgląd nie daje tokenu, więc nie ma czego zapisywać (okno potwierdzenia byłoby puste).
  if (!z.p.konflikt && !z.p.token && podsumowaniePodgladu(z.p).bezZmian) {
    EP.zapis = null;
    ed.komunikat = { ok: true, tekst: "Treść jest taka sama jak w pliku na serwerze, więc nie ma czego zapisywać." };
    odswiezWidok();
    return false;
  }
  if (z.p.zapis && z.p.zapis.mozliwy === false && !z.p.konflikt) {
    EP.zapis = null;
    ed.komunikat = { ok: false, tekst: z.p.zapis.opis || "Tego pliku nie można zapisać." };
    odswiezWidok();
    return false;
  }
  odswiezWidok();
  return fileEditorSaveConfirm(z);
}

/* ---------- Formatowanie i walidacja JSON/YAML ---------- */
async function formatujPlik(t) {
  const ed = app.edycja;
  if (ed.formatowanie && ed.formatowanie.trwa) return;
  ed.formatowanie = { trwa: true, wynik: null };
  odswiezWidok();
  const odp = await zapytaniePlikow("/api/file-editor/format", { serwer: t.serwer, sciezka: t.sciezka, tresc: trescEdytora() }, CZAS.limitStan * 8);
  if (!edycjaTrwa()) return;
  if (!odp.ok) {
    ed.formatowanie = { trwa: false, wynik: { ok: false, tekst: odp.blad || "Nie udało się sformatować pliku.", wiersz: null } };
    odswiezWidok();
    return;
  }
  const opis = opisFormatowania(odp.dane);
  if (opis.ok && odp.dane.zmieniono) {
    const nowa = naSeparatorPliku(odp.dane.tresc, ed.separator);
    if (ed.instancja) ed.instancja.edytor.zastapTresc(nowa);
    else { ed.tresc = nowa; const pole = id("edytor-pliku"); if (pole) pole.value = nowa; ed.zmienione = true; }
  }
  ed.formatowanie = { trwa: false, wynik: opis };
  odswiezWidok();
}

function przejdzDoWiersza(numer) {
  const ed = app.edycja;
  if (!ed.instancja || !numer) return;
  const edytor = ed.instancja.edytor;
  edytor.przejdzDoWiersza();
  const cien = ed.instancja.edytor.element.querySelector(".editor-miejsce");
  const korzen = cien && cien.shadowRoot;
  const pole = korzen && korzen.querySelector("input[name=line]");
  if (!pole) return;
  pole.value = String(numer);
  if (pole.form && typeof pole.form.requestSubmit === "function") pole.form.requestSubmit();
  edytor.fokus();
}

/* ---------- Karty otwartych plików (page-tabs) ---------- */
function szkicKarty(serwer, sciezka) {
  try { return !!window.sessionStorage.getItem("danaco-edytor-szkic|" + serwer + "|" + sciezka); } catch (_) { return false; }
}

function usunSzkicKarty(serwer, sciezka) {
  try { window.sessionStorage.removeItem("danaco-edytor-szkic|" + serwer + "|" + sciezka); } catch (_) { /* jak wyżej */ }
}

function zamknijKarte(t, sciezka) {
  const serwer = t.serwer;
  const karty = kartyTrasy(t);
  const aktywna = sciezka === t.sciezka;
  const nastepna = kartaPoZamknieciu(karty, sciezka);
  const bez = usunKarte(karty, sciezka);
  const cel = nastepna ? adresKarty(serwer, nastepna) : adresPlikow(serwer, katalogPlikuEdytora(sciezka));
  const poZamknieciu = () => {
    zapiszKarty(magazynKart(), serwer, bez);
    usunSzkicKarty(serwer, sciezka);
    if (aktywna) location.hash = cel;
    else odswiezWidok();
  };
  if (duzyNiezapisane(serwer, sciezka)) {
    // Plik w trybie porcjowym: zmiany leżą w modelu strony, nie w edytorze kodu, więc pytanie o odrzucenie jest własne.
    pytajOdrzuceniaKarty(sciezka, () => { odrzucDuzy(serwer, sciezka); poZamknieciu(); });
    return;
  }
  if (aktywna) {
    if (app.edycja.zmienione) {
      zapytajOWyjscieZEdytora(cel);
      // „Odrzuć” i „Zapisz i wyjdź” kończą na tej karcie; jej wpis znika z listy po opuszczeniu edytora.
      zapiszKarty(magazynKart(), serwer, bez);
      return;
    }
    poZamknieciu();
    return;
  }
  if (!szkicKarty(serwer, sciezka)) { poZamknieciu(); return; }
  pytajOdrzuceniaKarty(sciezka, poZamknieciu);
}

/* „Zamknij pozostałe”: zostaje tylko aktywna karta; karty z niezapisanymi zmianami zamykają się po jednym potwierdzeniu. */
function zamknijPozostaleKarty(t) {
  const karty = kartyTrasy(t);
  const inne = karty.filter((k) => k.sciezka !== t.sciezka);
  if (!inne.length) return;
  const zeSzkicem = inne.filter((k) => szkicKarty(t.serwer, k.sciezka));
  const zamknij = () => {
    for (const k of inne) usunSzkicKarty(t.serwer, k.sciezka);
    zapiszKarty(magazynKart(), t.serwer, karty.filter((k) => k.sciezka === t.sciezka));
    odswiezWidok();
  };
  if (!zeSzkicem.length) { zamknij(); return; }
  confirmAction({
    verb: "Odrzuć zmiany", title: "Zamknąć pozostałe karty?", target: zeSzkicem.map((k) => nazwaPlikuEdytora(k.sciezka)).join(", "), danger: true,
    risk: { level: "srednie", reason: "Karty z niezapisanymi zmianami zostaną zamknięte razem z tymi zmianami." }, reversible: { value: "no", note: "Niezapisanych zmian nie da się odzyskać." },
  }).then((ok) => { if (ok) zamknij(); });
}

function pytajOdrzuceniaKarty(sciezka, dalej) {
  const nazwa = nazwaPlikuEdytora(sciezka);
  confirmAction({
    verb: "Odrzuć zmiany", title: "Odrzucić niezapisane zmiany?", target: nazwa, danger: true,
    risk: { level: "srednie", reason: "Karta pliku " + nazwa + " ma niezapisane zmiany. Zamknięcie ją odrzuci." }, reversible: { value: "no", note: "Niezapisanych zmian nie da się odzyskać." },
  }).then((ok) => { if (ok) dalej(); });
}

function opisKart(t, karty) {
  const aktywna = karty.find((k) => k.sciezka === t.sciezka);
  return {
    label: "Otwarte pliki", key: "karty-edytora", active: aktywna ? idKarty(aktywna.sciezka) : null,
    items: karty.map((k) => {
      const nazwa = nazwaPlikuEdytora(k.sciezka);
      const niezapisana = k.sciezka === t.sciezka ? (!!app.edycja.zmienione || duzyNiezapisane(t.serwer, k.sciezka)) : (szkicKarty(t.serwer, k.sciezka) || duzyNiezapisane(t.serwer, k.sciezka));
      return { id: idKarty(k.sciezka), label: nazwa + (niezapisana ? " ●" : ""), address: adresKarty(t.serwer, k.sciezka), opis: k.sciezka + (niezapisana ? " — niezapisane zmiany" : "") };
    }),
  };
}

/* ---------- Widok ---------- */
function awaryjnePoleEdycji(t, klucz, nazwa, tylkoOdczyt) {
  const ed = app.edycja;
  return h("div", { klasa: "editor-ramka", klucz: "edytor-ramka" },
    h("pre", { klasa: "editor-numery-wierszy", "aria-hidden": "true", klucz: "numery|" + klucz }, numeryWierszy(ed.tresc)),
    h("textarea", { id: "edytor-pliku", klasa: "editor-pliku", klucz: "edytor|" + klucz + "|" + (ed.dane.zmieniono_ns || "nowy"), spellcheck: "false", autocapitalize: "off", wrap: "off", "aria-label": "Treść pliku " + nazwa, readonly: tylkoOdczyt ? true : null,
      wartosc: ed.tresc,
      onscroll: (e) => { const n = e.target.parentNode.querySelector(".editor-numery-wierszy"); if (n) n.scrollTop = e.target.scrollTop; },
      oninput: (e) => {
        ed.tresc = e.target.value;
        const n = e.target.parentNode.querySelector(".editor-numery-wierszy");
        if (n) { const tekst = numeryWierszy(ed.tresc); if (n.textContent !== tekst) n.textContent = tekst; n.scrollTop = e.target.scrollTop; }
        if (!ed.zmienione) { ed.zmienione = true; odswiezWidok(); }
      },
      onkeydown: (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); if (!tylkoOdczyt) prepareFileSave(t); }
        else if (e.key === "Tab" && !e.shiftKey) { e.preventDefault(); e.target.setRangeText("\t", e.target.selectionStart, e.target.selectionEnd, "end"); ed.tresc = e.target.value; if (!ed.zmienione) { ed.zmienione = true; odswiezWidok(); } }
      } }));
}

function plakietkaEdytora(tekst, klasa, opis) {
  return h("span", { klasa: ["file-editor-badge", klasa], "data-files-editor": klasa.replace("file-editor-", ""), opis: opis || null }, tekst);
}

function komunikatyEdycji(t, ed, tryb, nazwa) {
  const wynik = [];
  if (ed.komunikat) {
    const k = ed.komunikat;
    wynik.push(h("div", { "data-files-editor": "message" },
      h("p", { klasa: k.ok ? "window-sukces" : "field-blad", rola: k.ok ? "status" : "alert" }, ikona(k.ok ? "ok" : "krytyczne"), h("span", { klasa: k.tekst.includes("\n") ? "editor-wielowierszowy" : null }, k.tekst)),
      k.zapisano && k.zapisano.kopia ? h("p", { klasa: "przyciszone" }, "Poprzednia wersja jest w koszu jako ", h("code", null, k.zapisano.kopia), ". ", h("a", { href: adresObszaru(t.serwer, "kosz") }, "Otwórz kosz"), ".") : null,
      k.zapisano && k.zapisano.pominieta ? h("p", { klasa: "przyciszone" }, "Zapisano bez kopii poprzedniej wersji (za zgodą).") : null,
      k.zapisano ? h("p", { klasa: "button-rzad" }, h("a", { klasa: "button button-obrys button-maly", href: adresWlasciwosci(t.serwer, katalogPlikuEdytora(t.sciezka), nazwa), "data-akcja": "file-history" }, "Historia pliku")) : null,
      k.kopia ? h("p", { klasa: "button-rzad" },
        ed.konflikt ? [
          h("button", { type: "button", klasa: "button button-niebezpieczny button-maly", "data-akcja": "file-compare-overwrite", onclick: () => prepareFileSave(t) }, "Porównaj i nadpisz"),
          h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "file-load-server", onclick: () => wczytajWersjeSerwera(t, false) }, "Wczytaj wersję z serwera")] : null,
        h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "file-save-copy", onclick: () => pobierzLokalnie(nazwa, trescEdytora()) }, "Zapisz kopię na komputerze")) : null));
  }
  if (ed.zewn && !ed.zewn.odrzucone) {
    const opis = opisZmianyNaDysku({ istnieje: ed.zewn.istnieje }, ed.zmienione);
    wynik.push(komunikat("uwaga", opis.tekst, h("p", { klasa: "button-rzad" },
      ed.zewn.istnieje ? h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "file-load-server", onclick: () => wczytajWersjeSerwera(t, false) }, "Wczytaj wersję z serwera") : null,
      h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "file-keep-mine", onclick: () => { ed.zewn.odrzucone = true; odswiezWidok(); } }, "Zachowaj moje zmiany"))));
  }
  if (tryb.tylko && tryb.opis) wynik.push(komunikat("info", tryb.opis));
  if (!tryb.tylko && ed.stanPliku && ed.stanPliku.ochrona) wynik.push(komunikat("uwaga", "Plik chroniony: zapis wymaga ponownego podania hasła Danaco Official."));
  if (!tryb.tylko && ed.dane.krytyczny) wynik.push(komunikat("uwaga", "Plik krytyczny dla serwera. Okno zapisu opisze skutek, a zmiana przechodzi sprawdzenie programem narzędziowym."));
  if (ed.separator === "mieszane" && !tryb.tylko) wynik.push(komunikat("uwaga", "Plik ma mieszane zakończenia wierszy. Zapis ujednolici je do LF i pokaże to w podglądzie."));
  if (ed.formatowanie && ed.formatowanie.wynik) {
    const f = ed.formatowanie.wynik;
    wynik.push(h("div", { "data-files-editor": "format-result" },
      h("p", { klasa: f.ok ? "window-sukces" : "field-blad", rola: f.ok ? "status" : "alert" }, ikona(f.ok ? "ok" : "krytyczne"), h("span", null, f.tekst)),
      f.wiersz ? h("p", { klasa: "button-rzad" }, h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "file-goto-line", onclick: () => przejdzDoWiersza(f.wiersz) }, "Przejdź do wiersza " + f.wiersz)) : null));
  }
  return wynik;
}

function zaplanujPrzywroceniaSzkicu(t, ed, tryb) {
  if (!ed.szkic || tryb.tylko || !(ed.pakiet === "blad" || ed.instancja)) return null;
  if (!ed.szkic.rozni && ed.szkic.karta) {
    if (!EP.przywracanie) {
      EP.przywracanie = true;
      queueMicrotask(() => {
        EP.przywracanie = false;
        if (!app.edycja.szkic || !edycjaTrwa()) return;
        przywrocSzkic(t);
        app.edycja.komunikat = { ok: true, tekst: "Przywrócono niezapisane zmiany z tej karty. Zapisz je albo odrzuć." };
        odswiezWidok();
      });
    }
    return null;
  }
  return komunikat("info", "Są niezapisane zmiany z poprzedniego otwarcia tego pliku." + (ed.szkic.rozni ? " Plik zmienił się na serwerze od zapisania szkicu." : ""),
    h("p", { klasa: "button-rzad" },
      h("button", { type: "button", klasa: "button button-maly", "data-akcja": "draft-restore", onclick: () => przywrocSzkic(t) }, "Przywróć szkic"),
      h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "draft-discard", onclick: () => odrzucSzkic(t) }, "Odrzuć szkic")));
}

/* Zasób wczytywanego pliku (stan `app.edycja`): ładowanie, błąd z „Spróbuj ponownie”, dane. */
function zasobPliku(ed, t, klucz) {
  const resource = createResource({ source: "manual" });
  resource.reload = () => { ed.klucz = null; ed.trwa = false; wczytajEdycje(t); odswiezWidok(); };
  if (ed.klucz === klucz && ed.dane) { resource.data = ed.dane; resource.state = "ready"; resource.fetchedAt = ed.czas || null; }
  else if (ed.klucz === klucz && ed.blad) { resource.state = "error"; resource.error = { message: ed.blad, code: ed.kodBledu || null }; }
  else resource.state = "loading";
  return resource;
}

function fileEditorShellActions(t, ed, tryb, karty, katalog, nazwa, zapisuje, rodzaj) {
  const wiecej = [];
  const main = tryb.tylko
    ? (ed.dane.kopia ? { id: "restore-file", label: "Przywróć", onclick: () => otworzPrzywracanie(t.serwer, t.sciezka, ed.dane.kopia), opis: "Przywraca ten wpis z kopii na serwer; przed zmianą pokaże dokąd trafi." } : null)
    : { id: "save-file", label: zapisuje ? "Sprawdzam…" : "Zapisz", disabled: zapisuje, reason: "Trwa sprawdzanie zmian.", onclick: () => prepareFileSave(t), opis: "Pokazuje różnice i prosi o potwierdzenie zapisu na serwerze (Ctrl+S)." };
  if (!tryb.tylko && rodzaj) wiecej.push({ id: "format-file", label: "Formatuj", disabled: !!(ed.formatowanie && ed.formatowanie.trwa), onclick: () => formatujPlik(t), opis: "Formatuje i sprawdza składnię pliku " + rodzaj.toUpperCase() + "; zmianę można cofnąć." });
  if (ed.dane.kopia) wiecej.push({ id: "compare-file", label: "Porównaj z obecną", onclick: () => otworzPrzywracanie(t.serwer, t.sciezka, ed.dane.kopia, { porownanie: true }) });
  if (!ed.dane.nowy) wiecej.push({ id: "download-file", label: "Pobierz", onclick: () => pobierzPlik(t.serwer, t.sciezka) });
  if (!ed.dane.nowy) wiecej.push({ id: "file-properties", label: "Właściwości", href: adresWlasciwosci(t.serwer, katalog, nazwa) });
  wiecej.push({ id: "to-directory", label: "Do katalogu", href: adresPlikow(t.serwer, katalog) });
  wiecej.push({ id: "close-tab", label: "Zamknij kartę", danger: false, onclick: () => zamknijKarte(t, t.sciezka) });
  if (karty.length > 1) wiecej.push({ id: "close-others", label: "Zamknij pozostałe", onclick: () => zamknijPozostaleKarty(t) });
  return { main, more: wiecej };
}

/* Plik większy niż 2 MiB (odpowiedź `za-duzy` na pełny odczyt): tryb porcjowy z własnym stanem (`file-editor-chunked.js`); karty, wspólne akcje i okno zapisu zostają stąd. */
function widokPorcjowy(t, baza, katalog, nazwa) {
  const karty = dodajKarte(kartyTrasy(t), t.sciezka, t.sciezka);
  zapiszKarty(magazynKart(), t.serwer, karty);
  const wiecej = [{ id: "file-properties", label: "Właściwości", href: adresWlasciwosci(t.serwer, katalog, nazwa) }, { id: "close-tab", label: "Zamknij kartę", danger: false, onclick: () => zamknijKarte(t, t.sciezka) }];
  if (karty.length > 1) wiecej.push({ id: "close-others", label: "Zamknij pozostałe", onclick: () => zamknijPozostaleKarty(t) });
  return fileEditorChunkedView(t, baza, { tabs: opisKart(t, karty), wiecej, dodatki: fileEditorExtras });
}

export function fileEditorView(t) {
  const ed = app.edycja;
  const klucz = t.serwer + "|" + t.sciezka;
  const katalog = rodzicSciezki(t.sciezka);
  const nazwa = t.sciezka.slice(katalog === "/" ? 1 : katalog.length + 1);
  const baza = { tytul: nazwa + " · " + t.serwer, kicker: topicLabelOfState(t), h1: nazwa, lead: null, refresh: () => odswiezPlik(t), freshness: { at: ed.czas || null, source: "manual", connected: true } };
  if (!moznaZmieniacSerwery()) return Object.assign(baza, { tresc: [komunikat("info", "Pliki są dostępne, gdy strona ma połączenie z usługą diagnostyki.")], refresh: false, freshness: false });
  if (ed.klucz !== klucz && ed.trwa !== klucz) { ed.czas = null; wczytajEdycje(t).then(() => { app.edycja.czas = Date.now(); }); }
  const zasob = zasobPliku(ed, t, klucz);
  if (zasob.state !== "ready" && !(ed.klucz === klucz && !ed.dane && ed.blad)) {
    return Object.assign(baza, { tresc: [h("div", { klasa: "file-editor-stan", klucz: "stan-edytora|" + klucz, "data-files-editor": "state" }, resourceView(zasob, { key: "plik", what: "plik", height: 160, onRetry: () => zasob.reload(), render: () => null }))] });
  }
  if (!ed.dane && czyTrybPorcjowy(ed.kodBledu) && ed.klucz === klucz) return widokPorcjowy(t, baza, katalog, nazwa);
  if (!ed.dane) {
    const binarny = ed.kodBledu === "plik-binarny" || ed.kodBledu === "za-duzy";
    if (!binarny) {
      return Object.assign(baza, {
        actions: { more: [{ id: "to-directory", label: "Do katalogu", href: adresPlikow(t.serwer, katalog) }] },
        tresc: [h("div", { klasa: "file-editor-stan", klucz: "stan-edytora|" + klucz, "data-files-editor": "state" }, resourceView(zasob, { key: "plik", what: "plik", height: 160, onRetry: () => zasob.reload(), render: () => null }))],
      });
    }
    const obraz = binarny && ROZSZERZENIA_OBRAZOW.test(t.sciezka);
    const pdf = binarny && /\.pdf$/i.test(t.sciezka);
    if (obraz) wczytajPodglad(t);
    return Object.assign(baza, {
      actions: { more: [{ id: "to-directory", label: "Do katalogu", href: adresPlikow(t.serwer, katalog) }] },
      tresc: [h("div", { klasa: "file-editor-binarny", klucz: "blad-edycji", "data-files-editor": "binary" },
        obraz ? null : komunikat(binarny ? "info" : "krytyczne", ed.blad),
        obraz && ed.podglad && ed.podglad.adres ? h("img", { klasa: "explorer-podglad-obrazu", src: ed.podglad.adres, alt: nazwa, klucz: "podglad|" + klucz }) : null,
        obraz && ed.podglad && ed.podglad.blad ? komunikat("uwaga", "Nie udało się wczytać podglądu. Możesz pobrać plik.") : null,
        obraz && !(ed.podglad && (ed.podglad.adres || ed.podglad.blad)) ? h("p", { klasa: "loading", rola: "status" }, h("span", { klasa: "loading-kolko" }), "Wczytuję podgląd…") : null,
        h("p", { klasa: "button-rzad" },
          pdf ? h("button", { type: "button", klasa: "button button-maly", "data-akcja": "file-open-preview", onclick: () => otworzPodgladPdf(t) }, "Otwórz podgląd") : null,
          binarny ? h("button", { type: "button", klasa: ["button button-maly", pdf ? "button-obrys" : null], "data-akcja": "file-download", onclick: () => pobierzPlik(t.serwer, t.sciezka) }, "Pobierz") : null,
          h("a", { klasa: "button button-obrys button-maly", href: adresPlikow(t.serwer, katalog), "data-akcja": "to-directory" }, "Wróć do katalogu")))],
    });
  }
  // Karty: otwarty plik dołącza do listy tej sesji; stan pliku (możliwość zapisu, ochrona) jest pobierany raz na plik.
  const karty = dodajKarte(kartyTrasy(t), t.sciezka, t.sciezka);
  zapiszKarty(magazynKart(), t.serwer, karty);
  if (EP.klucz !== klucz) {
    EP.klucz = klucz;
    Object.assign(ed, { stanPliku: undefined, zewn: null, formatowanie: null });
    EP.pobieranieStanu = null;
  }
  if (ed.stanPliku === undefined) {
    if (ed.dane.kosz || ed.dane.kopia) ed.stanPliku = { zapis: { mozliwy: false, powod: ed.dane.kosz ? "kosz" : "kopia", opis: null }, wymaga_hasla: false };
    else if (EP.pobieranieStanu !== ed.klucz) pobierzStanEdytora(t);
  }
  if (ed.stanPliku === undefined) {
    const stan = createResource({ source: "manual" });
    stan.state = "loading";
    return Object.assign(baza, { tabs: opisKart(t, karty), tresc: [h("div", { klasa: "file-editor-stan", klucz: "stan-pliku|" + klucz, "data-files-editor": "state" }, resourceView(stan, { key: "stan-pliku", what: "stan pliku", height: 80, render: () => null }))] });
  }
  const tryb = trybOdczytu(ed.dane, ed.stanPliku);
  if (ed.pakiet === null) {
    ed.pakiet = "laduje";
    zaladujPakietEdytora().then((ok) => { ed.pakiet = ok ? "gotowy" : "blad"; if (edycjaTrwa()) odswiezWidok(); });
  }
  const szkic = zaplanujPrzywroceniaSzkicu(t, ed, tryb);
  let pole;
  if (ed.pakiet === "gotowy") pole = h("div", { id: "edytor-gospodarz", klasa: "editor-gospodarz", klucz: "edytor-gospodarz|" + klucz, "data-bez-dzieci": "" });
  else if (ed.pakiet === "blad") pole = h("div", { klucz: "edytor-awaryjny|" + klucz }, komunikat("uwaga", "Edytor kodu się nie wczytał, więc działa prosty edytor tekstu."), awaryjnePoleEdycji(t, klucz, nazwa, tryb.tylko));
  else pole = h("p", { klasa: "loading", rola: "status", klucz: "ladowanie-edytora" }, h("span", { klasa: "loading-kolko" }), "Wczytuję edytor…");
  const rodzaj = rodzajFormatowania(t.sciezka);
  const chroniony = !!(ed.stanPliku && ed.stanPliku.ochrona);
  const zapisuje = !!(ed.zapisywanie || (EP.zapis && !EP.zapis.p));
  return Object.assign(baza, {
    tabs: opisKart(t, karty), actions: fileEditorShellActions(t, ed, tryb, karty, katalog, nazwa, zapisuje, rodzaj),
    tresc: [h("div", { klasa: "edycja-pliku", klucz: "edycja|" + klucz, "data-files-editor": "page" },
      h("p", { klasa: "przyciszone file-editor-stan-pliku", klucz: "stan-pliku-wiersz", "data-files-editor": "status" }, ed.dane.nowy ? "Nowy plik" : bajty(ed.dane.rozmiar), ed.zmienione ? [" · ", h("span", { klasa: "editor-niezapisane", "data-files-editor": "unsaved" }, "niezapisane zmiany")] : null,
        tryb.tylko ? [" · ", plakietkaEdytora("Tylko do odczytu", "file-editor-badge-readonly", tryb.opis)] : null,
        chroniony && !tryb.tylko ? [" · ", plakietkaEdytora("Chroniony hasłem", "file-editor-badge-protected", "Zapis tego pliku wymaga ponownego podania hasła.")] : null),
      ed.dane.kopia ? infoKopia(t.serwer, ed.dane.kopia) : ed.dane.kosz ? komunikat("info", "To jest kosz, tylko do odczytu. Żeby zmienić plik, najpierw przywróć go.", h("p", null, h("a", { href: adresObszaru(t.serwer, "kosz") }, "Wróć do kosza"))) : null,
      szkic ? h("div", { klucz: "szkic-edycji" }, szkic) : null,
      komunikatyEdycji(t, ed, tryb, nazwa).map((k, i) => h("div", { klucz: "komunikat-edycji|" + i }, k)),
      pole)],
  });
}
