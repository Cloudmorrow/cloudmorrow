"""Projects and secrets in the terminal: a project's table of secrets, and .env files in and out.

A list that binds `vault` is kit_projects.py's, with secrets, init, update,
clone and import on its toolbar; `s` opens the project's secrets, the names
down and the environments across. A list of `secret` gets `m` (a .env file
into the environment on screen) and `x` (the environment out to one). The
work is checkout.py's, tested in test_checkout.py and, against a real server
and git, in test_kit_projects_cli.py.
"""

from __future__ import annotations

import copy

from textual.widgets import Checkbox, DataTable, Input

from cloudmorrow.tui.panes.kit import pane_for
from cloudmorrow.tui.panes.kit_grouped import GroupedListPane
from cloudmorrow.tui.panes.kit_projects import NewSecretModal, ProjectsPane, SecretsModal
from cloudmorrow.tui.screens.modals import PromptModal
from tests.tui_harness import open_secrets, settle
from tests.tui_quills import SECRETS_QUILL


async def breathe(pilot) -> None:
    await pilot.pause()
    await pilot.pause()


def projects_quill() -> dict:
    project = {
        "id": "devlist.project",
        "label": "Project",
        "title": "name",
        "access": "write",
        "fields": [
            {"name": "name", "kind": "string", "label": "Name", "required": True},
            {"name": "repo", "kind": "url", "label": "Repository"},
            {"name": "vault", "kind": "string", "label": "Vault", "indexed": True},
        ],
    }
    quill = copy.deepcopy(SECRETS_QUILL) | {"id": "devlist", "name": "Devlist"}
    quill["models"] = {**quill["models"], "devlist.project": project}
    quill["screens"] = [
        {
            "id": "projects",
            "kit": "list",
            "label": "Projects",
            "model": "devlist.project",
            "title": "name",
            "vault": "vault",
            "repo": "repo",
        },
        *quill["screens"],
    ]
    return quill


def test_a_list_that_binds_a_vault_is_projects_with_their_folders():
    quill = projects_quill()
    pane = pane_for(quill, quill["screens"][0])
    assert isinstance(pane, ProjectsPane)
    assert [a.id for a in pane.ACTIONS][:6] == ["new_record", "secrets", "init", "update", "clone", "import_env"]
    secrets = pane_for(quill, quill["screens"][1])
    assert isinstance(secrets, GroupedListPane)
    assert {"import_env", "export_env"} <= {a.id for a in secrets.ACTIONS}


async def test_the_environment_on_screen_goes_out_to_a_file_and_comes_back_in(app, tmp_path):
    async with app.run_test(size=(120, 36)) as pilot:
        screen = await open_secrets(app, pilot)
        pane = screen.query_one(GroupedListPane)
        pane.stand(0, "verticore")
        await settle(app, pilot)
        assert pane.place() == ("verticore", "local")

        out = tmp_path / ".env"
        pane.fire("export_env")
        await breathe(pilot)
        assert isinstance(app.screen, PromptModal)
        app.screen.query_one(Input).value = str(out)
        await pilot.press("enter")
        await breathe(pilot)
        await settle(app, pilot)
        assert "API_URL=" in out.read_text()
        assert out.stat().st_mode & 0o777 == 0o600

        (tmp_path / ".env.local").write_text("NEW_KEY=fresh\n")
        pane.fire("import_env")
        await breathe(pilot)
        app.screen.query_one(Input).value = str(tmp_path / ".env.local")
        await pilot.press("enter")
        await breathe(pilot)
        await settle(app, pilot)
        assert app.client.secret_imports == [("verticore", "local", {"NEW_KEY": "fresh"})]
        assert "NEW_KEY" in [r["fields"]["key"] for r in pane.records]


async def test_a_projects_secrets_are_a_table_of_names_by_environment(app):
    client = app.client
    async with app.run_test(size=(140, 40)) as pilot:
        await client.import_secrets({"DB_URL": "postgres://here", "DEBUG": "true"}, "development", vault="myapp")
        await client.import_secrets({"DB_URL": "postgres://prod"}, "production", vault="myapp")
        await client.import_secrets({"DB_URL": "postgres://stage"}, "staging", vault="myapp")
        modal = SecretsModal(client, "myapp", "My App")
        app.push_screen(modal)
        await breathe(pilot)
        grid = modal.query_one(DataTable)
        # The three every project is offered, then any other it has.
        assert modal.environments == ["development", "production", "test", "staging"]
        assert list(modal.rows) == ["DB_URL", "DEBUG"]
        assert "postgres" not in str(grid.get_row("DB_URL"))
        await pilot.press("v")
        await breathe(pilot)
        assert grid.get_row("DB_URL")[1:3] == ["postgres://here", "postgres://prod"]

        # A new name, with its value, into the environments ticked.
        await pilot.press("a")
        await breathe(pilot)
        assert isinstance(app.screen, NewSecretModal)
        app.screen.query_one("#secret-name", Input).value = "API_KEY"
        app.screen.query_one("#secret-value", Input).value = "abc"
        boxes = {box.name: box for box in app.screen.query(Checkbox)}
        assert [name for name, box in boxes.items() if box.value] == ["development"]
        boxes["test"].value = True
        await pilot.click("#ok")
        await breathe(pilot)
        await breathe(pilot)
        assert sorted(modal.rows["API_KEY"]) == ["development", "test"]
        assert await client.export_secrets("test", vault="myapp") == {"API_KEY": "abc"}

        # The cell under the cursor: changed with enter, emptied with r.
        grid.move_cursor(row=list(modal.rows).index("DEBUG"), column=2)
        await pilot.press("enter")
        await breathe(pilot)
        app.screen.query_one(Input).value = "false"
        await pilot.press("enter")
        await breathe(pilot)
        await breathe(pilot)
        assert await client.export_secrets("production", vault="myapp") == {
            "DB_URL": "postgres://prod",
            "DEBUG": "false",
        }
        grid.move_cursor(row=list(modal.rows).index("DEBUG"), column=2)
        await pilot.press("r")
        await breathe(pilot)
        await breathe(pilot)
        assert "DEBUG" not in await client.export_secrets("production", vault="myapp")

        # A name deleted is gone from every environment.
        grid.move_cursor(row=list(modal.rows).index("DB_URL"), column=1)
        await pilot.press("d")
        await breathe(pilot)
        await pilot.press("y")
        await breathe(pilot)
        await breathe(pilot)
        assert "DB_URL" not in modal.rows
        assert modal.environments == ["development", "production", "test"]
