/* Projects in the web app: a project's tasks and its secrets on its sheet,
   and .env files in and out of a list of secrets.

   A `list` screen that binds `vault` is projects (docs/QUILLS.md): each
   record has secrets of its own. Its record sheet gets them as a table, the
   names down and the environments across — development, production, test,
   and any other it has — with a cell to tap for each value, a sheet that
   adds a name to several environments at once, .env files in and out, and
   the commands that do the same in a terminal, to copy. Above it are the
   project's tasks, when the Quill has a board of things that link to projects. Where the
   secrets are kept is the bound field, which nobody is asked about: it is
   written once, from the project's name, and stays when the name changes.

   A `list` of the foundational `secret` datamodel gets Import .env and
   Export .env for the place on screen.

   Which file is which environment is the rule the command line follows
   (cloudmorrow/checkout.py): `.env` is `development` for a project (`local`
   in a plain list of secrets), `.env.<name>` is `<name>`, and an example or
   a template is not one. A value is not sent until it is asked for: the
   table is dots until Show, or until the cell is opened. */

import { api, apiRaw, esc, toast } from "./core.js";
import { ask, askText, openSheet } from "./dialog.js";
import { fieldOf, mayWrite, sheetHash, titleOf } from "./kit.js";

const EXAMPLES = new Set(["example", "examples", "sample", "template", "dist", "defaults", "schema"]);
const NAME = /^[a-z0-9][a-z0-9._-]{0,31}$/;
const KEY = /^[A-Za-z_][A-Za-z0-9_]*$/;
/** The environments every project is offered, and what its bare `.env` is. */
export const ENVIRONMENTS = ["development", "production", "test"];
const PLAIN = "development";
// What a bare `.env` was called before it was `development`.
const WAS_PLAIN = "local";

/** Which environment a file of this name is, or null. A browser saves
    `.env` as `env`, so a name without its dot is the same file. */
export function environmentOf(name, plain = PLAIN) {
  if (name === "env" || name.startsWith("env.")) name = "." + name;
  if (name === ".env") return plain;
  if (!name.startsWith(".env.")) return null;
  const rest = name.slice(5).toLowerCase();
  if (!rest || rest.split(".").some((part) => EXAMPLES.has(part)) || !NAME.test(rest)) return null;
  return rest;
}

/** The file an environment is saved as: `.env` for the plain one, else `.env.<it>`. */
export const fileFor = (environment, plain = PLAIN) => (environment === plain ? ".env" : `.env.${environment}`);

const vaultQuery = (vault, rest = "") => `?vault=${encodeURIComponent(vault)}${rest}`;
const itemUrl = (vault, key, environment = "") => `/api/secrets/item/${encodeURIComponent(key)}` +
  vaultQuery(vault, environment ? `&env=${encodeURIComponent(environment)}` : "");

/** Pick a .env file and read it into an environment: the one given, or the one its name says. */
export function importEnv(vault, environment = "", plain = PLAIN) {
  return new Promise((resolve) => {
    const input = document.createElement("input");
    input.type = "file";
    input.addEventListener("change", async () => {
      const file = input.files && input.files[0];
      if (!file) { resolve(null); return; }
      let into = environment || environmentOf(file.name, plain);
      if (!into) into = ((await askText(`Which environment is ${file.name}?`, PLAIN)) || "").trim().toLowerCase();
      if (!into) { resolve(null); return; }
      try {
        const result = await api("POST", "/api/secrets/import" + vaultQuery(vault),
          { text: await file.text(), environment: into });
        const changed = result.added.length + result.updated.length;
        toast(changed ? `${changed} ${changed === 1 ? "secret" : "secrets"} into ${into}` : `${into} had all of it already`);
        resolve({ environment: into, file: file.name, result });
      } catch (err) { toast(err.message); resolve(null); }
    });
    input.click();
  });
}

