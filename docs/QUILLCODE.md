# Quill code: everything a Quill does, in the Quill

A Quill is TOML and Python. `quill.toml` declares everything it is and does
— its data, its screens, what can be done in it, and when its code runs —
and `quill.py` holds the code: its views, actions, hooks, jobs, webhooks,
APIs and machine handlers. The code runs inside the server in a sandbox,
through the same gate as everybody, and the Quill is still one description
for the phone, the web app, the terminal, the command line and an
assistant.

This page is the contract for a Quill's code. [QUILLS.md](QUILLS.md) is the
contract for the rest — datamodels, the kit, the catalog — and where the two
meet, both say the same.

## The words

| word | what it is |
| --- | --- |
| **Quill code** | `quill.py` (or a `quill/` package), named by `[quill] code`: Python functions the manifest names. |
| **SDK** | `cloudmorrow.quill`, in the `cloudmorrow` package: the decorators, `ui`, the effects, and the test harness. Quill code imports nothing else of Cloudmorrow's. |
| **Handler** | A function the core calls: a view, an action, a hook, a job, a webhook, an API, a machine handler. |
| **View** | A handler that returns a screen, as a tree of primitives. |
| **Primitive** | One of the fixed building blocks a view is made of — `stack`, `table`, `button` — drawn by every surface. |
| **Action** | Something a person can do, with a form, that runs a handler: a button everywhere, a `cm` command, an assistant's tool. |
| **Effect** | What a handler asks the surface to do after it ran: a toast, open a record, go to a screen, confirm, show an error. |
| **Sandbox** | CPython compiled to WebAssembly, run by wasmtime, that Quill code runs in. Nobody writing a Quill sees it. |

## The rules

Rules 1 and 4 of [QUILLS.md](QUILLS.md) read, with code:

1. **A Quill never ships per-surface UI.** Its screens are kit elements, or
   views that return primitives, which every surface draws its own way.
   There is no HTML, CSS, JavaScript or Textual in a Quill. When the
   primitives cannot say something, the primitives grow, for every surface.
4. **Declarative first, then Python.** A Quill with no code is still the
   normal case. Code is for what cannot be declared, and runs in the
   sandbox, inside the gate. A `[[services]]` program, outside the sandbox,
   is the last resort.

And one more:

7. **The manifest says everything the code may do.** Every action, view,
   hook, job, webhook, API and machine handler is declared in `quill.toml`
   with the handler that implements it, and so is every host it may fetch
   from and every secret it may read. Every button in a view runs a declared
   action or goes to a declared screen. The install sheet, `cm quill check`
   and the catalog read the manifest, and the handlers' names from the
   source, and never run the code to find out what a Quill is.

## A Quill with code

```
quill-fleet/
  quill.toml          what it is, what it uses, what it shows and does
  quill.py            the handlers; a quill/ package when it grows
  datamodels/         datamodels it introduces
  datasets/           records it comes with
  tests/              pytest, against the harness
  pyproject.toml      for development only: `uv sync` gets Cloudmorrow and pytest
  README.md           the catalog page
  CLAUDE.md           how an assistant works on it
  .claude/skills/     skills for the assistant: screens, actions, data, automation, machine, testing, publishing
  .github/workflows/  check and test on every push; a release on a tag
```

The manifest (the fixture `tests/fixtures/quill-fleet` has one of each):

