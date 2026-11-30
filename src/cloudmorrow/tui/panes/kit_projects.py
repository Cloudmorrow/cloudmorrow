"""Projects and their .env files, in the terminal.

A `list` that binds `vault` is a list of projects (docs/QUILLS.md), and the
terminal is on your machine, so it does what `cm <quill> init`, `update`,
`clone` and `secrets import` do, on the project under the cursor: the work
is cloudmorrow/checkout.py's, the same as the command line's.

- `s` opens the project's secrets: a table, the names down and the
  environments across. There `a` adds a name to the environments ticked,
  enter changes the cell under the cursor, `r` empties it, `d` deletes the
  name everywhere and `v` shows the values.
- `i` makes a folder a project (this one, or the one you type) and reads
  its .env files in.
- `u` pulls the project's folder and writes its .env files.
- `c` clones the project's repository and writes them there.
- `m` reads the folder's .env files in again.

A list of the foundational `secret` datamodel gets `m` and `x` as well
(kit_grouped.py): the environment on screen in from a .env file, or out to
one. There a bare `.env` is `local`; for a project it is `development`.
"""

from __future__ import annotations

from pathlib import Path

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Checkbox, DataTable, Input, Label, Static

from cloudmorrow import dotenv
from cloudmorrow.checkout import (
    CheckoutError,
    Imported,
    Projects,
    Written,
    clone,
    env_files,
    environment_of,
    export_file,
    file_for,
    import_file,
    init,
    pull,
    remembered,
    remote,
    settle,
    table,
    write_all,
)
from cloudmorrow.client.api import ApiError
from cloudmorrow.tui.panes.kit import KitPane, ListPane
from cloudmorrow.tui.screens.modals import ConfirmModal, Modal, PromptModal
from cloudmorrow.tui.widgets.toolbar import Action


def said_written(written: list[Written]) -> str:
    """What writing the files did, in a line."""
    if not written:
        return "it has no secrets yet"
    parts = []
    for state, verb in (("written", "wrote"), ("unchanged", "unchanged")):
        names = [w.file for w in written if w.state == state]
        if names:
            parts.append(f"{verb} {', '.join(names)}")
    for one in written:
        if one.state == "kept":
            parts.append(f"kept {one.file} (only it has {', '.join(one.only_here)}: import it first)")
    return "; ".join(parts)


def said_imported(done: list[Imported]) -> str:
    if not done:
        return "no .env files there"
    return ", ".join(
        f"{one.file} → {one.environment} ({len(one.result['added'])} new, {len(one.result['updated'])} changed)"
        for one in done
    )


