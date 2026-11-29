# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""`tv_ui_capture_screenshot` ohne echten Browser.

Geprueft wird die Python-Entscheidungslogik: Ablageort-Vorrang (`out_file`
vor `TV_SCREENSHOT_DIR`, `nicht_eingerichtet` ohne beides), dass ein leeres
`data`-Feld der CDP-Antwort NICHT zu einer 0-Byte-Datei fuehrt, und dass ein
Selektor ohne Treffer weder eine Datei schreibt noch den Screenshot-Aufruf
ueberhaupt absetzt. Ob `Page.captureScreenshot` und die JS-Sonde am echten
TradingView dieselben Werte liefern, beweist kein Unit-Test -- dafuer der
Live-Abnahmetest.

Die gespeicherte Antwort ist ein echtes 1x1-PNG (68 Byte, base64) -- die
PNG-Signatur und der `IHDR`-Chunk sind damit real, nicht behauptet; der Test
auf gueltige Bildmasse prueft `width`/`height` gegen den tatsaechlich
dekodierten Header.
"""

from __future__ import annotations

import asyncio
from typing import Optional

from tools import ui_capture

# Echtes 1x1-Pixel-PNG (68 Byte) -- verifiziert per `struct.unpack(">II", ...)`
# auf width=1, height=1 vor der Verwendung hier.
_EIN_PIXEL_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


class _FakeCaptureClient:
    """Nimmt sowohl `evaluate()` (Selektor-Sonde) als auch `call()`
    (`Page.captureScreenshot`) entgegen -- keiner der bestehenden
    Test-Clients aus `conftest.py` skriptet beides zugleich."""

    def __init__(self, *, evaluate_responses=None, call_response=None) -> None:
        self._evaluate_responses = list(evaluate_responses or [])
        self._call_response = call_response if call_response is not None else {}
        self.evaluate_calls: list[str] = []
        self.call_calls: list[tuple[str, Optional[dict]]] = []

    async def evaluate(self, expression: str, **_kwargs):
        self.evaluate_calls.append(expression)
        if not self._evaluate_responses:
            raise AssertionError(f"keine evaluate-Antwort mehr vorbereitet fuer {expression!r}")
        return self._evaluate_responses.pop(0)

    async def call(self, method: str, params: Optional[dict] = None, **_kwargs) -> dict:
        self.call_calls.append((method, params))
        return self._call_response


def _patch_resolver(monkeypatch, client) -> None:
    async def fake_resolver(overrides, *, config=None):
        return client, config, None

    monkeypatch.setattr(ui_capture, "resolve_chart_client", fake_resolver)


# -- Eingabepruefung ----------------------------------------------------------


def test_leerer_out_file_ist_invalid_parameter() -> None:
    ergebnis = asyncio.run(ui_capture.ui_capture_screenshot({"out_file": "   "}))
    assert ergebnis["ok"] is False
    assert ergebnis["status"] == "invalid_parameter"


def test_leerer_selector_ist_invalid_parameter() -> None:
    ergebnis = asyncio.run(ui_capture.ui_capture_screenshot({"selector": "   "}))
    assert ergebnis["ok"] is False
    assert ergebnis["status"] == "invalid_parameter"


# -- Ablageort: nicht_eingerichtet --------------------------------------------


def test_ohne_out_file_und_ohne_env_meldet_nicht_eingerichtet(monkeypatch, tmp_path) -> None:
    monkeypatch.delenv("TV_SCREENSHOT_DIR", raising=False)
    monkeypatch.setattr("config.ENV_FILE_CANDIDATES", ())
    monkeypatch.chdir(tmp_path)

    # Kein Client-Resolver gepatcht: bleibt ungenutzt, wenn der Ablageort
    # schon vorher scheitert -- ein Aufruf davon waere ein Fehler im Tool.
    def fehlschlagender_resolver(*_args, **_kwargs):
        raise AssertionError("resolve_chart_client haette nicht aufgerufen werden duerfen")

    monkeypatch.setattr(ui_capture, "resolve_chart_client", fehlschlagender_resolver)

    ergebnis = asyncio.run(ui_capture.ui_capture_screenshot({}))

    assert ergebnis["ok"] is False
    assert ergebnis["status"] == "nicht_eingerichtet"
    assert "TV_SCREENSHOT_DIR" in ergebnis["data"]["grund"]
    assert list(tmp_path.iterdir()) == []


# -- gespeicherte Antwort -> gueltige Bilddatei -------------------------------


def test_ganze_seite_schreibt_gueltiges_png_nach_out_file(monkeypatch, tmp_path) -> None:
    ziel = tmp_path / "bild.png"
    client = _FakeCaptureClient(call_response={"data": _EIN_PIXEL_PNG_B64})
    _patch_resolver(monkeypatch, client)

    ergebnis = asyncio.run(ui_capture.ui_capture_screenshot({"out_file": str(ziel)}))

    assert ergebnis["ok"] is True
    assert ergebnis["status"] == "ok"
    assert ergebnis["data"]["out_file"] == str(ziel)
    assert ergebnis["data"]["width"] == 1
    assert ergebnis["data"]["height"] == 1
    assert ergebnis["data"]["byte_size"] == 68
    assert ergebnis["data"]["selector"] is None
    assert ergebnis["side_effects"] == []

    assert ziel.is_file()
    assert ziel.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    # Kein clip -- die ganze Seite ist die Vorgabe.
    [(methode, params)] = client.call_calls
    assert methode == "Page.captureScreenshot"
    assert "clip" not in params
    assert client.evaluate_calls == []


def test_env_verzeichnis_erzeugt_eigenen_dateinamen(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("TV_SCREENSHOT_DIR", str(tmp_path))
    client = _FakeCaptureClient(call_response={"data": _EIN_PIXEL_PNG_B64})
    _patch_resolver(monkeypatch, client)

    ergebnis = asyncio.run(ui_capture.ui_capture_screenshot({}))

    assert ergebnis["ok"] is True
    erzeugte = list(tmp_path.iterdir())
    assert len(erzeugte) == 1
    assert erzeugte[0].suffix == ".png"
    assert ergebnis["data"]["out_file"] == str(erzeugte[0])


def test_out_file_schlaegt_env_verzeichnis(monkeypatch, tmp_path) -> None:
    env_verzeichnis = tmp_path / "env"
    env_verzeichnis.mkdir()
    monkeypatch.setenv("TV_SCREENSHOT_DIR", str(env_verzeichnis))
    ziel = tmp_path / "explizit.png"
    client = _FakeCaptureClient(call_response={"data": _EIN_PIXEL_PNG_B64})
    _patch_resolver(monkeypatch, client)

    ergebnis = asyncio.run(ui_capture.ui_capture_screenshot({"out_file": str(ziel)}))

    assert ergebnis["ok"] is True
    assert ergebnis["data"]["out_file"] == str(ziel)
    assert list(env_verzeichnis.iterdir()) == []


# -- leeres data-Feld: ok:false, KEINE 0-Byte-Datei ---------------------------


def test_leeres_data_feld_ist_ok_false_ohne_datei(monkeypatch, tmp_path) -> None:
    ziel = tmp_path / "bild.png"
    client = _FakeCaptureClient(call_response={"data": ""})
    _patch_resolver(monkeypatch, client)

    ergebnis = asyncio.run(ui_capture.ui_capture_screenshot({"out_file": str(ziel)}))

    assert ergebnis["ok"] is False
    assert ergebnis["status"] == "leere_antwort"
    assert not ziel.exists()


def test_fehlendes_data_feld_ist_ok_false_ohne_datei(monkeypatch, tmp_path) -> None:
    ziel = tmp_path / "bild.png"
    client = _FakeCaptureClient(call_response={})
    _patch_resolver(monkeypatch, client)

    ergebnis = asyncio.run(ui_capture.ui_capture_screenshot({"out_file": str(ziel)}))

    assert ergebnis["ok"] is False
    assert ergebnis["status"] == "leere_antwort"
    assert not ziel.exists()


# -- Selektor ohne Treffer: ok:false, eigener status, KEINE Datei ------------


def test_selector_ohne_treffer_schreibt_keine_datei_und_ruft_screenshot_nicht_auf(
    monkeypatch, tmp_path
) -> None:
    ziel = tmp_path / "bild.png"
    client = _FakeCaptureClient(
        evaluate_responses=[{"ok": False, "reason": "selector_not_found"}],
        call_response={"data": _EIN_PIXEL_PNG_B64},
    )
    _patch_resolver(monkeypatch, client)

    ergebnis = asyncio.run(
        ui_capture.ui_capture_screenshot({"out_file": str(ziel), "selector": "#gibtsnicht"})
    )

    assert ergebnis["ok"] is False
    assert ergebnis["status"] == "selector_not_found"
    assert ergebnis["data"]["selector"] == "#gibtsnicht"
    assert not ziel.exists()
    # Der Screenshot-Aufruf selbst darf gar nicht erst abgesetzt werden.
    assert client.call_calls == []


def test_selector_mit_treffer_setzt_clip_aus_dem_gemessenen_rechteck(monkeypatch, tmp_path) -> None:
    ziel = tmp_path / "ausschnitt.png"
    client = _FakeCaptureClient(
        evaluate_responses=[
            {"ok": True, "rect": {"left": 10.0, "top": 20.0, "width": 300.0, "height": 40.0}}
        ],
        call_response={"data": _EIN_PIXEL_PNG_B64},
    )
    _patch_resolver(monkeypatch, client)

    ergebnis = asyncio.run(
        ui_capture.ui_capture_screenshot({"out_file": str(ziel), "selector": '[data-name="legend"]'})
    )

    assert ergebnis["ok"] is True
    assert ergebnis["data"]["selector"] == '[data-name="legend"]'
    [(methode, params)] = client.call_calls
    assert methode == "Page.captureScreenshot"
    assert params["clip"] == {"x": 10.0, "y": 20.0, "width": 300.0, "height": 40.0, "scale": 1}