```toml
[quill]
id = "fleet"
name = "Fleet"
version = "0.3.0"
code = "quill.py"                     # the module, or package, the handlers are in
sdk = "1"                             # the SDK's major version; "1" when left out

[uses]
datamodels = ["vehicle"]

[[extends]]
model = "vehicle"
[extends.fields]
odometer = { kind = "int", indexed = true }

[[screens]]
id = "garage"
label = "Garage"
view = "garage"                       # a view in quill.py, instead of kit = …
model = "vehicle"                     # what it is about: circles fit it by this

[[actions]]
id = "log-service"
label = "Log a service"
on = "vehicle"                        # done to one vehicle, wherever one is drawn
# only = { kind = "van" }             # and only on the vehicles that fit: each key a field of
                                      # it, each value a pattern or a list of them (`*` anything,
                                      # `?` one letter, case not minding); a record that does
                                      # not fit has no button, and the server refuses the press
handler = "log_service"               # the id with _ for -, when left out
confirm = "Log it?"                   # optional: asked first
tone = "primary"                      # neutral, primary, danger
assistant = true                      # false: not an assistant's tool
# timeout = "2m"                      # how long it has, up to 5m, for one that waits on something
                                      # outside — an answer from a model; left out, fifteen seconds
# busy = "Importing calendar"         # said on its button, beside a spinner, while it runs: for one
                                      # that takes a while; left out, the button spins and keeps its words
# admin = true                        # an administrator's alone, like a screen marked admin: pressed
                                      # from the Quill's settings on its sheet under Administration,
                                      # on no bar or palette, and refused to anybody else
# settings = true                     # a person's own setting: pressed from the screen marked
                                      # settings, behind the gear (a toggle, a form), and on no
                                      # bar or palette; on no record
# bar = false                         # not a chip on the bar under the title: a screen's own
                                      # box or button runs it (a conversation's first question)
[actions.fields]
date = { kind = "date", required = true }
km   = { kind = "int", required = true }
# A string field may say `suggest = "people"`: the form offers the server's
# people as it is typed, names with commas between; `outside = "…"` is the
# warning shown while a name that is nobody here — an address — is in it.
# The person's contacts with an address (the foundational `contact`, when
# the server keeps it: their own and the books they share) are offered
# after the people; one chosen goes in as its address, its name on the chip.
# A field with `extra = true` waits behind one link naming the extra fields
# (Cc, Bcc) until it is pressed. A string field may say `pick = "folder"`:
# on the web it is picked from a sheet of the drive's folders — any share,
# any folder in it — rather than typed, and holds the path within the
# share; `share = "share"` names the field of the same form the share goes
# to, which the form fills rather than asks for. An action whose form is
# that folder and nothing else opens the picker itself, the action's name
# on its button. In the terminal and on the command line both are typed.
# All of these are how a form is drawn; the handler gets strings as ever.

[[hooks]]
on = "fleet.visit"
when = "created"                      # created, changed, deleted, or a list of them
fields = ["km"]                       # optional: for changed, only when one of these did
handler = "visit_logged"

[[jobs]]
id = "reminders"
action = "call"                       # call a handler, every `every`
handler = "remind"
every = "1d"
# as = "everybody"                    # once as each person, over their own records; left out, as the installer

[[webhooks]]
id = "tracker"
handler = "tracker_ping"              # or model + map, or forward to a service

[[apis]]
id = "summary"
handler = "summary"                   # or service = …

[[fetch]]
host = "api.example-tracker.com"      # or *.example.com; the only hosts its code reaches
why = "to read each van's odometer from the tracker"
# host = "*"                          # any host on the internet, for addresses people give it — never a private one

[[secrets]]
key = "TRACKER_KEY"                   # a secret its code may read from the person's vault
why = "to sign in to the tracker"

# [[delivers]]                        # a datamodel it uses (not its own) that its jobs and
# model = "message"                   # webhooks bring records into, each as from its sender
# why = "to bring what is said in Slack into the channels linked to it"   # outside (by=)

# [assistant]                         # its code is given an assistant's tools, as the person:
# tools = true                        # the record tools over every datamodel their circles give
# why = "to answer questions over your own data"   # them, every Quill's actions they may press, and
                                      # the Quill-building tools (ctx.assistant, below)

[[machine]]
id = "import-exports"
why = "to read the tracker's CSV exports into your vans"
every = "15m"
[machine.needs]
folders = [{ name = "exports", access = "read" }]
run = []                              # programs already on the machine it may start, if the machine allows
runtimes = []                         # programs the agent fetches for it there, e.g. ["ffmpeg"] (QUILLS.md, Runtimes)
```

And `quill.py`:

