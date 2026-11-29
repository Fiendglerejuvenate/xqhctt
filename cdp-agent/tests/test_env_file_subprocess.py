# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Ein frisch gestarteter Prozess sieht die `.env` — im Subprozess belegt.

Die Fussangel aus: Ein vom MCP-Client gestarteter Server erbt die `.env`
des Projekts **nicht**. In derselben Python-Sitzung laesst sich das nicht
ehrlich pruefen, weil dort bereits alles geladen ist. Diese Tests starten
deshalb echte Prozesse mit kontrollierter Umgebung.
"""

from __future__ import annotations

import json
import subprocess
import sys

from conftest import AGENT_ROOT

# Ein Aufruf, der nur die Aufloesung ausgibt — ohne Browser, ohne Netzzugriff.
# Die zu lesende `.env` kommt als Argument herein: die echten Kandidaten haengen
# am Modulpfad, sodass ein Test sonst unbemerkt die Projekt-`.env` laese und aus
# dem falschen Grund gruen waere.
DUMP_CONFIG = (
    "import sys, json, pathlib;"
    f" sys.path.append({str(AGENT_ROOT)!r});"
    " from config import load_config;"
    " c = load_config(env_file_candidates=(pathlib.Path(sys.argv[1]),));"
    " print(json.dumps({'browser': c.browser, 'port': c.debug_port,"
    " 'profile': c.profile, 'sources': c.sources}))"
)


def _clean_env(**extra: str) -> dict:
    """Umgebung ohne jede TV_-Variable, plus die ausdruecklich gesetzten."""
    base = {
        key: value
        for key, value in __import__("os").environ.items()
        if not key.startswith("TV_")
    }
    base.update(extra)
    return base


def _resolve_in_subprocess(tmp_path, env_file_content: str, **env: str) -> dict:
    env_file = tmp_path / ".env"
    env_file.write_text(env_file_content, encoding="utf-8")
    completed = subprocess.run(
        [sys.executable, "-c", DUMP_CONFIG, str(env_file)],
        env=_clean_env(**env),
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    return json.loads(completed.stdout)


def test_prozess_ohne_tv_variablen_sieht_die_env_datei(tmp_path) -> None:
    """Die Datei wirkt, obwohl die Prozess-Umgebung keine TV_-Variable kennt."""
    result = _resolve_in_subprocess(
        tmp_path, "TV_BROWSER=brave\nTV_DEBUG_PORT=9333\nTV_BROWSER_PROFILE=D:\\tv\n"
    )
    assert result["browser"] == "brave"
    assert result["port"] == 9333
    assert result["profile"] == "D:\\tv"
    assert result["sources"]["browser"] == ".env"


def test_der_env_block_des_server_eintrags_schlaegt_die_env_datei(tmp_path) -> None:
    """Was der MCP-Client im `env`-Block uebergibt, landet in der Prozess-Umgebung."""
    result = _resolve_in_subprocess(tmp_path, "TV_BROWSER=brave\n", TV_BROWSER="edge")
    assert result["browser"] == "edge"
    assert result["sources"]["browser"] == "prozess-env"


def test_cli_als_eigener_prozess_loest_identisch_auf(tmp_path) -> None:
    """Die CLI ist ein eigener Prozess — auch dort keine zweite Wahrheit.

    Die CLI liest zusaetzlich die echte Projekt-`.env`. Waehlt die einen Satz
    (`TV_TARGET`), gaelten dort andere Variablennamen -- deshalb waehlt der
    Test den Satz selbst in der Prozess-Umgebung und ist damit unabhaengig
    davon, ob und wie die Projekt-`.env` eingerichtet ist.
    """
    umgebung = dict(
        TV_BROWSER="brave", TV_TARGET="dev", TV_DEV_DEBUG_PORT="9333", TV_DEV_BROWSER_PROFILE="D:\\tv"
    )
    direkt = _resolve_in_subprocess(tmp_path, "", **umgebung)
    completed = subprocess.run(
        [sys.executable, str(AGENT_ROOT / "cli" / "main.py"), "tv_system_get_health", "--json"],
        env=_clean_env(**umgebung),
        capture_output=True,
        text=True,
    )
    result = json.loads(completed.stdout)
    assert result["browser"] == direkt["browser"] == "brave"
    assert result["port"] == direkt["port"] == 9333
    assert result["sources"]["browser"] == "prozess-env"


def test_ein_cli_flag_schlaegt_auch_die_prozess_umgebung() -> None:
    """Stufe 1 gegen Stufe 2, quer durch die echte CLI."""
    completed = subprocess.run(
        [sys.executable, str(AGENT_ROOT / "cli" / "main.py"), "tv_system_get_health", "--json",
         "--browser", "chrome", "--port", "9444"],
        env=_clean_env(TV_BROWSER="brave", TV_DEBUG_PORT="9333"),
        capture_output=True,
        text=True,
    )
    result = json.loads(completed.stdout)
    assert result["browser"] == "chrome"
    assert result["port"] == 9444
    assert result["sources"] == {**result["sources"], "browser": "cli-flag", "port": "cli-flag"}
