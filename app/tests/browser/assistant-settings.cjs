// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze okna „Ustawienia asystenta” na wspólnych klockach widoków (etap C8): otwarcie z menu „+” paska i z tematu Narzędzia, zakładki z klawiatury, Esc i powrót fokusu, model tylko do odczytu,
// Scenariusze okna „Ustawienia asystenta” na wspólnych klockach widoków: otwarcie z menu „+” paska i z tematu Narzędzia, zakładki z klawiatury, Esc i powrót fokusu, model tylko do odczytu,
// zapis ustawień formularzem z oknem potwierdzenia (tempo trafia do żądania mowy, czytanie odpowiedzi tekstowych, odmowa wartości spoza zakresu), tabela rozmów z otwarciem i usuwaniem pojedynczej
// i wszystkich (jedno okno potwierdzenia, odmowa przy trwającej odpowiedzi), instrukcja z walidacją, historią wersji i przywróceniem domyślnej, mikrofon w localStorage, 400 px i axe-core.
// Dodatkowo blok kodu w odpowiedzi asystenta (asystMarkdown). Każdy scenariusz ustawia własny scenariusz mocka i otwiera własną kartę. Selektory po atrybutach `data-*` i identyfikatorach klocków:
// pole `#form-<formularz>-<pole>`, pasek akcji `[data-form-actions]`, tabela `[data-table]`, fakty `[data-fact]`, stan okna `[data-ustawienia="stan"]`.
const p = require("./assistant-helpers.cjs");
const { dtKlikAkcje } = require("./data-table-helpers.cjs");

const { wynik, licznik, ustaw, pauza, zrzut, zrodloAxe, naruszeniaAxe, otworz, PLUS_PASKA } = p;
const OKNO = "#ustawienia-asystenta";
const POTWIERDZENIE = "#okno-potwierdzenia";
const KLUCZ_MIKROFONU = "danaco-diagnostic-asystent-mikrofon";
const KLUCZ_ROZMOWY = "danaco-diagnostic-asystent-rozmowa";