class ProjectsPane(ListPane):
    """A list of projects, with their folders on this machine."""

    BINDINGS = [
        *ListPane.BINDINGS,
        ("s", "fire('secrets')", "Secrets"),
        ("i", "fire('init')", "Init a folder"),
        ("u", "fire('update')", "Update"),
        ("c", "fire('clone')", "Clone"),
        ("m", "fire('import_env')", "Import .env"),
    ]
    WRITING = ListPane.WRITING | {"init"}

    def __init__(self, quill: dict, screen: dict, **kwargs) -> None:
        super().__init__(quill, screen, **kwargs)
        self.projects = Projects.of(screen, self.models)
        actions = list(self.ACTIONS)
        actions[1:1] = [
            Action("secrets", "Secrets", "s", hint="Its secrets: the names down, the environments across"),
            Action("init", "Init", "i", hint="Make a folder a project, its .env files read in"),
            Action("update", "Update", "u", hint="git pull, then its .env files written"),
            Action("clone", "Clone", "c", hint="Its repository into a folder, then its .env files"),
            Action("import_env", "Import .env", "m", hint="Its folder's .env files read in"),
        ]
        self.ACTIONS = self.offer(actions)

    @property
    def server(self) -> str:
        return self.api.config.api_url

    async def ask_folder(self, title: str, value: Path, detail: str = "") -> Path | None:
        text = await self.app.push_screen_wait(PromptModal(title, value=str(value), detail=detail))
        text = (text or "").strip()
        return Path(text).expanduser().resolve() if text else None

    def act_secrets(self) -> None:
        record = self.selected
        if record is not None:
            self.app.push_screen(
                SecretsModal(self.api, self.projects.vault_of(record), self.projects.name(record), writes=self.writes)
            )

    def act_init(self) -> None:
        self.init_folder()

    @work(group="ui")
    async def init_folder(self) -> None:
        folder = await self.ask_folder(
            "Init a project",
            Path.cwd(),
            "[dim]The folder: a project is made for it (or found), and its .env files are read in.[/]",
        )
        if folder is None:
            return
        try:
            record, made, done = await init(self.api, self.projects, folder)
        except CheckoutError as exc:
            self.status(str(exc), error=True)
            return
        except ApiError as exc:
            await self.went_wrong(exc)
            return
        name = self.projects.name(record)
        self.status(f"{'Made' if made else 'Found'} {name}: {said_imported(done)}.")
        self.reload()

    def _folder_of(self, record: dict) -> Path:
        return remembered(self.server, self.projects.vault_of(record)) or Path.cwd()

    def act_update(self) -> None:
        self.update_project()

    @work(group="ui")
    async def update_project(self) -> None:
        record = self.selected
        if record is None:
            return
        name = self.projects.name(record)
        folder = await self.ask_folder(f"Update {name}", self._folder_of(record), "[dim]Its folder on this machine.[/]")
        if folder is None:
            return
        if not folder.is_dir():
            self.status(f"{folder} is not there: clone it (c) first", error=True)
            return
        try:
            head = await pull(folder) if remote(folder) else ""
            await settle(self.api, self.projects.vault_of(record), folder)
            written = await write_all(self.api, self.projects, record, folder)
        except CheckoutError as exc:
            self.status(str(exc), error=True)
            return
        except ApiError as exc:
            await self.went_wrong(exc)
            return
        pulled = f"pulled ({head}); " if head else ""
        self.status(f"{name}: {pulled}{said_written(written)}.")

    def act_clone(self) -> None:
        self.clone_project()

    @work(group="ui")
    async def clone_project(self) -> None:
        record = self.selected
        if record is None:
            return
        name = self.projects.name(record)
        url = self.projects.repo_of(record)
        if not url:
            self.status(f"{name} has no repository: open it and fill one in", error=True)
            return
        folder = await self.ask_folder(
            f"Clone {name}", Path.cwd() / self.projects.vault_of(record), f"[dim]{url} goes into this folder.[/]"
        )
        if folder is None:
            return
        try:
            await clone(url, folder)
            written = await write_all(self.api, self.projects, record, folder)
        except CheckoutError as exc:
            self.status(str(exc), error=True)
            return
        except ApiError as exc:
            await self.went_wrong(exc)
            return
        self.status(f"Cloned {name} into {folder}: {said_written(written)}.")

    def act_import_env(self) -> None:
        self.import_project_env()

    @work(group="ui")
    async def import_project_env(self) -> None:
        record = self.selected
        if record is None:
            return
        name = self.projects.name(record)
        folder = await self.ask_folder(
            f"Import {name}'s .env files",
            self._folder_of(record),
            "[dim]Every .env file in it: .env is development, .env.production is production.[/]",
        )
        if folder is None:
            return
        try:
            found = env_files(folder)
            vault = self.projects.vault_of(record)
            await settle(self.api, vault, folder)
            done = [await import_file(self.api, vault, env, folder / file) for env, file in found.items()]
        except CheckoutError as exc:
            self.status(str(exc), error=True)
            return
        except ApiError as exc:
            await self.went_wrong(exc)
            return
        self.status(f"{name}: {said_imported(done)}.")
        self.reload()


class NewSecretModal(Modal[tuple[str, str, list[str]] | None]):
    """A new name: its value, and every environment it goes into at once."""

    BINDINGS = [("escape", "cancel", "Cancel")]

    def __init__(self, environments: list[str]) -> None:
        super().__init__()
        self._environments = environments

    def compose(self) -> ComposeResult:
        with Vertical(classes="modal"):
            yield Label("New secret", classes="modal-title")
            yield Input(placeholder="NAME", id="secret-name")
            yield Input(placeholder="Value", id="secret-value")
            yield Static("[dim]Set it in[/]", classes="modal-detail")
            for index, environment in enumerate(self._environments):
                yield Checkbox(environment, value=index == 0, name=environment)
            yield Static("", id="secret-wrong", classes="modal-detail")
            with Horizontal(classes="modal-buttons"):
                yield Button("Add", variant="primary", id="ok")
                yield Button("Cancel", id="cancel")

    def on_mount(self) -> None:
        self.query_one("#secret-name", Input).focus()

    def _answer(self) -> None:
        name = self.query_one("#secret-name", Input).value.strip()
        into = [box.name for box in self.query(Checkbox) if box.value]
        wrong = ""
        if not dotenv.KEY_RE.match(name):
            wrong = "A name is letters, digits and _, not starting with a digit."
        elif not into:
            wrong = "Tick at least one environment."
        if wrong:
            self.query_one("#secret-wrong", Static).update(f"[red]{wrong}[/]")
            return
        self.dismiss((name, self.query_one("#secret-value", Input).value, into))

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "secret-name":
            self.query_one("#secret-value", Input).focus()
        else:
            self._answer()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "ok":
            self._answer()
        else:
            self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)