```python
from cloudmorrow.quill import action, hook, job, machine, ui, view, toast


@view("garage")
def garage(ctx):
    vans = ctx.records.list("vehicle")
    return ui.stack(
        ui.row(ui.stat("Vans", len(vans))),
        ui.table(vans, columns=["name", ("Odometer", "fleet.odometer")], actions=["log-service"]),
        ui.button("Add a van", action="add-van", tone="primary"),
    )


@action("log_service")
def log_service(ctx, vehicle, date, km):
    ctx.records.create("fleet.visit", vehicle=vehicle.id, date=date, km=km)
    return toast(f"Logged {vehicle['name']} at {km} km")


@hook
def visit_logged(ctx, change):
    van = ctx.records.get("vehicle", change.record["vehicle"])
    ctx.records.patch("vehicle", van.id, {"fleet.odometer": change.record["km"]})
```

A decorator registers a function under a name — its own, or the one it is
given — and returns it unchanged. What the handler *is* is in the manifest.
`cm quill check` reads the decorators from the source, without running it,
and fails a manifest that names a handler the code does not have.

### Who it acts as, and what it gets

| handler | called with | acts as | returns |
| --- | --- | --- | --- |
| view | `ctx` (`ctx.params`, `.record` when opened on one) | the person looking | a tree of primitives |
| action | `ctx`, the record (for `on`), the form's fields as keywords | the person pressing | effects |
| hook | `ctx`, `change` (`.action`, `.record`, `.before`, `.changed`) | whoever made the change | nothing |
| job (`call`) | `ctx` | the administrator who installed it; a personal Quill's owner | nothing |
| webhook | `ctx`, `request` (`.json()`, `.text`, `.headers`, `.query`) | the administrator who installed it; a personal Quill's owner | `respond(...)`, a dict (JSON), or nothing (204) |
| API | `ctx`, `request` (… and `.user`, who asked) | the administrator who installed it; a personal Quill's owner | the same |
| machine | `ctx` | the machine's owner, on their machine | anything JSON |

Every principal is `Principal("quill", <them>, quill=<id>, models=<declared>)`:
the gate refuses a datamodel the Quill did not declare, and the person's
circles narrow what is left. A child pressing a button in a family Quill
can do no more with it than by hand. When an assistant is the one pressing
(an action as an MCP tool), the code is an assistant's too: the datamodels
no assistant may reach are out of its reach, and it is given no secret. A
hook started by an assistant's change is the same.

`ctx`:

| | what |
| --- | --- |
| `ctx.user` | who it runs for: `.username`, `.name`, `.admin`, `.circles`, `.roles` |
| `ctx.quill`, `ctx.where` | this Quill's id; `"server"` or `"machine"` |
| `ctx.cloud` | what the cloud is called, the name on the rail — for an address, `sam@Bramcloud`; `""` on a machine |
| `ctx.params` | a view's parameters, by name and as attributes; `.record` when opened on one |
| `ctx.records` | `list(model, q=, last=, **where)`, `get`, `create(model, fields=None, scope=, members=, announce=, owner=, by=, **values)`, `patch(model, id, fields, rev=)`, `move(model, id, fields, index=)`, `delete`, `seen(model, id)` — the record API, through the gate. A space is made with its `scope` and, shared, its `members`; `seen` is the person having looked in one. A space's record says `.members`, `.unread` and `.last`. `owner=` delivers (below) |
| `ctx.people(role=, circle=)` | who holds a role, as usernames ([FLOWS.md](FLOWS.md)); with no role, everybody on the server but the person it runs for |
| `ctx.approvals.ask(record, role=, question=)` | a yes or no asked of whoever holds the role; the answer comes back as a hook on `approval` |
| `ctx.fetch(url, method=, headers=, json=, body=, stream=)` | https to a host in `[[fetch]]`, and there only after a redirect too; a `Response` (`.status`, `.ok`, `.json()`, `.text`), or with `stream = True` a `Stream`: the status and headers at once and the body as it comes — `.chunks()`, `.lines()`, `.events()` (a server-sent stream's `{event, data}`), closed by a `with` block. A Quill that lists `host = "*"` reaches any host out on the internet, and none that resolves to this machine, a private network or the tailnet |
| `ctx.secret(key)` | a key in `[[secrets]]`, from the person's own vault |
| `ctx.assistant.tools()`, `ctx.assistant.call(name, arguments)` | with `[assistant] tools = true`: what an assistant of the person's has, run as them. `tools()` is every tool as a model wants one (`name`, `description`, `input_schema`): the record tools over every datamodel their circles give them (never `secret`), every Quill's actions they may press, and the Quill-building tools, `quill_check` and `quill_dev_install` with `mine = true` making one of their own even for an administrator; `call` runs one and answers `{ok, text, data}`. The Quill declares no datamodel for it: the install sheet says *has an assistant's tools, as you*, and that is what is said yes to. Refused to code an assistant started |

| `ctx.now()`, `ctx.log(...)` | the time; a line in the Quill's log |
| `ctx.progress(text)` | what a long action has so far — an answer as it is said — drawn where it was pressed while it runs: a conversation's other side, its line growing; each call replaces the last, and the action's effects follow |
| `ctx.folder(name)`, `ctx.run([...])` | on a machine: a folder the person picked; a program the manifest lists and the machine allows |

**Delivery.** A job or a webhook runs as the administrator who installed
the Quill, and sees their records alone — so mail that arrived for Sam
could not reach Sam's inbox. `ctx.records.create(..., owner="sam")` is
how it does: the record is made as Sam's, exactly as if Sam had written
it — Sam's circles, what a link may reach from where Sam stands, whose
change it is — and the installer never sees it. It is news to Sam: a
delivery into a space tells everybody in it, Sam included, and marks
nothing as looked at. A record delivered into one of Sam's spaces may say
who it is `by=` — an outside address — and is then that sender's rather
than Sam's: unread to Sam until they look, theirs to read and never to
change. With `by=` it is a delivery even to the installer themself — their
own mail comes in unread, from its sender, like anybody's. Only a job or a webhook may deliver, only a server Quill (never
somebody's own), and only a datamodel the Quill itself introduced —
or one it uses and names in `[[delivers]]`, with why, which the install
sheet shows under *Brings in from outside*. That is a bridge to another
service: messages from Slack into a channel Channels draws. Into a
datamodel it only uses, a delivery is always from outside — `by=` is
required — so a bridge never puts words in the mouth of anybody here.
For every delivery, `by=` may not be a person on this server: a sender
from outside is never mistaken for one. Anything else is refused. A view or an action, pressed by a person, writes
as that person and nobody else.

A refusal arrives as an exception: `Refused`, `NotFound`, `Invalid`,
`Conflict`. A record is a `Record`: its fields by name (`van["name"]`,
`van.get("fleet.odometer")`) and its envelope as attributes (`van.id`,
`van.rev`). `print` goes to the Quill's log.

### Actions, on every surface

One declaration, drawn everywhere by the core:

| surface | an action is |
| --- | --- |
| phone and web app | a button on the record's sheet (for `on`) or on the Quill's screens; its form as a sheet |
| terminal | the same, in the record modal and the Quill's pane |
| command line | `cm fleet log-service <vehicle> date=2026-09-28 km=1200`; `cm fleet actions` lists them |
| assistant | an MCP tool, `fleet_log_service`, with the form as its schema and the record's id |
| a view | `ui.button(…, action="log-service")`, `ui.form("log-service")`, `ui.table(…, actions=[…])` |
| a record's menu | a right-click, a long press or the menu key on any row, card or tile the record is: Open, then its actions (below) |

On the phone and in the web app every record a screen draws — a row of a
list, a card on a board, a row, card or tile in a view — also has a menu:
a right-click on a computer, a finger held on it on a phone, the menu
key. In it is **Open**, then the actions the view declares on the row
(`table(…, actions=[…])`, `gallery(…, actions=[…])`), then every action
`on` the record's datamodel from whichever Quill declares it — the same
ones its sheet has — none twice. Nothing is declared for the menu itself:
a record's actions are its menu, and the core draws it (`actions.js`:
`recordChoices`, `contextMenus`), so every Quill's is the same one. On a
computer it is a small menu at the pointer, with the arrows, Enter and
Escape working; on a phone it is the sheet from the bottom. A kit with
things of its own, as the grid has files, puts its own choices in the same
menu.

