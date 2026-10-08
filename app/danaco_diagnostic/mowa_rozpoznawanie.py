"""Rozpoznawanie mowy w środowisku Pythona programu „python-mowa” (faster-whisper); nie importuje reszty programu diagnostyki.

Pierwszy wiersz standardowego wejścia to parametry (JSON: model, jezyk, watki), reszta wejścia to nagranie (WebM/Opus, MP4,
WAV). Wynik to jeden wiersz JSON `{"tekst": ..., "czas_nagrania_s": ...}` na standardowym wyjściu.
"""

import io
import json
import sys

MAKS_PARAMETROW_B = 4096
MAKS_NAGRANIA_B = 8 * 1024 * 1024  # zapas ponad limit usługi (asystent.MAKS_NAGRANIA_B): ten skrypt nie zna ustawień usługi


def main() -> int:
    parametry = json.loads(sys.stdin.buffer.readline(MAKS_PARAMETROW_B))
    nagranie = sys.stdin.buffer.read(MAKS_NAGRANIA_B + 1)
    if not nagranie or len(nagranie) > MAKS_NAGRANIA_B:
        print(json.dumps({"tekst": "", "czas_nagrania_s": 0.0}))
        return 0
    from faster_whisper import WhisperModel

    model = WhisperModel(str(parametry["model"]), device="cpu", compute_type="int8", cpu_threads=int(parametry.get("watki", 8)))
    # Nagranie uszkodzone albo bez mowy daje pusty tekst, a nie błąd: strona pokazuje wtedy „Nie usłyszałem nic wyraźnego”.
    try:
        segmenty, informacje = model.transcribe(
            io.BytesIO(nagranie), language=str(parametry.get("jezyk", "pl")), beam_size=1, vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 400}, condition_on_previous_text=False, without_timestamps=True,
        )
        tekst = " ".join(segment.text.strip() for segment in segmenty).strip()
        czas = round(float(informacje.duration), 2)
    except Exception:  # noqa: BLE001 — zob. komentarz wyżej
        tekst, czas = "", 0.0
    print(json.dumps({"tekst": tekst, "czas_nagrania_s": czas}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