class SecretsModal(Modal[None]):
    """A project's secrets: the names down, the environments across, a cell for each value."""

    BINDINGS = [
        ("escape", "close", "Close"),
        ("a", "add", "Add"),
        ("r", "remove", "Empty the cell"),
        ("d", "delete", "Delete the name"),
        ("v", "show", "Show values"),
    ]

    def __init__(self, api, vault: str, name: str, *, writes: bool = True) -> None:
        super().__init__()
        self.api = api
        self.vault = vault
        self._name = name
        self.writes = writes
        self.shown = False
        self.environments: list[str] = []
        self.rows: dict[str, dict[str, dict]] = {}

    def compose(self) -> ComposeResult:
        with Vertical(classes="modal modal-wide", id="secrets-modal"):
            yield Label(f"{self._name} · secrets", classes="modal-title")
            yield DataTable(id="secrets-table", cursor_type="cell", zebra_stripes=False)
            yield Static("", id="secrets-said", classes="modal-detail")

    def on_mount(self) -> None:
        self.query_one(DataTable).focus()
        self.run_worker(self.draw(), group="secrets")

    def say(self, text: str = "", *, error: bool = False) -> None:
        keys = "a add · enter change · r empty the cell · d delete · v show · esc close" if self.writes else "v show"
        line = f"[red]{text}[/]" if error else text
        self.query_one("#secrets-said", Static).update(f"{line}\n[dim]{keys}[/]" if line else f"[dim]{keys}[/]")

    async def draw(self, said: str = "") -> None:
        try:
            self.environments, self.rows = await table(self.api, self.vault, reveal=self.shown)
        except ApiError as exc:
            self.say(str(exc), error=True)
            return
        grid = self.query_one(DataTable)
        at = grid.cursor_coordinate
        grid.clear(columns=True)
        grid.add_column("Name", key="name")
        for environment in self.environments:
            grid.add_column(f"{environment} [dim]{file_for(environment)}[/]", key=environment)
        for key, cells in self.rows.items():
            grid.add_row(key, *(self._cell(cells.get(environment)) for environment in self.environments), key=key)
        if self.rows:
            grid.move_cursor(row=min(at.row, len(self.rows) - 1), column=min(max(at.column, 1), len(self.environments)))
        self.say(said or ("" if self.rows else "No secrets yet: a adds one."))

    def _cell(self, secret: dict | None) -> str:
        if secret is None:
            return "[dim]–[/]"
        if self.shown:
            return str(secret.get("value") or "") or "[dim](empty)[/]"
        return "•" * min(max(int(secret.get("length") or 0), 3), 10)

    def place(self) -> tuple[str, str] | None:
        """The name and environment under the cursor; no environment on the names' own column."""
        grid = self.query_one(DataTable)
        names = list(self.rows)
        if not names or not 0 <= grid.cursor_row < len(names):
            return None
        column = grid.cursor_column
        return names[grid.cursor_row], self.environments[column - 1] if column >= 1 else ""

    async def _write(self, doing, said: str) -> None:
        try:
            await doing
        except ApiError as exc:
            self.say(str(exc), error=True)
            return
        await self.draw(said)

    def on_data_table_cell_selected(self, event: DataTable.CellSelected) -> None:
        if self.writes:
            self.change()

    @work(group="ui")
    async def change(self) -> None:
        place = self.place()
        if place is None or not place[1]:
            return
        key, environment = place
        value = ""
        if environment in self.rows[key]:
            try:
                value = (await self.api.read_secret(key, environment, vault=self.vault)).get("value") or ""
            except ApiError as exc:
                self.say(str(exc), error=True)
                return
        typed = await self.app.push_screen_wait(
            PromptModal(f"{key} · {environment}", value=value, detail=f"[dim]{file_for(environment)}[/]")
        )
        if typed is None or typed == value:
            return
        await self._write(
            self.api.write_secret(key, typed, environment, vault=self.vault), f"{key} set in {environment}."
        )

    def action_add(self) -> None:
        if self.writes:
            self.add()

    @work(group="ui")
    async def add(self) -> None:
        answer = await self.app.push_screen_wait(NewSecretModal(self.environments))
        if answer is None:
            return
        key, value, into = answer
        there = [environment for environment in into if environment in self.rows.get(key, {})]
        if there:
            self.say(f"{key} is in {', '.join(there)} already: enter on its cell changes it.", error=True)
            return

        async def put() -> None:
            for environment in into:
                await self.api.write_secret(key, value, environment, vault=self.vault)

        await self._write(put(), f"{key} set in {', '.join(into)}.")

    def action_remove(self) -> None:
        place = self.place()
        if not self.writes or place is None or not place[1] or place[1] not in self.rows[place[0]]:
            return
        key, environment = place
        self.run_worker(
            self._write(self.api.delete_secret(key, environment, vault=self.vault), f"{key} out of {environment}."),
            group="ui",
        )

    def action_delete(self) -> None:
        if self.writes and self.place() is not None:
            self.delete()

    @work(group="ui")
    async def delete(self) -> None:
        key = self.place()[0]
        sure = await self.app.push_screen_wait(
            ConfirmModal(f"Delete {key}?", detail="[dim]It is taken out of every environment of this project.[/]")
        )
        if not sure:
            return

        async def drop() -> None:
            for environment in list(self.rows[key]):
                await self.api.delete_secret(key, environment, vault=self.vault)

        await self._write(drop(), f"{key} deleted.")

    def action_show(self) -> None:
        self.shown = not self.shown
        self.run_worker(self.draw(), group="secrets")

    def action_close(self) -> None:
        self.dismiss(None)