The form is checked before the code runs — required fields, kinds, enum
values, links to records the person can see — and an action `on` a
datamodel is only ever given a record the person can see. `on` may name
another Quill's datamodel the Quill uses or was granted: that is how one
Quill adds a button to another's records. `only` narrows it to the records
that fit — *Edit this photo* on `file` with `only = { name = ["*.jpg",
"*.png"] }` is on the photos and on nothing else — and the server refuses the
press on any other.

`POST /api/quills/<quill>/actions/<action>` with `{record, fields}` answers
`{effects: [...]}`; a refusal is 400 (invalid), 403 (refused) or 404, with
`{kind, message}`.

### Views and primitives

`GET /api/quills/<quill>/views/<screen>?record=…&<params>` answers `{tree}`.
The primitives are `cloudmorrow.quill.ui`, and every surface draws every
one; [KIT.md](KIT.md) shows what the ones that draw records look like:

| primitive | what it is |
| --- | --- |
| `stack`, `row`, `columns`, `tabs` | layout; columns stack on a phone, rows wrap |
| `split(side, main, show=, back=, fold=)` | a list beside what is chosen in it: `side` narrow on the left, `main` wide on the right, on a computer; a phone draws only the one `show` names (`"side"` until something is chosen, then `"main"`); `back`, with main shown, is the parameters of this screen that go back to the list, drawn as the screen's back button; `fold = True` gives the side a computer's button that folds it away to a strip and brings it back, as a document's list folds, the choice kept per screen |
| `text(style=)`, `markdown`, `image`, `badge`, `stat`, `empty`, `divider` | content |
| `field(record, name, edit=)` | one field of a record, with its kind's widget; editable saves as it changes |
| `form(action, values=, record=)` | an action's form, drawn in place |
| `toggle(label, action=, on=, field=, hint=)` | a setting as a switch: flipping it runs `action` at once with `field` set to the new state (and `args`), no form; a settings screen is toggles and forms, never a row of buttons with one lit |
| `rows(records, title=, subtitle=, badge=, go=, param=, current=, search=, group=, close=)` | records as the app's own list rows, a title and a line under it each, the open one lit: the list beside what is open in it, as a `cards` would be, drawn as a list screen draws its rows; `search` is a search field over them with those words in it, narrowing them to the titles and subtitles holding what is typed; `group` names a datetime field and the rows, given newest first, fall under the headings a document list has — Today, Yesterday, Last 7 Days, Last 30 Days, each month of this year, each earlier year; `close` names an action on the rows' records, and each row ends in a little X that runs it on that record, its `confirm` asked first |
| `conversation(records, body=, mine=, ask=, record=, name=, at=, note=, failed=, empty=, placeholder=, hint=, backdrop=, close=)` | a chat: the lines in order, the person's own (`mine`, a bool) on the right in a bubble, the other side's (`name`) on the left as a page; newest at the bottom, scrolled to, and the box to write in on the floor when `ask` names the action that takes the words (its first text field; on `record`), enter sends, and what was sent is shown with the other side thinking until the view is drawn again; `empty` is said in the middle while there is nothing; `backdrop = "mascot"` puts the hedgehog faintly behind the lines; `close` names the action an X in the top right corner runs on `record` (deleting the conversation) — give it a `confirm`, and that is asked first |
| `button(label, action= \| open= \| go=, current=)`, `menu` | run an action, open a record, go to a screen; `current` marks the one of a row that is where you are |
| `table(records, columns=, actions=, go=, param=)`, `cards(records, title=, …, go=, param=, current=)` | records, a row or a card each; opening one shows its sheet — or, with `go`, a screen of the Quill's own, with the record's id as `param`; `current` is the id of the card that is open, lit as such |
| `gallery(records, title=, subtitle=, badge=, stars=, rate=, actions=, put=)` | records as a wall of tiles, each its own picture at its own shape (a file's thumbnail; a video's is a frame of it), packed as a pinboard is, with five stars; pressing a star runs `rate` with `stars=`; pressing a picture opens the viewer — the photo, or the video playing, across the screen, the next and the one before an arrow away, a button for the whole screen, Details to the sheet; `put = {"image": ("my-files", "Photos"), "video": ("my-files", "Videos")}` says where a photo or a video dropped on the wall, pasted into it or chosen with its Add button goes, by kind, the folder made when it is not there |
| `lanes(records, field=, title=)` | records in columns by an enum; dragging moves the record, as a board does |
| `month(records, date=, title=)` | records on a month |