const pole = (strona, formularz, nazwa) => strona.locator(`${OKNO} #form-assistant-${formularz}-${nazwa}`);
const zastosuj = (strona, formularz) => strona.locator(`${OKNO} [data-form-actions="assistant-${formularz}"] [data-akcja="apply"]`);
const licznikZmian = (strona, formularz) => strona.locator(`${OKNO} [data-form-actions="assistant-${formularz}"] .form-actions-count`).innerText();
const stanOkna = (strona) => strona.locator(`${OKNO} [data-ustawienia="stan"]`).innerText();
const karta = (strona, nazwa) => strona.locator(`${OKNO} [role="tab"][data-zakladka="${nazwa}"]`);
const czekajNaStan = (strona, wzor, limit) => strona.waitForFunction(([s, w]) => new RegExp(w).test(document.querySelector(s).textContent), [`${OKNO} [data-ustawienia="stan"]`, wzor.source], { timeout: limit || 5000 });
// Zakładki ładują dane jako zasoby: szkielet znika, gdy treść jest gotowa.
const czekajNaTresc = (strona) => strona.waitForFunction((s) => !document.querySelector(s + " .resource-state-loading"), OKNO, { timeout: 5000 });
const okienko = (strona) => strona.locator(POTWIERDZENIE);
const potwierdz = async (strona) => {
  await okienko(strona).waitFor({ state: "visible", timeout: 5000 });
  await okienko(strona).locator('[data-akcja="confirm"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 8000 });
};
const wiersze = (strona, tabela) => strona.locator(`${OKNO} [data-table="${tabela}"] tbody tr[data-row]`);

// Zdarzenie „close” okna przychodzi w osobnym zadaniu i dopiero wtedy fokus wraca tam, skąd okno otwarto; tekst wpisany wcześniej
// traciłby fokus, a Enter trafiałby w inny przycisk. Nasłuch dodany po nasłuchu strony działa po jej obsłudze zamknięcia.
async function zamknijOkno(strona, zamknij) {
  await strona.evaluate((s) => { window.__oknoZamkniete = false; document.querySelector(s).addEventListener("close", () => { window.__oknoZamkniete = true; }, { once: true }); }, OKNO);
  await zamknij();
  await strona.waitForFunction(() => window.__oknoZamkniete === true, null, { timeout: 5000 });
}

// Z menu „+” paska, a gdy pasek jest schowany (otwarty panel boczny) — z tematu Narzędzia w panelu stron.
async function otworzZMenu(strona) {
  if (!(await strona.locator(PLUS_PASKA).isVisible())) {
    await strona.locator("#przycisk-panelu").click();
    await strona.locator("#panel-nawigacji a", { hasText: /^Asystent/ }).click();
    await strona.locator(OKNO).waitFor({ state: "visible" });
    return;
  }
  await strona.locator(PLUS_PASKA).click();
  await strona.locator("#asystent-pasek [data-asystent-menu] button", { hasText: "Ustawienia asystenta" }).click();
  await strona.locator(OKNO).waitFor({ state: "visible" });
}

async function scenariuszOknaUstawien(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi" });
  await strona.locator(PLUS_PASKA).click();
  const pozycje = (await strona.locator("#asystent-pasek [data-asystent-menu] button").allInnerTexts()).map((t) => t.trim());
  wynik("ustawienia: menu „+” paska ma pozycję „Ustawienia asystenta” oznaczoną jako otwierającą okno",
    pozycje[pozycje.length - 1] === "Ustawienia asystenta" && (await strona.locator("#asystent-pasek [data-asystent-menu] button", { hasText: "Ustawienia asystenta" }).getAttribute("aria-haspopup")) === "dialog", JSON.stringify(pozycje));
  await strona.locator("#asystent-pasek [data-asystent-menu] button", { hasText: "Ustawienia asystenta" }).click();
  await strona.locator(OKNO).waitFor({ state: "visible" });
  await czekajNaTresc(strona);
  const karty = (await strona.locator(`${OKNO} [role="tab"]`).allInnerTexts()).map((t) => t.trim());
  wynik("ustawienia: okno modalne z tytułem i sześcioma zakładkami", await strona.evaluate((s) => document.querySelector(s).matches(":modal"), OKNO)
    && JSON.stringify(karty) === JSON.stringify(["Historia i pamięć", "Głos", "Mikrofon", "Instrukcja", "Model", "Diagnoza"]) && /Ustawienia asystenta/.test(await strona.locator(`${OKNO} h2`).first().innerText()), JSON.stringify(karty));
  wynik("ustawienia: fokus trafia na wybraną zakładkę", await strona.evaluate(() => document.activeElement.getAttribute("role") === "tab" && document.activeElement.getAttribute("aria-selected") === "true"));
  await pole(strona, "history", "retencja_dni").waitFor({ timeout: 5000 });
  wynik("ustawienia: historia to formularz z wartościami z usługi, licznikiem „Brak zmian” i ostrzeżeniem o niezamaskowanych transkryptach",
    (await pole(strona, "history", "retencja_dni").inputValue()) === "30" && (await pole(strona, "history", "maks_rozmow").inputValue()) === "8" && (await pole(strona, "history", "pamiec_modelu_dni").inputValue()) === "30"
    && /Brak zmian/.test(await licznikZmian(strona, "history")) && (await zastosuj(strona, "history").getAttribute("aria-disabled")) === "true" && /niezamaskowane wyniki poleceń/.test(await strona.locator(OKNO).innerText()));
  wynik("ustawienia: pusta lista rozmów ma komunikat", /Nie ma zapamiętanych rozmów/.test(await strona.locator(OKNO).innerText()));
  await strona.keyboard.press("End");
  wynik("ustawienia: klawisz End przechodzi do ostatniej zakładki (Diagnoza) i przenosi na nią fokus",
    (await karta(strona, "diagnoza").getAttribute("aria-selected")) === "true" && await strona.evaluate(() => document.activeElement.getAttribute("data-zakladka") === "diagnoza"));
  await strona.keyboard.press("ArrowLeft");
  await strona.locator(`${OKNO} [data-section="ua-model"]`).waitFor({ timeout: 5000 });
  const model = await strona.locator(`${OKNO} [role="tabpanel"]`).innerText();
  wynik("ustawienia: model i wysiłek są tylko do podglądu (fakty) z wyjaśnieniem, gdzie się je zmienia",
    /claude-opus-5-5/.test(model) && /wysoki/.test(model) && /plik miejsca Code CLI/.test(model) && /diagnostic\/asystent/.test(model) && (await strona.locator(`${OKNO} [role="tabpanel"] input, ${OKNO} [role="tabpanel"] select`).count()) === 0
    && (await strona.locator(`${OKNO} [role="tabpanel"] [data-fact="model"]`).count()) === 1, model.slice(0, 200));
  await strona.keyboard.press("End");
  await strona.keyboard.press("ArrowRight");
  wynik("ustawienia: strzałka w prawo z ostatniej zakładki wraca do pierwszej", (await karta(strona, "historia").getAttribute("aria-selected")) === "true");
  const axe = zrodloAxe();
  if (axe) {
    for (const nazwa of ["historia", "glos", "mikrofon", "instrukcja", "model"]) {
      await karta(strona, nazwa).click();
      await czekajNaTresc(strona);
      await pauza(200);
      await zrzut(strona, "ustawienia-asystenta-1366-" + nazwa);
      const naruszenia = await naruszeniaAxe(strona, axe);
      wynik(`ustawienia: axe-core bez naruszeń w zakładce „${nazwa}”`, naruszenia.length === 0, naruszenia.join("; "));
    }
  }
  await strona.keyboard.press("Escape");
  await strona.locator(OKNO).waitFor({ state: "hidden" });
  // Zdarzenie „close” okna przychodzi w osobnym zadaniu, więc fokus wraca chwilę po schowaniu okna.
  const fokusNaPlus = await strona.waitForFunction(() => document.activeElement && document.activeElement.hasAttribute("data-asystent-plus"), null, { timeout: 2000 }).then(() => true, () => false);
  wynik("ustawienia: Esc zamyka okno, a fokus wraca na przycisk „+” paska", fokusNaPlus);
  await strona.locator("#przycisk-panelu").click();
  const pozycja = strona.locator("#panel-nawigacji a", { hasText: /^Asystent/ });
  await pozycja.waitFor({ state: "visible" });
  const adresPrzed = await strona.evaluate(() => location.hash);
  await pozycja.click();
  await strona.locator(OKNO).waitFor({ state: "visible" });
  wynik("ustawienia: temat Narzędzia ma pozycję otwierającą to samo okno bez zmiany strony i zamyka panel",
    (await strona.evaluate(() => location.hash)) === adresPrzed && await strona.locator("#panel-nawigacji").isHidden() && (await pozycja.getAttribute("aria-haspopup")) === "dialog");
  await strona.locator(`${OKNO} [data-klucz="ua|zamknij"]`).click();
  await strona.setViewportSize({ width: 400, height: 800 });
  await otworzZMenu(strona);
  for (const nazwa of ["historia", "glos", "mikrofon", "instrukcja", "model"]) {
    await karta(strona, nazwa).click();
    await czekajNaTresc(strona);
    await pauza(250);
    const uklad = await strona.evaluate((s) => {
      const okno = document.querySelector(s);
      const r = okno.getBoundingClientRect();
      const wystaje = Array.from(okno.querySelectorAll(".window-tresc *")).filter((el) => { const b = el.getBoundingClientRect(); return b.width && (b.right > r.right + 1 || b.left < r.left - 1); }).map((el) => el.className || el.tagName);
      const poza = Array.from(document.querySelectorAll("body *")).filter((el) => !okno.contains(el) && el.getBoundingClientRect().width > 0 && el.getBoundingClientRect().right > window.innerWidth + 1).slice(0, 3).map((el) => el.tagName + "." + String(el.className.baseVal === undefined ? el.className : el.className.baseVal));
      return { szerokosc: r.width, przewijanie: document.documentElement.scrollWidth > window.innerWidth, wystaje: wystaje.slice(0, 3), poza };
    }, OKNO);
    wynik(`ustawienia: 400 px — zakładka „${nazwa}” mieści się w oknie bez poziomego przewijania`, uklad.szerokosc <= 400 && !uklad.przewijanie && !uklad.wystaje.length, JSON.stringify(uklad));
    await zrzut(strona, "ustawienia-asystenta-400-" + nazwa);
  }
  wynik("ustawienia: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

async function scenariuszUstawienGlosu(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi" });
  await otworzZMenu(strona);
  await karta(strona, "glos").click();
  await pole(strona, "voice", "tempo").waitFor({ state: "visible", timeout: 5000 });
  wynik("głos: tempo to pole liczbowe z wartością 1 i opisem zakresu 0,75–1,50", (await pole(strona, "voice", "tempo").inputValue()) === "1" && /0,75.*1,50/.test(await strona.locator(`${OKNO} [data-pole="tempo"]`).innerText()));
  wynik("głos: „Odsłuchaj” stoi w sekcji głosu obok formularza", (await strona.locator(`${OKNO} [data-section="ua-glos"] [data-akcja="voice-listen"]`).count()) === 1);
  await pole(strona, "voice", "tempo").fill("1,25");
  wynik("głos: zmiana pola to jedna zmiana w liczniku, a usługa jeszcze nic nie dostała", /1 zmiana/.test(await licznikZmian(strona, "voice")) && !((await licznik()).asystent.zapisyUstawien || []).length);
  await zastosuj(strona, "voice").click();
  await pauza(500);
  if (!(await okienko(strona).evaluate((d) => d.open))) console.log("DIAGNOZA głos: błędy pól: " + JSON.stringify(await strona.locator(`${OKNO} .form-error`).allInnerTexts()) + " pasek: " + (await licznikZmian(strona, "voice")));
  await okienko(strona).waitFor({ state: "visible", timeout: 5000 });
  wynik("głos: „Zastosuj” otwiera okno potwierdzenia z podglądem „było → będzie” dla tempa", /Tempo mowy.*1.*1,25|Tempo mowy.*1\b.*1\.25/s.test(await okienko(strona).innerText()) && /Ryzyko/i.test(await okienko(strona).innerText()));
  await potwierdz(strona);
  await czekajNaStan(strona, /Zapisano: tempo mowy/);
  let l = (await licznik()).asystent;
  wynik("głos: zapis wysyła do usługi tylko zmienione pole (tempo)", JSON.stringify(l.zapisyUstawien) === JSON.stringify([{ tempo: 1.25 }]), JSON.stringify(l.zapisyUstawien));
  wynik("głos: po zapisie licznik wraca do „Brak zmian”", /Brak zmian/.test(await licznikZmian(strona, "voice")));
  await pole(strona, "voice", "czytaj_odpowiedzi").check();
  await pole(strona, "voice", "wypelniacz").uncheck();
  await pole(strona, "voice", "koniec").selectOption("cisza");
  wynik("głos: trzy zmiany naraz to „3 zmiany” w jednym pasku", /3 zmiany/.test(await licznikZmian(strona, "voice")), await licznikZmian(strona, "voice"));
  await pole(strona, "voice", "koniec_po_ciszy_min").fill("500");
  await strona.keyboard.press("Tab");
  await strona.locator(`${OKNO} [data-pole="koniec_po_ciszy_min"] .form-error`).waitFor({ timeout: 5000 });
  wynik("głos: wartość spoza zakresu to błąd pod polem (większa niż 120), a „Zastosuj” nie otwiera okna", /większa niż 120/.test(await strona.locator(`${OKNO} [data-pole="koniec_po_ciszy_min"] .form-error`).innerText()));
  await zastosuj(strona, "voice").click();
  wynik("głos: formularz z błędem nie wysyła niczego do usługi", !(await okienko(strona).evaluate((d) => d.open)) && (await licznik()).asystent.zapisyUstawien.length === 1);
  await pole(strona, "voice", "koniec_po_ciszy_min").fill("10");
  await zastosuj(strona, "voice").click();
  await potwierdz(strona);
  await czekajNaStan(strona, /Zapisano: /);
  l = (await licznik()).asystent;
  const ostatni = l.zapisyUstawien[l.zapisyUstawien.length - 1];
  wynik("głos: czytanie, wypełniacz i koniec po ciszy zapisują się jednym żądaniem, a koniec jako liczba minut",
    ostatni.czytaj_odpowiedzi === true && ostatni.wypelniacz === false && ostatni.koniec_po_ciszy_min === 10, JSON.stringify(l.zapisyUstawien));
  wynik("głos: stan zapisu jest w stopce okna", /Zapisano: /.test(await stanOkna(strona)));
  await zamknijOkno(strona, () => strona.keyboard.press("Escape"));
  await strona.locator(p.POLE_PASKA).fill("Jak się ma Caddy?");
  await strona.keyboard.press("Enter");
  await p.czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  await strona.waitForFunction(() => window.__odtwarzanie.start.length >= 1, null, { timeout: 8000 }).catch(() => undefined);
  l = (await licznik()).asystent;
  wynik("głos: odpowiedź na pytanie pisane jest czytana na głos, a żądania mowy niosą tempo z ustawień",
    l.mowa.length >= 1 && l.tempoMowy.length === l.mowa.length && l.tempoMowy.every((t) => t === 1.25), JSON.stringify({ mowa: l.mowa, tempo: l.tempoMowy }));
  wynik("głos: czytanie odpowiedzi tekstowej nie przełącza strony w rozmowę głosową", await strona.evaluate(() => !document.querySelector("#asystent-okno").getAttribute("data-faza")));
  wynik("głos: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

async function scenariuszRozmowWUstawieniach(przegladarka) {
  await ustaw({ asystent_rozmowy: "kilka" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi" });
  await otworzZMenu(strona);
  const wierszeRozmow = () => wiersze(strona, "asystent-rozmowy");
  await strona.waitForFunction((s) => document.querySelectorAll(s + ' [data-table="asystent-rozmowy"] tbody tr[data-row]').length === 3, OKNO, { timeout: 5000 });
  const tytuly = await wierszeRozmow().locator(".assistant-settings-rozmowa-tytul").allInnerTexts();
  wynik("rozmowy: tabela od najnowszej z pierwszym pytaniem, datą i liczbą wiadomości",
    /Sprawdź kopie zapasowe/.test(tytuly[0]) && /Dlaczego Caddy/.test(tytuly[2]) && /2 wiadomości/.test(await wierszeRozmow().first().innerText()), JSON.stringify(tytuly));
  const menu = (wiersz) => wiersz.locator('[data-akcja="more"]');
  await menu(wierszeRozmow().first()).click();
  wynik("rozmowy: rozmowy z trwającą odpowiedzią nie da się usunąć (pozycja menu nieaktywna)", /Trwa odpowiedź/.test(tytuly[0]) && (await wierszeRozmow().first().locator('[data-akcja="remove"]').getAttribute("aria-disabled")) === "true");
  await strona.locator(`${OKNO} h2`).first().click();
  const drugi = wierszeRozmow().nth(1);
  await menu(drugi).click();
  await drugi.locator('[data-akcja="remove"]').click();
  await okienko(strona).waitFor({ state: "visible", timeout: 5000 });
  // Okno potwierdzenia nazywa rozmowę i opisuje skutek usunięcia (wiadomości i załączniki znikają); fokus na „Anuluj”, nic nie usunięto przed potwierdzeniem.
  wynik("rozmowy: usunięcie wymaga okna potwierdzenia z ryzykiem, a fokus trafia na „Anuluj”", /Ile miejsca zostało na dysku\?.*Znikną wiadomości i załączniki/s.test(await okienko(strona).innerText())
    && await strona.evaluate(() => document.activeElement.getAttribute("data-akcja") === "confirm-cancel") && (await licznik()).asystent.usunieteRozmowy.length === 0 && /Ryzyko/i.test(await okienko(strona).innerText()),
    (await okienko(strona).innerText()).replace(/\s+/g, " ").slice(0, 200));
  await strona.keyboard.press("Escape");
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 3000 });
  wynik("rozmowy: Esc zamyka samo potwierdzenie, a okno ustawień zostaje", await strona.locator(OKNO).isVisible() && (await wierszeRozmow().count()) === 3);
  await menu(drugi).click();
  await drugi.locator('[data-akcja="remove"]').click();
  await potwierdz(strona);
  await strona.waitForFunction((s) => document.querySelectorAll(s + ' [data-table="asystent-rozmowy"] tbody tr[data-row]').length === 2, OKNO, { timeout: 5000 });
  let l = (await licznik()).asystent;
  wynik("rozmowy: po potwierdzeniu znika tylko ta jedna rozmowa", JSON.stringify(l.usunieteRozmowy) === JSON.stringify(["2222222222222222"]) && Object.keys(l.historia).sort().join() === "1111111111111111,3333333333333333",
    JSON.stringify(l.usunieteRozmowy));
  wynik("rozmowy: komunikat mówi, że zniknęła też pamięć modelu i załączniki", /pamięcią modelu i załącznikami/.test(await stanOkna(strona)));
  wynik("rozmowy: „Usuń wszystkie” jest nieaktywne, dopóki trwa odpowiedź w jednej z rozmów", await strona.locator(`${OKNO} [data-akcja="conversations-remove-all"]`).isDisabled());
  await dtKlikAkcje(wierszeRozmow().nth(1).locator('[data-akcja="table-action"]'));
  await strona.locator(OKNO).waitFor({ state: "hidden" });
  await strona.locator("#asystent-panel").waitFor({ state: "visible" });
  await strona.waitForFunction(() => /Odpowiedź na: Dlaczego Caddy/.test(document.querySelector("#asystent-rozmowa").textContent), null, { timeout: 5000 });
  wynik("rozmowy: „Otwórz” pokazuje rozmowę w panelu i zapamiętuje ją w przeglądarce", (await strona.evaluate((k) => localStorage.getItem(k), KLUCZ_ROZMOWY)) === "1111111111111111");
  await otworzZMenu(strona);
  await strona.waitForFunction((s) => /Otwarta/.test(document.querySelector(s).textContent), OKNO, { timeout: 5000 });
  const otwarta = strona.locator(`${OKNO} [data-table="asystent-rozmowy"] tr[data-row]`, { hasText: "Dlaczego Caddy" });
  wynik("rozmowy: otwarta rozmowa ma znacznik „Otwarta”", /Otwarta/.test(await otwarta.innerText()));
  await menu(otwarta).click();
  await otwarta.locator('[data-akcja="remove"]').click();
  await potwierdz(strona);
  await strona.waitForFunction((s) => document.querySelectorAll(s + ' [data-table="asystent-rozmowy"] tbody tr[data-row]').length === 1, OKNO, { timeout: 5000 });
  wynik("rozmowy: usunięcie otwartej rozmowy czyści panel i identyfikator w przeglądarce",
    (await strona.evaluate((k) => localStorage.getItem(k), KLUCZ_ROZMOWY)) === null && !/Dlaczego Caddy/.test(await strona.locator("#asystent-rozmowa").innerText()));
  // Mock od nowa, bez zapisanych rozmów i bez trwającej odpowiedzi: usługa pozwala teraz usunąć wszystkie.
  await ustaw();
  await zamknijOkno(strona, () => strona.locator(`${OKNO} [data-klucz="ua|zamknij"]`).click());
  // Panel boczny jest otwarty od „Otwórz”, więc pytanie idzie z jego pola.
  await strona.locator("#asystent-pole").fill("Pierwsze pytanie");
  await strona.keyboard.press("Enter");
  await p.czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  await otworzZMenu(strona);
  await strona.waitForFunction((s) => { const w = document.querySelectorAll(s + ' [data-table="asystent-rozmowy"] tbody tr[data-row]'); return w.length === 1 && /Pierwsze pytanie/.test(w[0].textContent); }, OKNO, { timeout: 5000 });
  await strona.locator(`${OKNO} [data-akcja="conversations-remove-all"]`).click();
  await okienko(strona).waitFor({ state: "visible", timeout: 5000 });
  wynik("rozmowy: „Usuń wszystkie” otwiera jedno okno z liczbą rozmów", /Usunąć wszystkie zapamiętane rozmowy \(1\)\?/.test(await okienko(strona).innerText()));
  await potwierdz(strona);
  await strona.locator(`${OKNO} [data-table="asystent-rozmowy"] .data-table-empty`).waitFor({ state: "visible", timeout: 5000 });
  l = (await licznik()).asystent;
  wynik("rozmowy: „Usuń wszystkie” po potwierdzeniu czyści listę i panel", JSON.stringify(l.usunieteRozmowy) === JSON.stringify(["wszystkie"]) && !Object.keys(l.historia).length
    && /Usunięto wszystkie rozmowy/.test(await stanOkna(strona)) && (await strona.evaluate((k) => localStorage.getItem(k), KLUCZ_ROZMOWY)) === null, JSON.stringify(l.usunieteRozmowy));
  wynik("rozmowy: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

async function scenariuszInstrukcjiWUstawieniach(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi" });
  await otworzZMenu(strona);
  await karta(strona, "instrukcja").click();
  const tekst = pole(strona, "instruction", "tekst");
  await tekst.waitFor({ state: "visible", timeout: 5000 });
  const domyslna = await tekst.inputValue();
  wynik("instrukcja: pole pokazuje obecną instrukcję, ostrzeżenie o uprawnieniach i wymagane pola",
    /__SYSTEM_PROMPT_DYNAMIC_BOUNDARY__/.test(domyslna) && /uprawnieniami administratora/.test(await strona.locator(OKNO).innerText()) && /\{lista_napraw\}/.test(await strona.locator(OKNO).innerText()));
  wynik("instrukcja: bez zmian „Zastosuj” i „Przywróć domyślną” są nieaktywne, a historia wersji jest pusta",
    (await zastosuj(strona, "instruction").getAttribute("aria-disabled")) === "true" && await strona.locator(`${OKNO} [data-akcja="instruction-default"]`).isDisabled()
    && /Nie ma jeszcze poprzednich wersji/.test(await strona.locator(OKNO).innerText()));
  await tekst.fill(domyslna.replace("__SYSTEM_PROMPT_DYNAMIC_BOUNDARY__\n", "").replace("{lista_napraw}", ""));
  wynik("instrukcja: edycja to jedna zmiana w liczniku formularza", /1 zmiana/.test(await licznikZmian(strona, "instruction")));
  await zastosuj(strona, "instruction").click();
  await okienko(strona).waitFor({ state: "visible", timeout: 5000 });
  wynik("instrukcja: okno potwierdzenia ma wysokie ryzyko, czerwony przycisk i fokus na „Anuluj”", /wysokie/i.test(await okienko(strona).innerText())
    && (await okienko(strona).locator('[data-akcja="confirm"].button-niebezpieczny').count()) === 1 && await strona.evaluate(() => document.activeElement.getAttribute("data-akcja") === "confirm-cancel"));
  await okienko(strona).locator('[data-akcja="confirm"]').click();
  await okienko(strona).locator('[data-confirm="error"]').waitFor({ timeout: 5000 });
  const blad = await okienko(strona).locator('[data-confirm="error"]').innerText();
  wynik("instrukcja: usługa odrzuca instrukcję bez znacznika i pól, a okno wymienia wszystkie braki", /znacznik/.test(blad) && /\{lista_napraw\}/.test(blad), blad);
  await okienko(strona).locator('[data-akcja="confirm-cancel"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 3000 });
  await pauza(250);
  const bledyInstrukcji = await strona.locator(`${OKNO} #ustawienia-asystenta-bledy li`).allInnerTexts();
  wynik("instrukcja: braki zostają wymienione pod polem", bledyInstrukcji.length === 2 && /znacznik/.test(bledyInstrukcji[0]) && /\{lista_napraw\}/.test(bledyInstrukcji[1]), JSON.stringify(bledyInstrukcji));
  await tekst.fill("Odpowiadaj krótko.\n" + domyslna);
  await zastosuj(strona, "instruction").click();
  await potwierdz(strona);
  await czekajNaStan(strona, /Zapisano instrukcję/);
  let l = (await licznik()).asystent;
  wynik("instrukcja: poprawna instrukcja zapisuje się z wersją, którą właściciel edytował",
    l.zapisyInstrukcji.length === 2 && l.zapisyInstrukcji[1].wersja === "w000000000000000" && l.instrukcja.tekst.startsWith("Odpowiadaj krótko.") && !(await strona.locator(`${OKNO} #ustawienia-asystenta-bledy`).count()));
  const wersje = () => wiersze(strona, "asystent-wersje");
  wynik("instrukcja: poprzednia treść trafia do historii wersji (domyślna)", (await wersje().count()) === 1 && /domyślna/.test(await wersje().first().innerText()));
  await dtKlikAkcje(wersje().first().locator('[data-akcja="table-action"]'));
  const podglad = strona.locator(`${OKNO} [data-podglad="tekst"]`);
  await podglad.waitFor({ state: "visible", timeout: 5000 });
  wynik("instrukcja: podgląd wersji jest tylko do odczytu i ma jej treść", (await podglad.getAttribute("readonly")) !== null && (await podglad.inputValue()) === domyslna);
  // Ktoś zapisał instrukcję w innym oknie: wersja, którą edytuje to okno, jest już nieaktualna.
  await tekst.fill("Odpowiadaj bardzo krótko.\n" + domyslna);
  await fetch(p.STUB + "/api/asystent/instrukcja", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tekst: "Z innego okna.\n" + domyslna, wersja: "w000000000000001" }) });
  await zastosuj(strona, "instruction").click();
  await okienko(strona).waitFor({ state: "visible", timeout: 5000 });
  await okienko(strona).locator('[data-akcja="confirm"]').click();
  await okienko(strona).locator('[data-confirm="error"]').waitFor({ timeout: 5000 });
  await okienko(strona).locator('[data-akcja="confirm-cancel"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 3000 });
  await strona.locator(`${OKNO} [data-akcja="instruction-reload"]`).waitFor({ state: "visible", timeout: 5000 });
  wynik("instrukcja: konflikt wersji jest opisany, a szkic zostaje w polu", /zmienił instrukcję w międzyczasie/.test(await strona.locator(OKNO).innerText()) && /bardzo krótko/.test(await tekst.inputValue()));
  await strona.locator(`${OKNO} [data-akcja="instruction-reload"]`).click();
  await strona.waitForFunction((s) => document.querySelector(s).value.startsWith("Z innego okna."), `${OKNO} #form-assistant-instruction-tekst`, { timeout: 5000 });
  wynik("instrukcja: „Wczytaj obecną” pokazuje treść z serwera", /^Z innego okna\./.test(await tekst.inputValue()));
  await strona.locator(`${OKNO} [data-akcja="instruction-default"]`).click();
  await okienko(strona).waitFor({ state: "visible", timeout: 5000 });
  wynik("instrukcja: przywrócenie domyślnej pyta w oknie z wysokim ryzykiem", /Przywrócić instrukcję domyślną\?/.test(await okienko(strona).innerText()) && (await okienko(strona).locator('[data-akcja="confirm"].button-niebezpieczny').count()) === 1);
  await potwierdz(strona);
  await czekajNaStan(strona, /Przywrócono instrukcję domyślną/);
  l = (await licznik()).asystent;
  wynik("instrukcja: przywrócenie domyślnej po potwierdzeniu wraca do treści z programu i dopisuje wersję do historii",
    l.zapisyInstrukcji[l.zapisyInstrukcji.length - 1].rodzaj === "przywroc:domyslna" && (await tekst.inputValue()) === domyslna && (await wersje().count()) === 3);
  // Wersje od najnowszej: „Z innego okna.”, „Odpowiadaj krótko.”, domyślna.
  const druga = wersje().nth(1);
  await druga.locator('[data-akcja="more"]').click();
  await druga.locator('[data-akcja="restore"]').click();
  await potwierdz(strona);
  await czekajNaStan(strona, /Przywrócono wersję/);
  wynik("instrukcja: przywrócenie dowolnej wersji z historii", /^Odpowiadaj krótko\./.test(await tekst.inputValue()), (await tekst.inputValue()).slice(0, 40));
  wynik("instrukcja: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

async function scenariuszMikrofonuWUstawieniach(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi" });
  await otworzZMenu(strona);
  await karta(strona, "mikrofon").click();
  await pole(strona, "mic", "czulosc").waitFor({ state: "visible" });
  const opcjeCiszy = await pole(strona, "mic", "cisza").locator("option").allInnerTexts();
  wynik("mikrofon: domyślnie średnia czułość i koniec wypowiedzi po 1,4 s ciszy (lista 0,6–3,0 s)",
    (await pole(strona, "mic", "czulosc").inputValue()) === "3" && (await pole(strona, "mic", "cisza").inputValue()) === "1400" && opcjeCiszy[0] === "0,6 s" && opcjeCiszy[opcjeCiszy.length - 1] === "3,0 s");
  const opcje = await pole(strona, "mic", "urzadzenie").locator("option").allInnerTexts();
  wynik("mikrofon: wybór mikrofonu ma mikrofon domyślny i wyjaśnienie o nazwach po zgodzie", opcje[0] === "Domyślny mikrofon systemu" && /po zgodzie na mikrofon/.test(await strona.locator(OKNO).innerText()), JSON.stringify(opcje));
  await pole(strona, "mic", "czulosc").selectOption("5");
  await pole(strona, "mic", "cisza").selectOption("2000");
  wynik("mikrofon: nic nie zapisuje się przed „Zastosuj”", (await strona.evaluate((k) => localStorage.getItem(k), KLUCZ_MIKROFONU)) === null && /2 zmiany/.test(await licznikZmian(strona, "mic")));
  await zastosuj(strona, "mic").click();
  await potwierdz(strona);
  await czekajNaStan(strona, /Zapisano w tej przeglądarce/);
  const zapis = await strona.evaluate((k) => JSON.parse(localStorage.getItem(k)), KLUCZ_MIKROFONU);
  wynik("mikrofon: czułość i czas ciszy zapisują się w tej przeglądarce, a nie w usłudze",
    zapis && zapis.czulosc === 5 && zapis.ciszaMs === 2000 && zapis.urzadzenie === "" && !((await licznik()).asystent || { zapisyUstawien: [] }).zapisyUstawien.length, JSON.stringify(zapis));
  await strona.reload();
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await otworzZMenu(strona);
  await karta(strona, "mikrofon").click();
  await pole(strona, "mic", "czulosc").waitFor({ state: "visible" });
  wynik("mikrofon: po przeładowaniu okno pokazuje zapisane wartości", (await pole(strona, "mic", "czulosc").inputValue()) === "5" && (await pole(strona, "mic", "cisza").inputValue()) === "2000");
  await strona.locator(`${OKNO} [data-akcja="mic-defaults"]`).click();
  wynik("mikrofon: „Domyślne wartości” wpisuje wartości fabryczne do formularza, ale nie zapisuje ich bez „Zastosuj”",
    (await pole(strona, "mic", "czulosc").inputValue()) === "3" && (await pole(strona, "mic", "cisza").inputValue()) === "1400" && (await strona.evaluate((k) => JSON.parse(localStorage.getItem(k)).czulosc, KLUCZ_MIKROFONU)) === 5);
  await zastosuj(strona, "mic").click();
  await potwierdz(strona);
  await czekajNaStan(strona, /Zapisano w tej przeglądarce/);
  const poPrzywroceniu = await strona.evaluate((k) => JSON.parse(localStorage.getItem(k)), KLUCZ_MIKROFONU);
  wynik("mikrofon: po zatwierdzeniu wraca średnia czułość i 1,4 s", poPrzywroceniu.czulosc === 3 && poPrzywroceniu.ciszaMs === 1400);
  await strona.evaluate((k) => localStorage.setItem(k, JSON.stringify({ czulosc: 99, ciszaMs: 50, urzadzenie: 7 })), KLUCZ_MIKROFONU);
  await strona.reload();
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await otworzZMenu(strona);
  await karta(strona, "mikrofon").click();
  await pole(strona, "mic", "czulosc").waitFor({ state: "visible" });
  wynik("mikrofon: uszkodzony zapis w przeglądarce daje wartości domyślne, a czas spoza zakresu najbliższą dozwoloną",
    (await pole(strona, "mic", "czulosc").inputValue()) === "3" && (await pole(strona, "mic", "cisza").inputValue()) === "600" && (await pole(strona, "mic", "urzadzenie").inputValue()) === "");
  wynik("mikrofon: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

async function scenariuszBlokuKodu(przegladarka) {
  await ustaw({ asystent_odpowiedz: "dluga-tresc" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi" });
  await strona.locator(p.POLE_PASKA).fill("Zrób pełną diagnozę");
  await strona.keyboard.press("Enter");
  await strona.locator("#asystent-panel").waitFor({ state: "visible", timeout: 8000 });
  await strona.waitForFunction(() => /usługa działa\./.test(document.querySelector("#asystent-rozmowa").textContent) && !Array.from(document.querySelectorAll("[data-asystent-zatrzymaj]")).some((b) => !b.hidden), null, { timeout: 10000 });
  const blok = await strona.evaluate(() => {
    const kody = Array.from(document.querySelectorAll("#asystent-rozmowa pre[data-kod]"));
    const k = kody[0];
    return k && { liczba: kody.length, tekst: k.querySelector("code").textContent, wAkapicie: !!k.closest("p"), fokus: k.getAttribute("tabindex"), nazwa: k.getAttribute("aria-label"), bialeZnaki: getComputedStyle(k).whiteSpace };
  });
  wynik("markdown: blok kodu z odpowiedzi jest blokiem <pre><code> z zachowanymi wierszami, poza akapitem, dostępny z klawiatury",
    blok && blok.liczba === 1 && blok.tekst === "sudo systemctl restart danaco-caddy.service\njournalctl -u danaco-caddy -n 20 --no-pager" && !blok.wAkapicie && blok.fokus === "0" && /kodu/.test(blok.nazwa) && /pre/.test(blok.bialeZnaki), JSON.stringify(blok));
  const tekst = await strona.locator("#asystent-rozmowa").innerText();
  wynik("markdown: znaczniki bloku (```), nagłówka (##) i blok akcji nie są widoczne", !/```|##|"akcja"/.test(tekst) && /Podsumowanie/.test(tekst));
  wynik("markdown: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

module.exports = { scenariusze: { scenariuszOknaUstawien, scenariuszUstawienGlosu, scenariuszRozmowWUstawieniach, scenariuszInstrukcjiWUstawieniach, scenariuszMikrofonuWUstawieniach, scenariuszBlokuKodu } };