class SecretFiles:
    """`m` and `x` on a list of the foundational `secret`: the environment on screen, in from a file or out to one.

    Mixed into kit_grouped.py's pane, which knows nothing of secrets: the
    vault and environment are two of its levels, read here by name.
    """

    @property
    def secrets(self) -> bool:
        return self.model_id == "secret"

    def file_actions(self) -> list[Action]:
        if not self.secrets:
            return []
        actions = [Action("export_env", "Export .env", "x", hint="The environment on screen into a .env file")]
        if self.writes:
            actions.insert(
                0, Action("import_env", "Import .env", "m", hint="A .env file into the environment on screen")
            )
        return actions

    def place(self) -> tuple[str, str]:
        """The vault and environment on screen."""
        chosen = {f["name"]: v for f, v in zip(self.levels, self.chosen, strict=False) if v}
        return chosen.get("vault") or "default", chosen.get("environment") or "local"

    def act_import_env(self) -> None:
        if self.secrets and self.writes:
            self.run_worker(self.import_env_file(), group="ui")

    def act_export_env(self) -> None:
        if self.secrets:
            self.run_worker(self.export_env_file(), group="ui")

    async def import_env_file(self: KitPane) -> None:
        vault, environment = self.place()
        text = await self.app.push_screen_wait(
            PromptModal(
                f"Import into {vault} · {environment}",
                value=str(Path.cwd() / file_for(environment, dotenv.DEFAULT_ENVIRONMENT)),
                detail="[dim]A .env file on this machine.[/]",
            )
        )
        path = Path((text or "").strip()).expanduser()
        if not (text or "").strip():
            return
        if not path.is_file():
            self.status(f"no such file: {path}", error=True)
            return
        into = environment or environment_of(path.name, dotenv.DEFAULT_ENVIRONMENT) or dotenv.DEFAULT_ENVIRONMENT
        try:
            done = await import_file(self.api, vault, into, path)
        except CheckoutError as exc:
            self.status(str(exc), error=True)
            return
        except ApiError as exc:
            await self.went_wrong(exc)
            return
        self.status(f"{said_imported([done])}.")
        self.reload()

    async def export_env_file(self: KitPane) -> None:
        vault, environment = self.place()
        text = await self.app.push_screen_wait(
            PromptModal(
                f"Export {vault} · {environment}",
                value=str(Path.cwd() / file_for(environment, dotenv.DEFAULT_ENVIRONMENT)),
                detail="[dim]Written private (mode 600). A file with keys the vault lacks is left alone.[/]",
            )
        )
        if not (text or "").strip():
            return
        path = Path(text.strip()).expanduser()
        try:
            written = await export_file(self.api, vault, environment, path)
        except CheckoutError as exc:
            self.status(str(exc), error=True)
            return
        except ApiError as exc:
            await self.went_wrong(exc)
            return
        self.status(f"{said_written([written])}.")