There is no event handler of a view's own: everything that can be pressed
runs a declared action, opens a record, or goes to a declared screen, and
the core checks every tree against the manifest before a surface sees it
(`ui.check`). A view is drawn again after every action pressed on it.

The kit's screens (`kit = "board"` and the rest) stay as they are. Once
the primitives can draw one as well as the kit does, it may become a view
written with them, and move out of the core into the Quill that uses it.

### Effects

| effect | does |
| --- | --- |
| `toast("…")` | a line that goes away |
| `open(record)` | the record's sheet |
| `go(screen, **params)` | another screen of this Quill |
| `confirm("…", then=action, **fields)` | ask first, then run another action with those fields |
| `error("…")` | the form stays open with the message |
| `result(**values)` | what the action found out, for a flow that pressed it ([FLOWS.md](FLOWS.md)); a screen ignores it |
| nothing, `redraw()` | the screen is drawn again |

## The sandbox

A Quill's code runs in CPython's own WASI build (3.14, pinned by hash in
`cloudmorrow/sandbox.py`) under [wasmtime](https://wasmtime.dev), a wheel
from PyPI that runs on a Raspberry Pi. The runtime is about 14 MB, fetched
once and checked against its hash; the compiled module is kept beside it,
so a sandbox starts in a tenth of a second.

Each Quill gets one interpreter, in a process of its own (`python -m
cloudmorrow.sandbox`), started on its first call and kept warm; it is
stopped when the Quill is reinstalled, switched off or removed, and after
ten idle minutes. A Quill of somebody's own ([SHARING.md](SHARING.md)) gets
one per person using it, so code one person wrote shares no interpreter
with the people it was shared with. It sees the standard library at `/lib`, the SDK at `/sdk`
and the Quill at `/quill`, all read-only — and on a machine, the folders the
person picked at `/folders/<name>`. It has no sockets, no processes and
none of the host's environment, and at most 256 MB. A call has fifteen
seconds (a job two minutes, a machine handler five, an action as long as its
`timeout` says, up to five minutes, and its `ctx.fetch` may wait as long);
one that runs past its time is stopped with its process, and the next call
starts a fresh one.

The host and the interpreter speak JSON lines over its standard input and
output (`cloudmorrow.quill.guest`): the core sends a call, and every
`ctx.records`, `ctx.fetch` and `ctx.secret` is a request back, which the
core answers through the gate (`server/quills/code.py`, `HostCalls`).
What the handler prints is caught and logged.

Hooks are queued as records change and run one at a time on a thread of
their own, so a write never waits for somebody's code. A Quill's hooks are
not told what its own hooks wrote, and a chain of hooks across Quills stops
three deep.

What the sandbox cannot do that a service can: hold a connection open, run
all the time, use a package with C in it. `[[services]]` stays for those, as
it is, outside the sandbox and trusted like it is now. On a server whose
config says `quill_code = "trusted"` the code runs in the server's own
interpreter instead; that is for tests and nothing else.

## Code on a person's own machine

A `[[machine]]` handler runs in the Cloudmorrow agent on somebody's own
computer, in the same sandbox. Nothing runs there because a server says so:

1. The person switches it on, on that machine, and picks the folders it may
   see: `cm quill machine enable fleet import-exports --folder exports=~/Tracker`.
   They are shown what it wants (its `why`, its folders, the programs it
   would start) and asked. It is written into that machine's `agent.toml`;
   `allow_quill_code = false` there says no to all of it.
2. The agent fetches the installed copy of the Quill from the server
   (`GET /api/agent/quills/<id>/code`), runs the handler on its `every`, or
   when asked (an agent job of type `quill`, or `cm quill machine run`).
3. What the code asks for besides its folders goes to the server with the
   agent's token (`POST /api/agent/quills/<id>/host`), and is answered as the
   machine's owner, through the gate, bound by the manifest.
4. `ctx.run` starts a program only when it is in the handler's `needs.run`
   and in the machine's own `quill_programs` — or when it is a program of a
   runtime the handler names in `needs.runtimes`: the agent fetched that
   from the catalog when the handler was switched on (the switching-on says
   *adds ffmpeg 7.1.5 to this machine (119 MB)* first), checked it, and
   keeps it under its own data folder, so nothing is installed on the
   machine itself and nobody runs a package manager. Switching the last
   handler that needs it off asks whether it goes too. It is the one thing
   outside the sandbox, and the switching-on says so.

## Testing a Quill locally

Three steps, from fastest to most real. None needs an account anywhere.

**1. Tests, with the harness.** `cloudmorrow.quill.testing.Harness` is a
server with nobody else on it, in a temporary folder: the Quill installed
the way a server installs it, the foundational datamodels it uses (fetched
once and cached, or `CLOUDMORROW_DATAMODELS`), the real record store, gate
and circles, and its code, in this interpreter — a Python traceback, and a
debugger that stops in it.

```python
from cloudmorrow.quill.testing import Harness


def test_logging_a_service_moves_the_odometer():
    q = Harness(".", circles={"Kids": {"vehicle": "read"}})
    van = q.seed("vehicle", name="Van", **{"fleet.odometer": 1000})
    done = q.act("log-service", van, date="2026-09-28", km=1200)
    assert done.toast == "Logged Van at 1200 km"
    assert q.get("vehicle", van.id)["fleet.odometer"] == 1200
    assert q.as_user("sam", circles=["Kids"]).act("log-service", van, date="2026-09-28", km=1).refused
    assert "Van" in q.view("garage").text()
```

`q.seed`, `get`, `list`, `change`, `delete` (as the person; hooks run),
`q.act` (→ `.ok`, `.toast`, `.error`, `.refused`, `.opened`, `.effects`),
`q.view` (→ `.text()`, `.find(kind)`, `.buttons`, `.tree`), `q.as_user`,
`q.secret`, `q.fetch.add(url, json=)` (nothing else reaches the network),
`q.run_job`, `q.webhook`, `q.api`, `q.machine(id, folders=)`, `q.log`. Code
that raises fails the test with `HandlerFailed` and the Quill's own traceback.

**2. `cm quill test`.** `check`, then pytest in the Quill's `.venv` (`uv
sync` makes it). `cm quill test --sandbox` runs the same tests with every
handler inside the sandbox, the way the server will — the step that catches
an import the sandbox does not have.

**3. `cm quill dev --local`.** A throwaway server on this machine: a
temporary folder, the Quill installed from the folder and reinstalled when
a file changes, and two people to sign in as — you, an administrator, and
sam, in a circle that may read everything and change nothing. It prints the
address for the browser (and the phone on the same Wi-Fi) and the
`CLOUDMORROW_CONFIG_DIR` for a `cm` signed in to it. Without `--local`, `cm
quill dev` installs on your own server as it does now.

And between them, `cm quill preview garage [--as sam]`: a view drawn as
text, from a server with nothing on it but the Quill and its datasets.

## Publishing

1. **Start** from `Cloudmorrow/quill-template` with GitHub's *Use this
   template* (not a fork: a fork stays tied to the template, cannot be
   private, and sends pull requests to us), or `cm quill new fleet`.
2. **Build** it, with `cm quill test` and `cm quill test --sandbox` passing.
3. **Release** it: push a tag (`v1.2.0`, the same as `version`), publish a
   release on github.com, or run the template's **release** workflow from
   the Actions tab, which tags `main` with the manifest's version. The
   workflow checks, tests in the sandbox, and publishes the release.
4. **Submit** it, once: a pull request on `Cloudmorrow/quill-catalog` adding
   one `[[quills]]` block (`id`, `name`, `summary`, `repo`, `ref`,
   `category`, `publisher`). Every release after that, the catalog's
   **releases** workflow opens the pull request itself within fifteen
   minutes, with the check result and the install sheet in its body, and we
   merge it or say why not. cloudmorrow.com shows what the catalog pins.

Ours are `quill-*` repositories in the Cloudmorrow organisation, in the same
shape as the template and released the same way; the same workflow commits
their releases to the catalog with no review. The only thing ours have that
nobody else's do is `foundation = true` in the catalog, set by hand.

A repository made from a template does not get the template's later
changes, so the template holds as little as it can: the SDK is a dependency
(`cloudmorrow` in `pyproject.toml`, `sdk = "1"` in the manifest), and an
update to a Quill is a version bump, not a merge.

## Building one with an assistant

`CLAUDE.md` says: declare first, then Python, a test for it, and `cm quill
check`, `test`, `test --sandbox` until they pass. The skills in
`.claude/skills/` go deeper, one each: **quill-screens** (kit screen or view,
and the primitives), **quill-actions** (forms and effects), **quill-data**
(use, extend, introduce), **quill-automation** (hooks, jobs, webhooks, APIs,
fetch, secrets), **quill-machine**, **quill-testing** and **quill-publish**.
An assistant writes the TOML, the Python and the tests; nothing it touches is
WebAssembly.

## What it costs, honestly

- **A round trip per click.** On loopback and a home network that is
  nothing; over a slow link it is noticeable. Nothing a view draws works
  offline.
- **An interpreter per busy Quill.** CPython in WebAssembly takes tens of
  megabytes; on a Pi with many Quills, idle ones are stopped and started
  again, which costs a moment on the first click.
- **The standard library only,** and pure Python: see *Open*.
- **The primitives are a ceiling,** as the kit was, and each new one is
  drawn on every surface. It is the same pressure, one level lower.
- **One sandbox, one call at a time, per Quill.** Enough for a household;
  a pool per Quill when it is not.

## Open

- **Packages.** Pure-Python dependencies from PyPI, listed in the manifest
  and vendored into the release by the template's workflow, so the server
  never runs pip. (Programs — ffmpeg and the like — are *runtimes* already:
  `[requires] runtimes`, fetched by the server from the catalog's builds;
  [QUILLS.md](QUILLS.md), *Runtimes*.)
- **Per-person code.** A server Quill's job, webhook or API runs as the
  installer; a job per person is the same *next* as services. (A Quill of
  somebody's own runs them as its owner: [SHARING.md](SHARING.md).)
- **Services in the sandbox.** A handler that is allowed to loop, with
  `ctx.fetch` as its only way out, would take most services inside the gate.
- **A server asking a machine.** A server handler queueing a machine
  handler (`ctx.machines.run`) — today that is an agent job of type `quill`,
  queued by a person.
- **Other languages.** A JavaScript template, on QuickJS, behind the same
  JSON lines. Only after Python is right.

## Where the code is

| part | where |
| --- | --- |
| the SDK: decorators, `ctx`, effects, primitives, dispatch, the sandbox's side | `quill/__init__.py`, `registry.py`, `context.py`, `effects.py`, `ui.py`, `dispatch.py`, `guest.py` |
| a view as text | `quill/text.py` |
| the harness, and what `preview` and `dev --local` run | `quill/testing.py`, `quill/devtools.py` |
| the sandbox: the runtime, a warm interpreter per Quill, the process | `sandbox.py` |
| the manifest's code half, and finding handlers in the source | `server/quills/codespec.py` |
| running handlers: principals, `HostCalls`, hooks, `call` jobs, webhooks, APIs | `server/quills/code.py` |
| the routes: views and actions; webhooks and APIs answered by code | `server/routes/quills.py`, `server/routes/quillcode.py` |
| a machine's side of it, on the server and in the agent | `server/routes/agentquills.py`, `agent/quills.py`, `cm quill machine` in `cli/quill.py` |
| actions as MCP tools | `server/mcptools.py` (`action_tools`) |
| actions and views on the command line | `cli/quillrun/` (`dispatch`; `_press`, `_view` in `actions.py`) |
| views and actions in the web app | `server/web/kit_view.js` + `kit_view.css` (the primitives), `actions.js` + `actions.css` (forms, effects, the sheet's actions, the action bar), `kit.js` |
| views and actions in the terminal | `tui/panes/kit_view.py`, `tui/widgets/view_nodes.py` + `tui/kit_view.tcss` (the primitives), `tui/quill_actions.py` (forms, effects, the ctrl+e palette), `tui/screens/record_sheet.py` |
| the template, and its skills | `quill_template/`, `quill_template/claude/skills/` |
