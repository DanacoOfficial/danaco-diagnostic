import { Terminal } from "@xterm/xterm";
import { FitAddon } from "@xterm/addon-fit";
import { Unicode11Addon } from "@xterm/addon-unicode11";
import arkuszXterm from "@xterm/xterm/css/xterm.css";
import { ustawKorzen } from "./styl-csp.js";

const KROJ_PISMA = 'ui-monospace, "Cascadia Mono", Consolas, "SF Mono", Menlo, "DejaVu Sans Mono", monospace';
const PRZEWIJANIE_WIERSZY = 5000;
const OPOZNIENIE_DOPASOWANIA_MS = 80;

const MOTYW = {
  background: "#FFFFFF",
  foreground: "#18233B",
  cursor: "#131D33",
  cursorAccent: "#FFFFFF",
  selectionBackground: "rgba(253, 208, 0, 0.45)",
  selectionInactiveBackground: "rgba(253, 208, 0, 0.25)",
  black: "#18233B", red: "#B3362D", green: "#17714A", yellow: "#7A6100",
  blue: "#0A5F8C", magenta: "#7B3FA0", cyan: "#0B6A75", white: "#5A6573",
  brightBlack: "#5F6A7A", brightRed: "#C0392F", brightGreen: "#1B7F52", brightYellow: "#856800",
  brightBlue: "#0A6BA0", brightMagenta: "#8B49B0", brightCyan: "#0E7683", brightWhite: "#3B4658",
};

const WLASNY_STYL = `
:host { display: block; height: 100%; min-height: 0; }
.obszar { height: 100%; background: ${MOTYW.background}; overflow: hidden; }
.obszar .xterm { box-sizing: border-box; height: 100%; padding: 8px 4px 8px 10px; }
.obszar .xterm-viewport { background-color: ${MOTYW.background} !important; }
.obszar:focus-within { outline: 2px solid var(--fokus, #7A6100); outline-offset: -2px; }
`;

const kodowanie = new TextEncoder();

Terminal.strings.promptLabel = "Terminal: wpisz polecenie";
Terminal.strings.tooMuchOutput = "Za dużo wyniku do odczytania na głos. Przejdź do wierszy ręcznie.";

export function utworz({ rodzic, przyDanych, przyRozmiarze, przyTytule }) {
  const gospodarz = document.createElement("div");
  gospodarz.className = "terminal-gospodarz";
  const korzen = gospodarz.attachShadow({ mode: "open" });
  const arkusz = new CSSStyleSheet();
  arkusz.replaceSync(arkuszXterm + WLASNY_STYL);
  korzen.adoptedStyleSheets = [arkusz];
  const obszar = document.createElement("div");
  obszar.className = "obszar";
  korzen.appendChild(obszar);
  rodzic.appendChild(gospodarz);

  ustawKorzen(korzen);
  const terminal = new Terminal({
    cursorBlink: true,
    fontFamily: KROJ_PISMA,
    fontSize: 14,
    lineHeight: 1.15,
    scrollback: PRZEWIJANIE_WIERSZY,
    minimumContrastRatio: 4.5,
    allowProposedApi: true,
    theme: MOTYW,
  });
  const dopasowanie = new FitAddon();
  terminal.loadAddon(dopasowanie);
  terminal.loadAddon(new Unicode11Addon());
  terminal.unicode.activeVersion = "11";
  terminal.open(obszar);

  let zniszczony = false;
  let czasDopasowania = 0;

  function zaznaczenie() {
    return terminal.getSelection();
  }
  async function kopiuj() {
    const tekst = zaznaczenie();
    if (!tekst) return false;
    try {
      await navigator.clipboard.writeText(tekst);
      return true;
    } catch (_) {
      return false;
    }
  }
  async function wklejZSchowka() {
    try {
      const tekst = await navigator.clipboard.readText();
      if (tekst) terminal.paste(tekst);
      return true;
    } catch (_) {
      return false;
    }
  }

  terminal.attachCustomKeyEventHandler((zdarzenie) => {
    if (zdarzenie.type !== "keydown") return true;
    const kopiowanie = (zdarzenie.ctrlKey && zdarzenie.shiftKey && zdarzenie.code === "KeyC") || (zdarzenie.ctrlKey && !zdarzenie.shiftKey && zdarzenie.code === "Insert");
    if (kopiowanie) {
      kopiuj();
      return false;
    }
    const wklejanie = (zdarzenie.ctrlKey && zdarzenie.shiftKey && zdarzenie.code === "KeyV") || (zdarzenie.shiftKey && !zdarzenie.ctrlKey && zdarzenie.code === "Insert");
    return !wklejanie;
  });

  terminal.onData((tekst) => przyDanych(kodowanie.encode(tekst)));
  terminal.onBinary((tekst) => przyDanych(Uint8Array.from(tekst, (znak) => znak.charCodeAt(0))));
  terminal.onResize(({ cols, rows }) => przyRozmiarze(cols, rows));
  if (przyTytule) terminal.onTitleChange(przyTytule);

  function dopasuj() {
    if (zniszczony || !gospodarz.isConnected || obszar.clientWidth < 40 || obszar.clientHeight < 40) return;
    dopasowanie.fit();
  }
  const obserwator = new ResizeObserver(() => {
    clearTimeout(czasDopasowania);
    czasDopasowania = setTimeout(dopasuj, OPOZNIENIE_DOPASOWANIA_MS);
  });
  obserwator.observe(gospodarz);
  dopasuj();

  return {
    element: gospodarz,
    zapisz: (bajty, poZapisie) => terminal.write(bajty, poZapisie),
    fokus: () => terminal.focus(),
    dopasuj,
    rozmiar: () => ({ kolumny: terminal.cols, wiersze: terminal.rows }),
    zaznaczenie,
    kopiuj,
    wklej: wklejZSchowka,
    wklejTekst: (tekst) => terminal.paste(tekst),
    wyslij: (tekst) => przyDanych(kodowanie.encode(tekst)),
    wylaczWejscie: (wylaczone) => { terminal.options.disableStdin = !!wylaczone; },
    tekstEkranu: () => {
      const bufor = terminal.buffer.active;
      const wiersze = [];
      for (let i = Math.max(0, bufor.length - terminal.rows); i < bufor.length; i += 1) {
        const wiersz = bufor.getLine(i);
        if (wiersz) wiersze.push(wiersz.translateToString(true));
      }
      return wiersze.join("\n");
    },
    zniszcz: () => {
      zniszczony = true;
      clearTimeout(czasDopasowania);
      obserwator.disconnect();
      terminal.dispose();
      gospodarz.remove();
    },
  };
}
