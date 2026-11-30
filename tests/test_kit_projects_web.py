"""A project's page in the browser: its tasks, its table of secrets, the commands to copy.

The page was driven in a browser at 390 and 1280 pixels (the Devlist fixture
and DevProject). What a test holds on to is what goes wrong quietly: the
file not being served, the rule for which file is which environment drifting
from the command line's, a value fetched before it is asked for, and the
field that says where a project's secrets are kept becoming a box somebody
can empty, which once cut a renamed project off from its secrets.
"""

from __future__ import annotations

import re

from cloudmorrow import checkout
from cloudmorrow.server.routes.web import WEB, asset_version
from tests.conftest import js_code

PROJECTS_JS = (WEB / "kit_projects.js").read_text(encoding="utf-8")
KIT_JS = (WEB / "kit.js").read_text(encoding="utf-8")
APP_CSS = (WEB / "app.css").read_text(encoding="utf-8")


def test_it_is_served_and_wired_in(client):
    version = asset_version()
    assert '@import "./kit_projects.css";' in APP_CSS
    assert 'import { projectsSheet } from "./kit_projects.js";' in KIT_JS
    for name in ("kit_projects.js", "kit_projects.css"):
        assert client.get(f"/app/{version}/{name}").status_code == 200, name


def test_the_files_and_environments_are_the_command_lines():
    named = re.search(r"export const ENVIRONMENTS = \[(.*?)\];", PROJECTS_JS).group(1)
    assert tuple(re.findall(r'"([a-z]+)"', named)) == checkout.ENVIRONMENTS
    assert f'const PLAIN = "{checkout.PLAIN}";' in PROJECTS_JS
    assert f'const WAS_PLAIN = "{checkout.WAS_PLAIN}";' in PROJECTS_JS
    # A browser saves `.env` without its dot: the same file, read back in.
    assert 'if (name === "env" || name.startsWith("env.")) name = "." + name;' in PROJECTS_JS


def test_where_the_secrets_are_kept_is_never_a_box_on_the_sheet():
    assert 'const kept = onScreen && screen.kit === "list" ? screen.vault : null;' in KIT_JS
    assert "f.name !== kept &&" in KIT_JS
    # Written once, and the sheet told, so its next save is over what was written.
    assert "if (record.fields[screen.vault] || !mayWrite(model)) return vaultOf(screen, model, record);" in PROJECTS_JS
    assert "took(changed);" in PROJECTS_JS
    assert "if (editor === ed) ed.record = changed;" in KIT_JS


def test_a_value_is_not_sent_until_it_is_asked_for():
    assert 'vaultQuery(vault, shown ? "&reveal=true" : "")' in PROJECTS_JS
    assert "let shown = false;" in PROJECTS_JS


def test_a_new_name_goes_into_every_environment_ticked():
    assert 'form.querySelectorAll(".secret-envs input:checked")' in PROJECTS_JS
    put = 'for (const environment of into) await api("PUT", itemUrl(vault, key), { value, environment });'
    assert put in PROJECTS_JS


def test_every_question_is_a_sheet_on_the_page():
    code = js_code(PROJECTS_JS)
    for word in ("confirm(", "prompt(", "alert("):
        assert not re.search(rf"(?<![A-Za-z.]){re.escape(word)}", code), word


def test_a_projects_page_is_what_the_screen_names_and_the_rest_is_its_settings():
    assert "settings: true," in PROJECTS_JS
    # The fields the screen names are the page; the others are drawn for the settings, at /settings.
    assert "const split = !!(own && own.settings && onScreen && wanted);" in KIT_JS
    assert 'const inSettings = split && arg.endsWith("/settings");' in KIT_JS
    assert "const aside = (f) => split && !wanted.has(f.name);" in KIT_JS
    # Deleting it is a setting too, and from there the way out is the list, not the page of what is gone.
    assert "(!split || inSettings);" in KIT_JS
    assert "if (inSettings) { replace(left); renderRoute(); }" in KIT_JS
    kit_css = (WEB / "kit.css").read_text(encoding="utf-8")
    assert (
        "main.has-settings:not(.in-settings) :is(.sheet-aside, .space-people, .history-slot) { display: none; }"
        in kit_css
    )