/** Save an environment as a .env file. */
export async function exportEnv(vault, environment, filename) {
  try {
    const res = await apiRaw("GET", "/api/secrets/export" + vaultQuery(vault, `&env=${encodeURIComponent(environment)}`));
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (err) { toast(err.message); }
}

/** A name made a place for secrets, as checkout.py's vault_name does. */
const slug = (text) => String(text || "").toLowerCase().replace(/[^a-z0-9._-]+/g, "-")
  .replace(/^[-._]+|[-._]+$/g, "").slice(0, 32).replace(/[-._]+$/, "") || "project";

/** Where a project's secrets are kept: the field, else its name made one. */
export function vaultOf(screen, model, record) {
  return String(record.fields[screen.vault] || "") || slug(record.fields[screen.title || model.title]);
}

/** Write where a project's secrets are kept on the project, once: its name
    made one, or — when another project is there already — with a piece of
    its id on the end. After this a new name for the project moves nothing. */
async function keep(at, model, record, took) {
  const { screen } = at;
  if (record.fields[screen.vault] || !mayWrite(model)) return vaultOf(screen, model, record);
  let place = vaultOf(screen, model, record);
  try {
    const others = (await api("GET", `/api/records/${encodeURIComponent(model.id)}`)).filter((r) => r.id !== record.id);
    if (others.some((r) => vaultOf(screen, model, r) === place)) {
      place = `${place.slice(0, 25).replace(/[-._]+$/, "")}-${String(record.id).toLowerCase().replace(/[^a-z0-9]/g, "").slice(0, 6)}`;
    }
    const changed = await api("PATCH", `/api/records/${encodeURIComponent(model.id)}/${encodeURIComponent(record.id)}`,
      { fields: { [screen.vault]: place }, rev: record.rev });
    Object.assign(record, changed);
    took(changed);
  } catch { /* read as its name says, then; the next look tries again */ }
  return vaultOf(screen, model, record);
}

const copyIcon = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="11" height="11" rx="1"/><path d="M5 15V5a1 1 0 0 1 1-1h10"/></svg>';

async function copy(text) {
  try { await navigator.clipboard.writeText(text); toast("Copied"); }
  catch { toast("Could not copy: select it instead"); }
}

// -- the project's sheet ---------------------------------------------------------------
/** What a list of projects adds to its record sheet (kit.js's SHEETS). */
export function projectsSheet(at, model) {
  const { screen } = at;
  if (!screen.vault || model.id !== screen.model) return null;
  return {
    // The fields are a few lines over what the project is made of: no page of room kept for them.
    snug: true,
    // The page is what a project is worked on with — its name, the fields the
    // screen names, its tasks and secrets; the rest is its settings (kit.js).
    settings: true,
    section: async (slot, record, took = () => {}) => {
      slot.innerHTML = `<div class="project-tasks"></div><div class="project-secrets"></div>`;
      fillTasks(at, model, record, slot.querySelector(".project-tasks")).catch(() => {});
      await fillSecrets(at, model, record, slot.querySelector(".project-secrets"), took);
    },
  };
}

// -- its tasks ---------------------------------------------------------------------------
/** The Quill's board of things on projects, when it has one: [screen, its
    model, the field that says which project, whether the board is one per project]. */
function boardOf(quill, model) {
  for (const screen of quill.screens || []) {
    const cards = screen.kit === "board" ? quill.models[screen.model] : null;
    if (!cards) continue;
    const here = (f) => f && f.kind === "link" && f.to === model.id;
    const group = screen.group ? fieldOf(cards, screen.group) : null;
    const by = here(group) ? group : cards.fields.find((f) => here(f) && f.required);
    if (by) return [screen, cards, by, by === group];
  }
  return null;
}

async function fillTasks(at, model, record, slot) {
  const { quill } = at;
  const found = boardOf(quill, model);
  if (!found) return;
  const [board, cards, by, perProject] = found;
  const lane = fieldOf(cards, board.lane);
  const lanes = lane && lane.kind === "enum" ? lane.values.map((v, i) => [v, (lane.labels && lane.labels[i]) || v]) : [];
  const done = typeof board.done === "string" ? board.done : lanes.length ? lanes[lanes.length - 1][0] : null;
  const title = board.title || cards.title;
  const noun = cards.label.toLowerCase();
  const url = `/api/records/${encodeURIComponent(cards.id)}`;
  const boardHash = `#/q/${encodeURIComponent(quill.id)}/${encodeURIComponent(board.id)}` +
    (perProject ? `/${encodeURIComponent(record.id)}` : "");
  const writes = mayWrite(cards);
  const draw = async () => {
    const all = await api("GET", `${url}?${encodeURIComponent(by.name)}=${encodeURIComponent(record.id)}`);
    const order = (r) => { const i = lanes.findIndex(([v]) => v === r.fields[lane.name]); return i < 0 ? 0 : i; };
    const open = all.filter((r) => !lane || r.fields[lane.name] !== done).sort((a, b) => order(b) - order(a));
    const finished = all.length - open.length;
    const said = (r) => (lanes.find(([v]) => v === r.fields[lane.name]) || lanes[0] || ["", ""])[1];
    slot.innerHTML = `<p class="group-label">${esc(cards.label)}s</p>` +
      (open.length ? `<div class="group kit-list">${open.map((r) =>
        `<a class="row project-task" href="${sheetHash({ quill, screen: board }, cards.id, r.id)}"><span class="main">` +
        `<span class="title">${esc(titleOf(cards, r, title))}</span></span>` +
        (lanes.length ? `<span class="lane-said">${esc(said(r))}</span>` : "") + `</a>`).join("")}</div>`
        : `<p class="data-note">${all.length ? `Nothing left to do.` : `No ${esc(noun)}s yet.`}</p>`) +
      `<div class="secrets-bar">` +
      (writes ? `<button type="button" class="chip task-add">+ Add ${esc(noun)}</button>` : "") +
      `<a class="chip" href="${boardHash}">Open the board${finished ? ` · ${finished} done` : ""}</a></div>`;
    const add = slot.querySelector(".task-add");
    if (add) add.addEventListener("click", async () => {
      const text = ((await askText(`New ${noun}`, "", { yes: "Add" })) || "").trim();
      if (!text) return;
      const fields = { [by.name]: record.id, [title]: text };
      if (lanes.length) fields[lane.name] = lanes[0][0];
      try { await api("POST", url, { fields }); } catch (err) { toast(err.message); return; }
      draw();
    });
  };
  await draw();
}

// -- its secrets -------------------------------------------------------------------------
async function fillSecrets(at, model, record, slot, took) {
  const { quill } = at;
  const writes = mayWrite(model);
  const vault = await keep(at, model, record, took);
  const command = `cm ${quill.id} secrets`;
  let shown = false;
  let rows = new Map();   // name → { environment → secret }
  let columns = ENVIRONMENTS;

  const load = async () => {
    const all = await api("GET", "/api/secrets" + vaultQuery(vault, shown ? "&reveal=true" : ""));
    rows = new Map();
    for (const secret of all) {
      if (!rows.has(secret.key)) rows.set(secret.key, {});
      rows.get(secret.key)[secret.environment] = secret;
    }
    rows = new Map([...rows].sort(([a], [b]) => a.localeCompare(b)));
    const found = new Set(all.map((secret) => secret.environment));
    columns = [...ENVIRONMENTS, ...[...found].filter((e) => !ENVIRONMENTS.includes(e)).sort()];
  };
  const holds = (environment) => [...rows.values()].some((cells) => cells[environment]);

  const cell = (key, environment) => {
    const secret = rows.get(key)[environment];
    const label = `${key} in ${environment}`;
    if (!secret) {
      return writes ? `<button type="button" class="secret-cell unset" data-key="${esc(key)}" data-env="${esc(environment)}" aria-label="Set ${esc(label)}">+</button>`
        : `<span class="secret-cell unset">–</span>`;
    }
    const said = shown ? (secret.value === "" ? "(empty)" : secret.value) : "•".repeat(Math.min(Math.max(secret.length, 3), 10));
    return `<button type="button" class="secret-cell${shown ? " shown" : ""}" data-key="${esc(key)}" data-env="${esc(environment)}" aria-label="${esc(label)}">${esc(said)}</button>`;
  };

  const draw = async () => {
    try { await load(); }
    catch (err) { slot.innerHTML = `<p class="group-label">Secrets</p><p class="data-note">${esc(err.message)}</p>`; return; }
    const table = rows.size ? `<div class="secrets-scroll"><table class="secrets-table">
        <thead><tr><th scope="col">Name</th>${columns.map((e) =>
          `<th scope="col">${esc(e)}<small>${esc(fileFor(e))}</small></th>`).join("")}${writes ? "<th></th>" : ""}</tr></thead>
        <tbody>${[...rows.keys()].map((key) => `<tr><th scope="row"><code>${esc(key)}</code></th>${
          columns.map((e) => `<td>${cell(key, e)}</td>`).join("")}${
          writes ? `<td><button type="button" class="secret-drop" data-key="${esc(key)}" aria-label="Delete ${esc(key)}">×</button></td>` : ""}</tr>`).join("")}</tbody>
      </table></div>`
      : `<p class="data-note">No secrets yet. Add one, or read a .env file in.</p>`;
    // From before `.env` was `development`: the way to say that is what `local` was.
    const old = writes && holds(WAS_PLAIN) && !holds(PLAIN)
      ? `<p class="data-note secrets-old"><b>${WAS_PLAIN}</b> is what .env used to be called.
          <button type="button" class="chip secrets-settle">Make it ${PLAIN}</button></p>` : "";
    const line = (text, what) => `<div class="row project-command"><span class="main"><code>${esc(text)}</code>` +
      `<span class="meta"><span class="preview">${esc(what)}</span></span></span>` +
      `<button type="button" class="copy-command" data-copy="${esc(text)}" aria-label="Copy the command">${copyIcon}</button></div>`;
    const files = (columns.some(holds) ? columns.filter(holds) : columns).map((e) => fileFor(e));
    const named = files.length > 1 ? `${files.slice(0, -1).join(", ")} and ${files[files.length - 1]}` : files[0];
    slot.innerHTML = `<p class="group-label">Secrets</p>
      <div class="secrets-bar">
        ${writes ? `<button type="button" class="chip secret-add">+ Add secret</button>
        <button type="button" class="chip env-import">Import .env</button>` : ""}
        ${rows.size ? `<button type="button" class="chip env-save">Export .env</button>
        <button type="button" class="chip secrets-show" aria-pressed="${shown}">${shown ? "Hide values" : "Show values"}</button>` : ""}
      </div>
      ${table}${old}
      <p class="group-label">In a terminal</p>
      <div class="group kit-list">
        ${line(`${command} export ${vault}`, `Writes ${named} into the project's folder`)}
        ${line(`${command} import ${vault}`, `Reads the .env files in the project's folder in`)}
      </div>
      <p class="data-note">Run them in the folder. <code>cm ${esc(quill.id)} init</code> makes a folder a project,
        <code>cm ${esc(quill.id)} clone ${esc(vault)}</code> puts it on another computer.</p>`;
    wire();
  };

  const wire = () => {
    const on = (selector, handler) => {
      for (const el of slot.querySelectorAll(selector)) el.addEventListener("click", () => handler(el));
    };
    on(".copy-command", (el) => copy(el.dataset.copy));
    on(".secrets-show", () => { shown = !shown; draw(); });
    on(".secret-add", async () => { if (await addSheet()) draw(); });
    on(".env-import", async () => { if (await importEnv(vault)) draw(); });
    on(".env-save", async () => {
      const full = columns.filter(holds);
      const environment = full.length === 1 ? full[0] : await chooseSheet("Export which environment?", full);
      if (environment) exportEnv(vault, environment, fileFor(environment));
    });
    on(".secret-cell[data-key]", async (el) => { if (await cellSheet(el.dataset.key, el.dataset.env)) draw(); });
    on(".secret-drop", async (el) => {
      const key = el.dataset.key;
      if (!(await ask(`Delete ${key}?\n\nIt is taken out of every environment of this project.`))) return;
      try {
        for (const environment of Object.keys(rows.get(key))) await api("DELETE", itemUrl(vault, key, environment));
      } catch (err) { toast(err.message); }
      draw();
    });
    on(".secrets-settle", async () => {
      try {
        await api("POST", `/api/secrets/environment/${WAS_PLAIN}/rename` + vaultQuery(vault), { to: PLAIN });
      } catch (err) { toast(err.message); }
      draw();
    });
  };

  /** One of a few names, as buttons: resolves the one tapped, or null. */
  const chooseSheet = (question, names) => new Promise((resolve) => {
    const { sheet, close } = openSheet(
      `<p class="act-question">${esc(question)}</p><div class="secret-choices">${names.map((n) =>
        `<button type="button" class="act-button" data-name="${esc(n)}">${esc(n)} <small>${esc(fileFor(n))}</small></button>`).join("")}</div>` +
      `<div class="act-buttons"><button type="button" class="act-button" data-answer="no">Cancel</button></div>`,
      "act-ask", () => resolve(null));
    sheet.addEventListener("click", (event) => {
      const button = event.target.closest("button");
      if (!button) return;
      close();
      resolve(button.dataset.name || null);
    });
  });

  /** A new name: its value, and every environment it goes into at once. */
  const addSheet = () => new Promise((resolve) => {
    const { sheet, close } = openSheet(
      `<form class="act-text secret-new">
        <p class="act-question">New secret</p>
        <input class="act-input secret-name" placeholder="NAME" aria-label="Name" autocapitalize="characters" autocorrect="off" spellcheck="false" autocomplete="off">
        <input class="act-input secret-value" placeholder="Value" aria-label="Value" autocapitalize="off" autocorrect="off" spellcheck="false" autocomplete="off">
        <p class="group-label">Set it in</p>
        <div class="secret-envs">${columns.map((e, i) =>
          `<label><input type="checkbox" value="${esc(e)}"${i === 0 ? " checked" : ""}> ${esc(e)}</label>`).join("")}</div>
        <p class="act-error" hidden></p>
        <div class="act-buttons"><button type="button" class="act-button" data-answer="no">Cancel</button>
          <button type="submit" class="act-button fill">Add</button></div>
      </form>`, "act-ask", () => resolve(false));
    const form = sheet.querySelector("form");
    const wrong = form.querySelector(".act-error");
    const say = (text) => { wrong.textContent = text; wrong.hidden = false; };
    form.querySelector('[data-answer="no"]').addEventListener("click", () => { close(); resolve(false); });
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const key = form.querySelector(".secret-name").value.trim();
      const value = form.querySelector(".secret-value").value;
      const into = [...form.querySelectorAll(".secret-envs input:checked")].map((box) => box.value);
      if (!KEY.test(key)) { say("A name is letters, digits and _, not starting with a digit."); return; }
      if (!into.length) { say("Tick at least one environment."); return; }
      const there = into.filter((e) => (rows.get(key) || {})[e]);
      if (there.length) { say(`${key} is in ${there.join(", ")} already: tap its cell to change it.`); return; }
      try {
        for (const environment of into) await api("PUT", itemUrl(vault, key), { value, environment });
      } catch (err) { say(err.message); return; }
      close();
      resolve(true);
    });
    form.querySelector(".secret-name").focus();
  });

  /** One value in one environment: changed, set for the first time, or taken out. */
  const cellSheet = async (key, environment) => {
    const set = !!(rows.get(key) || {})[environment];
    let value = "";
    if (set) {
      try { value = (await api("GET", itemUrl(vault, key, environment))).value || ""; }
      catch (err) { toast(err.message); return false; }
    }
    if (!writes) { await copy(value); return false; }
    return new Promise((resolve) => {
      const many = value.includes("\n");
      const { sheet, close } = openSheet(
        `<form class="act-text secret-edit">
          <p class="act-question"><code>${esc(key)}</code></p>
          <p class="act-description">${esc(environment)} · ${esc(fileFor(environment))}</p>
          ${many ? `<textarea class="act-input long" rows="4" aria-label="Value" spellcheck="false">${esc(value)}</textarea>`
            : `<input class="act-input" value="${esc(value)}" placeholder="Value" aria-label="Value" autocapitalize="off" autocorrect="off" spellcheck="false" autocomplete="off">`}
          <div class="act-buttons"><button type="button" class="act-button" data-answer="no">Cancel</button>
            ${set ? `<button type="button" class="act-button danger" data-answer="remove">Remove</button>` : ""}
            <button type="submit" class="act-button fill">Save</button></div>
        </form>`, "act-ask", () => resolve(false));
      const form = sheet.querySelector("form");
      const input = form.querySelector(".act-input");
      form.querySelector('[data-answer="no"]').addEventListener("click", () => { close(); resolve(false); });
      const remove = form.querySelector('[data-answer="remove"]');
      if (remove) remove.addEventListener("click", async () => {
        try { await api("DELETE", itemUrl(vault, key, environment)); } catch (err) { toast(err.message); }
        close();
        resolve(true);
      });
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        try { await api("PUT", itemUrl(vault, key), { value: input.value, environment }); }
        catch (err) { toast(err.message); return; }
        close();
        resolve(true);
      });
      input.focus();
      if (!many) input.select();
    });
  };

  await draw();
}

// -- a list of secrets -------------------------------------------------------------------
/** The buttons over a list of the foundational `secret`: the environment on screen, out as a file and in from one. */
export function secretsBar(model, writes) {
  if (model.id !== "secret") return "";
  return `<div class="secrets-bar">` +
    (writes ? `<button type="button" class="chip env-import">Import .env</button>` : "") +
    `<button type="button" class="chip env-save">Export .env</button></div>`;
}

/** Wire secretsBar's buttons. The vault and environment are the levels the
    list stands on, the server's defaults where it stands on none. */
export function wireSecretsBar(root, levels, chosen, after) {
  const add = root.querySelector(".secrets-bar .env-import");
  const save = root.querySelector(".secrets-bar .env-save");
  if (!add && !save) return;
  const at = (name, fallback) => {
    const i = levels.findIndex((f) => f.name === name);
    return (i >= 0 && chosen[i]) || fallback;
  };
  const where = () => ({ vault: at("vault", "default"), environment: at("environment", "local") });
  if (add) add.addEventListener("click", async () => {
    const { vault, environment } = where();
    if (await importEnv(vault, environment, "local")) after();
  });
  if (save) save.addEventListener("click", () => {
    const { vault, environment } = where();
    exportEnv(vault, environment, fileFor(environment, "local"));
  });
}
