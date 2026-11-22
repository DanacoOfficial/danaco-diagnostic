// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Wersja programu: {{VERSION}}
// Każde wydanie zmienia ten wiersz, więc przeglądarka instaluje skrypt na nowo. Skrypt niczego nie przechowuje w pamięci
// podręcznej, dlatego nowy może przejąć stronę od razu (skipWaiting i claim), a wydanie programu działa zaraz po wdrożeniu.
"use strict";

const STRONA_BRAK_POLACZENIA = `<!doctype html>
<html lang="pl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light"><title>Brak połączenia</title>
<style>
body { margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 24px; box-sizing: border-box; background: #FFFFFF; color: #18233B; font: 16px/1.5 system-ui, sans-serif; }
main { max-width: 22rem; text-align: center; }
h1 { margin: 0 0 8px; font-size: 1.5rem; color: #22325C; }
p { margin: 0 0 24px; color: #3B4658; }
a { display: inline-block; padding: 12px 24px; border-radius: 999px; background: #22325C; color: #FFFFFF; font-weight: 600; text-decoration: none; }
a:focus-visible { outline: 3px solid #FDD000; outline-offset: 2px; }
</style></head>
<body><main><h1>Brak połączenia</h1><p>Nie można połączyć się z diagnostyką. Sprawdź sieć i spróbuj jeszcze raz.</p><a href="/">Spróbuj ponownie</a></main></body></html>`;

self.addEventListener("install", () => {
  self.skipWaiting();
});

self.addEventListener("activate", (zdarzenie) => {
  zdarzenie.waitUntil(self.clients.claim());
});

// Tylko otwarcie strony przechodzi przez skrypt, a poza brakiem sieci odpowiedź jest dokładnie tą z serwera.
self.addEventListener("fetch", (zdarzenie) => {
  if (zdarzenie.request.mode !== "navigate") return;
  zdarzenie.respondWith(fetch(zdarzenie.request).catch(() => new Response(STRONA_BRAK_POLACZENIA, {
    status: 503,
    headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" },
  })));
});

function odczytajPowiadomienie(dane) {
  if (!dane) return {};
  try {
    const wynik = dane.json();
    return wynik && typeof wynik === "object" ? wynik : { tresc: typeof wynik === "string" ? wynik : "" };
  } catch (_) {
    // Treść spoza protokołu diagnostyki (np. wysłana z narzędzi przeglądarki) pokazuje się jako zwykły tekst.
    return { tresc: dane.text() };
  }
}

self.addEventListener("push", (zdarzenie) => {
  const dane = odczytajPowiadomienie(zdarzenie.data);
  const opcje = {
    body: typeof dane.tresc === "string" && dane.tresc ? dane.tresc : "Sprawdź stan serwerów.",
    icon: "/ikony/ikona-192.png",
    badge: "/ikony/znaczek-96.png",
    lang: "pl",
    data: { adres: typeof dane.adres === "string" ? dane.adres : "/" },
  };
  if (typeof dane.tag === "string" && dane.tag) {
    opcje.tag = dane.tag;
    opcje.renotify = true;
  }
  const tytul = typeof dane.tytul === "string" && dane.tytul ? dane.tytul : "Danaco Diagnostyka";
  zdarzenie.waitUntil(self.registration.showNotification(tytul, opcje));
});

async function otworzAdres(adres) {
  const okna = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
  const okno = okna.find((o) => new URL(o.url).origin === self.location.origin);
  if (okno) {
    await okno.focus();
    okno.postMessage({ typ: "otworz-adres", adres: new URL(adres).hash || "#/" });
    return;
  }
  await self.clients.openWindow(adres);
}

self.addEventListener("notificationclick", (zdarzenie) => {
  zdarzenie.notification.close();
  let adres = new URL("/", self.location.origin);
  try {
    const zadany = new URL((zdarzenie.notification.data && zdarzenie.notification.data.adres) || "/", self.location.origin);
    // Adres z powiadomienia musi prowadzić do tej strony; obcego pochodzenia nie otwieramy.
    if (zadany.origin === self.location.origin) adres = zadany;
  } catch (_) {
    // Niepoprawny adres w powiadomieniu otwiera stronę główną.
  }
  zdarzenie.waitUntil(otworzAdres(adres.href));
});
