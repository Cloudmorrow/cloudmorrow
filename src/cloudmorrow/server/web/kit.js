/* The kit: the screens a Quill is drawn with, on the phone and the full web
   app alike.

   A Quill never ships a screen. It names one of these — a board, a list, a
   detail — and says which of its fields go where, and everything below is
   drawn from that and from the datamodel alone. Nothing in this file knows
   what a task is. A board is a model with an enum for its lanes (or a link
   to the records that are its lanes: a pipeline's stages), a list is
   a model with a title, and every record, of every model, opens on the
   same sheet with the widget its kind has.

   So a change here is a change to every Quill at once. When a Quill cannot
   say something with what is here, the kit grows — here, and in the
   terminal's kit, together — rather than that Quill growing a screen.

   quills.js owns the addresses and hands each screen its place: `at` is
   {quill, screen, tab, base}, where base is the screen's own hash. */

import {
  SAVE_DELAY, api, app, back, esc, fitArea, formatDate, heading, icons, localMinute, mount, nav, occupy,
  litDone, pixelIcon, recordsUrl, renderRoute, replace, seconds, session, setScreenSettings, setStatus, store, tabs, toast, vacate,
  wireSaveKey,
  wireShell,
} from "./core.js";
import { installCard } from "./install.js";
import { drawsHere, renderGroupedList, secretWidget, wireSecretWidgets } from "./kit_grouped.js";
import { projectsSheet } from "./kit_projects.js";
import { calendarSheet, renderCalendar } from "./kit_calendar.js";
import { spaceSection, wireSpace } from "./kit_space.js";
// Each element beyond the first four is a file of its own, drawn from here.
import { renderEditor, renderEditorPage } from "./kit_editor.js";
// A sheet is a spreadsheet over a text file: the editor's lists, a grid for a page.
import { renderCells, renderCellsPage } from "./kit_cells.js";
// A document is a page of blocks over a .docs (or Word) file: the editor's lists, a page of its own.
import { renderDocs, renderDocsPage } from "./kit_docs.js";
import { renderGrid, renderGridItem } from "./kit_grid.js";
import { renderThread } from "./kit_thread.js";
// A timeline is a video editor: the viewer, the tracks, the effects.
import { renderTimeline, timelineSheet } from "./kit_timeline.js";
// A photo is a photo editor: one picture turned, cropped, resized, with words on it.
import { photoSheet, renderPhoto } from "./kit_photo.js";
// A chess board: games between people, or against the computer, with clocks.
import { renderChess } from "./kit_chess.js";
// A view is a Quill's own screen, drawn from the tree its code returns.
import { renderView } from "./kit_view.js";
import { dataSheet, renderData } from "./kit_data.js";
// And a Quill's actions, on every record's sheet.
import {
  contextMenus, formFields, linksFor, readFields, recordChoices, sheetSection, wireFields, wireSheetSection,
} from "./actions.js";
import { ask, askText, openSheet } from "./dialog.js";
import { spellingLink } from "./spelling.js";

const own = {
  // The plus on a lane: a card straight into it.
  plus: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
  // What a board is, for the button that opens its own sheet.
  more: '<svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor"><circle cx="5" cy="12" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="19" cy="12" r="2"/></svg>',
};

// -- reading a datamodel -----------------------------------------------------------
export const fieldOf = (model, name) => model.fields.find((f) => f.name === name);
export const titleField = (at, model) => (model.id === at.screen.model && at.screen.title) || model.title;
export const titleOf = (model, record, name = model.title) => String(record.fields[name] || "").trim() || "Untitled";
/** Where one record opens. */
export const sheetHash = (at, model, id) =>
  `#/r/${encodeURIComponent(at.quill.id)}/${encodeURIComponent(at.screen.id)}/${encodeURIComponent(model)}/${encodeURIComponent(id)}`;

// -- what you may do here -------------------------------------------------------------
// The server fits every Quill to whoever asks (docs/CIRCLES.md): each of its
// datamodels comes with your `access`, "write" or "read", and one you may not
// read is not sent at all — nor are the link fields that point at it. Read is
// drawn as read: the same screen, with nothing on it that writes. Every kit
// file asks here, per datamodel, rather than reading `access` itself.

/** Whether you may make, change, move and delete *model*'s records. A
    datamodel that is not there is not yours to write; one with no `access`
    is from a server without circles, where everybody may. */
export const mayWrite = (model) => !!model && model.access !== "read";
/** The same, for a datamodel of the Quill on screen, by id. */
export const canWrite = (at, modelId) => mayWrite(at.quill.models[modelId]);

/** The circle on a card for somebody who may only look: the state, not a button. */
const stillTick = (state, label) =>
  `<span class="tick still" role="img" aria-label="${esc(label)}">${circle(state)}</span>`;

// "Add a task", "Add an entry": the label is the model's, the article is ours.
export const aOr = (label) => (/^[aeiou]/i.test(label) ? "an " : "a ") + label.toLowerCase();
export const plural = (label) => (/s$/i.test(label) ? label : label + "s");

/** The lanes of an enum field, as [value, label] pairs. */
const lanesOf = (f) => f.values.map((value, i) => [value, (f.labels && f.labels[i]) || value]);

/** A value as a line of text says it: an enum by its label, a date as a date. */
export function spoken(f, value, links = {}) {
  if (value === null || value === undefined || value === "") return "";
  switch (f.kind) {
    case "enum": {
      const at = f.values.indexOf(value);
      return at === -1 ? String(value) : (f.labels && f.labels[at]) || String(value);
    }
    case "bool": return value ? f.label : "";
    case "date": {
      const day = new Date(value + "T00:00:00");
      return Number.isNaN(day.getTime()) ? String(value)
        : day.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
    }
    case "datetime": {
      // A bare date in a datetime field is a whole day: said as the day, not
      // as midnight somewhere else turned into one o'clock here.
      if (String(value).length === 10) return spoken({ ...f, kind: "date" }, value, links);
      return seconds(value) ? formatDate(seconds(value), { long: true }) : String(value);
    }
    case "link": return links[value] || "";
    // An amount reads as one: 56,000 rather than 56000.0.
    case "decimal": return Number.isFinite(Number(value))
      ? Number(value).toLocaleString(undefined, { maximumFractionDigits: 2 }) : String(value);
    case "json": return JSON.stringify(value);
    default: return String(value);
  }
}

// What a card can say about a record besides its title: how many of the
// body's `- [ ]` lines are ticked, and the first line that is not one.
function bodyMeta(body) {
  let preview = "";
  let done = 0;
  let total = 0;
  for (const line of String(body || "").split("\n")) {
    const box = /^\s*[-*]\s+\[([ xX])\]/.exec(line);
    if (box) {
      total += 1;
      if (box[1] !== " ") done += 1;
    } else if (!preview && line.trim()) {
      preview = line.trim().replace(/^#+\s*/, "");
    }
  }
  return { preview, done, total };
}

// A record an expire job will take says so, counted in days — the same
// promise the job keeps, told before it is kept rather than after.
export function timeLeft(expiresAt) {
  const at = seconds(expiresAt);
  if (!at) return "";
  const days = Math.ceil((at * 1000 - Date.now()) / 86400000);
  if (days <= 0) return "Goes today";
  return `${days} day${days === 1 ? "" : "s"} left`;
}

// The circle on a card: empty in the first lane, full in the last, and a
// dot in any lane between — somewhere along the way.
export const circle = (state) => `<span class="check ${state}">${state === "done" ? icons.tick : ""}</span>`;

// Whether a card is worth making draggable. A phone has the circle and the
// lane control and no way to drag anything, and `draggable` on a touch
// screen is only something for a long press to catch on.
export const canDrag = () => matchMedia("(hover: hover) and (pointer: fine)").matches;

/** Dragging a card along and between lanes, with the mouse. `root` holds
    the lanes; `card`, `lane` and `group` are the selectors for a card, a
    lane and the box in a lane the cards sit in; a lane says which it is
    in `data-lane`. The pointer carries a picture of the card as it was,
    and the card itself becomes a slot — its own size, dashed, nothing in
    it (kit.css) — that moves through the lanes under the pointer, so where
    the card would land is where the slot already is. Letting go on a lane
    calls `drop(card, lane, index)`, the index being the slot's place among
    the lane's cards; letting go anywhere else puts the card back where it
    came from. Wired once per drawing: the cards are the ones on the page. */
export function dragLanes(root, { card, lane, group, drop }) {
  if (!canDrag()) return;
  let held = null;
  let from = null;
  let dropped = false;
  // The lane's other cards, in order, and the one the slot goes before:
  // the first whose middle is below the pointer. None means last.
  const place = (box, y) => {
    const others = [...box.querySelectorAll(card)].filter((c) => c !== held);
    const next = others.find((c) => {
      const rect = c.getBoundingClientRect();
      return y < rect.top + rect.height / 2;
    }) || null;
    return { next, index: next ? others.indexOf(next) : others.length };
  };
  for (const c of root.querySelectorAll(`${card}[draggable="true"]`)) {
    c.addEventListener("dragstart", (event) => {
      held = c;
      from = { parent: c.parentNode, next: c.nextSibling };
      dropped = false;
      event.dataTransfer.effectAllowed = "move";
      // Firefox starts no drag at all without something on the transfer.
      event.dataTransfer.setData("text/plain", c.dataset.id);
      // The picture under the pointer is the card, held where it was
      // taken hold of. It is painted once this handler returns, so the
      // card turns into the slot only after that.
      const rect = c.getBoundingClientRect();
      event.dataTransfer.setDragImage(c, event.clientX - rect.left, event.clientY - rect.top);
      setTimeout(() => { if (held === c) c.classList.add("dragging"); }, 0);
    });
    c.addEventListener("dragend", () => {
      c.classList.remove("dragging");
      for (const l of root.querySelectorAll(".over")) l.classList.remove("over");
      if (!dropped) from.parent.insertBefore(c, from.next);
      held = null;
    });
  }
  for (const l of root.querySelectorAll(lane)) {
    const box = l.querySelector(group);
    l.addEventListener("dragover", (event) => {
      if (!held || !box) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = "move";
      l.classList.add("over");
      const { next, index } = place(box, event.clientY);
      const now = held.parentNode === box ? [...box.querySelectorAll(card)].indexOf(held) : -1;
      if (now !== index) box.insertBefore(held, next);
    });
    l.addEventListener("dragleave", (event) => {
      if (!l.contains(event.relatedTarget)) l.classList.remove("over");
    });
    l.addEventListener("drop", (event) => {
      if (!held || !box) return;
      event.preventDefault();
      dropped = true;
      l.classList.remove("over");
      drop(held, l.dataset.lane, [...box.querySelectorAll(card)].indexOf(held));
    });
  }
}

// The kit elements this file draws. The server refuses to install a screen
// of any other kind until every surface draws it, and a test holds this
// list to the server's; the check below is for a server newer than the page.
export const DRAWS = ["list", "board", "detail", "form", "calendar", "grid", "editor", "sheet", "document", "thread", "timeline", "photo", "chess", "view", "data"];

// Each element that is more than rows is a file of its own: kit_<kit>.js.
const OWN = { calendar: renderCalendar, thread: renderThread, timeline: renderTimeline, photo: renderPhoto, chess: renderChess, view: renderView, data: renderData };
// And what it changes on the record sheet, if anything: kit_<kit>.js again.
const SHEETS = { calendar: calendarSheet, timeline: timelineSheet, photo: photoSheet, data: dataSheet, list: projectsSheet };

// A screen that writes words — an editor, a document — has the gear too,
// to the spelling settings (spelling.js), when its Quill has none of its own.
const WRITES_WORDS = new Set(["editor", "document"]);
const gearFor = (at) => {
  if (at.settings) return { title: at.screen.label, ...at.settings };
  return WRITES_WORDS.has(at.screen.kit) ? { title: at.screen.label, ...spellingLink() } : null;
};

export async function renderKitScreen(at, arg) {
  const { kit } = at.screen;
  // A Quill with settings of its own has the gear on each screen's title
  // (core.js's heading); quills.js said whether and where.
  setScreenSettings(gearFor(at));
  if (kit === "board") return renderBoard(at, arg);
  if (OWN[kit]) return OWN[kit](at, arg);
  if (kit === "editor") return renderEditor(at, arg);
  if (kit === "sheet") return renderCells(at, arg);
  if (kit === "document") return renderDocs(at, arg);
  // A list picked through by group, or with a field kept hidden: kit_grouped.js.
  if (kit === "list" && drawsHere(at.quill.models[at.screen.model], at.screen)) return renderGroupedList(at, arg);
  if (kit === "grid") return renderGrid(at, arg);
  if (DRAWS.includes(kit)) return renderList(at);
  mount(nav({ title: at.screen.label }) + `<main>${heading(at.screen.label)}
    <p class="empty"><b>Not on this app yet</b>This screen is a ${esc(kit)}, which this
      version of the app cannot draw. Reload to fetch the newest.</p></main>` + tabs(at.tab));
  wireShell();
}

// -- the board ----------------------------------------------------------------------
async function renderBoard(at, arg) {
  const { quill, screen } = at;
  const model = quill.models[screen.model];
  const title = titleField(at, model);

  // The groups, when the board has them: the chips across the top, each a
  // record of the model the group field links to.
  const groupField = screen.group ? fieldOf(model, screen.group) : null;
  const groupModel = groupField ? quill.models[groupField.to] : null;
  // A board over records you may only read is one you look at: no adding,
  // no ticking, no dragging. Boards of your own are the boards' model's.
  const writes = mayWrite(model);
  const remembered = "kit." + at.tab;
  let groups = [];
  let group = null;
  if (groupModel) {
    groups = await api("GET", recordsUrl(groupModel.id));
    // The one you asked for, else the one you had open, else the first.
    group = groups.find((g) => g.id === (arg || store.get(remembered))) || groups[0] || null;
    if (arg && (!group || group.id !== arg)) {
      toast(`That ${groupModel.label.toLowerCase()} is gone`);
      replace(group ? `${at.base}/${encodeURIComponent(group.id)}` : at.base);
    }
    store.set(remembered, group ? group.id : null);
  }

  const name = group ? titleOf(groupModel, group) : screen.label;
  // The groups, and on the end of them the way to start another. The row
  // is there even with one group: that last chip is what it is for then.
  const chips = !groupModel ? "" : `<p class="chips-label">${esc(groupModel.label)}</p><div class="chips">${groups.map((g) =>
    `<a class="chip${g === group ? " active" : ""}" href="${at.base}/${encodeURIComponent(g.id)}">${esc(titleOf(groupModel, g))}</a>`).join("")}` +
    (mayWrite(groupModel) ? `<button class="chip new-group" type="button">+ New ${esc(groupModel.label.toLowerCase())}</button>` : "") + `</div>`;
  // The group's own sheet is where it is renamed and deleted: a board is a
  // record like any other, and gets the sheet every record gets.
  const actions = (group
    ? `<a class="button" href="${sheetHash(at, groupModel.id, group.id)}" aria-label="${esc(groupModel.label)} details">${own.more}</a>`
    : "") + (writes ? `<button class="compose" aria-label="New ${esc(model.label.toLowerCase())}">${icons.compose}</button>` : "");
  // Read before the page is drawn, so the lanes come up with their cards in.
  const board = groupModel && !group ? null : await boardData(at, group ? { [groupField.name]: group.id } : {});
  mount(nav({ title: name }) + `
    <main>
      ${heading(name, !groupModel || group ? actions : "")}
      ${chips}
      <div class="install-slot">${installCard()}</div>
      <div class="listing"></div>
    </main>` + tabs(at.tab));
  wireShell();
  const listing = app.querySelector(".listing");
  if (!board) {
    listing.innerHTML = `<p class="empty mascot"><b>No ${esc(groupModel.label.toLowerCase())} yet</b>${
      mayWrite(groupModel) ? "Start one above, and it will show up here." : "When there is one, it will show up here."}</p>`;
  } else {
    const drawn = drawBoard(listing, at, board, { where: group ? titleOf(groupModel, group) : "" });
    // New records go in the first lane of the group on screen — or, from a
    // lane's own plus, in that lane. The sheet offers the body too, so a
    // card's subtasks are typed as it is made rather than on a second visit.
    if (drawn.canAdd) wirePen(quill, model, title, drawn.make, drawn.offer);
  }
  const more = app.querySelector(".new-group");
  if (more) more.addEventListener("click", () => newGroup(at, groupModel));
}

/** What a board draws, read from the server: its lanes and its cards, those
    whose fields are *only* (a group on the Board screen, a project on the
    project's page — kit_projects.js). *at* is the board screen's. */
export async function boardData(at, only = {}) {
  const { quill, screen } = at;
  const model = quill.models[screen.model];
  const laneField = fieldOf(model, screen.lane);
  // Lanes that are records — a pipeline's stages — are read from the
  // server, those of the group on screen; an enum's are there already.
  const laneModel = laneField.kind === "link" ? quill.models[laneField.to] : null;
  const groupField = screen.group ? fieldOf(model, screen.group) : null;
  const groupModel = groupField ? quill.models[groupField.to] : null;
  const group = groupField && only[groupField.name] ? { id: only[groupField.name] } : null;
  const query = Object.entries(only).map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v)}`).join("&");
  const listUrl = () => recordsUrl(model.id) + (query ? `?${query}` : "");
  const records = await api("GET", listUrl());
  // Said under a card's title: one field, or a few with a dot between —
  // not one every card here has the same of, as the project on its page.
  const underFields = [].concat(screen.subtitle || []).filter((n) => !(n in only))
    .map((n) => fieldOf(model, n)).filter(Boolean);
  const said = await linkTitles(quill, underFields);
  const lanes = laneModel ? await recordLanes(laneModel, groupModel, group) : lanesOf(laneField);
  let doneLane = null;
  if (laneModel) {
    const done = screen.done && typeof screen.done === "object"
      ? lanes.find((lane) => Object.entries(screen.done).every(([k, v]) => lane[2].fields[k] === v)) : null;
    doneLane = done ? done[0] : null;
  }
  const first = lanes.length ? lanes[0][0] : null;
  if (lanes.length && doneLane === null) doneLane = typeof screen.done === "string" ? screen.done : lanes[lanes.length - 1][0];
  return { model, laneField, laneModel, lanes, first, doneLane, records, listUrl, underFields, said, only };
}

/** A board's lanes and cards, drawn into *listing* from what boardData read:
    ticking, dragging, a plus on each lane and the menu on each card. What it
    gives back is how a card is made here, for a pen to use. *where* is said
    on the sheet that makes one ("To Do on Website"); *empty* is what is said
    when there is nothing yet, the mascot pointing at the pen unless told. */
export function drawBoard(listing, at, data, { where = "", empty = null } = {}) {
  const { quill, screen } = at;
  const { model, laneField, laneModel, lanes, first, doneLane, listUrl, underFields, said, only } = data;
  let { records } = data;
  const title = titleField(at, model);
  const writes = mayWrite(model);
  const stateOf = (value) => (value === doneLane ? "done" : value === first ? "" : "part");
  // A card whose lane is not one of these — none yet, or a stage since
  // deleted — is drawn in the first, where it can be moved from.
  const laneOf = (r) => (lanes.some(([lane]) => lane === r.fields[laneField.name]) ? r.fields[laneField.name] : first);
  const canAdd = writes && (!laneModel || lanes.length > 0);
  const noun = model.label.toLowerCase();
  const given = { [laneField.name]: first, ...only };
  const offer = { given, where, also: screen.body ? [screen.body] : [] };
  const make = async (fields) => {
    records.push(await api("POST", recordsUrl(model.id), { fields }));
    show();
  };
  const nothing = () => (empty === null ? emptyList(model, writes) : empty);

  const card = (r) => {
    const state = stateOf(laneOf(r));
    let meta = "";
    const left = timeLeft(r.expires_at);
    if (left) meta += `<span class="date expires">${left}</span>`;
    const under = underFields.map((f) => spoken(f, r.fields[f.name], said[f.name])).filter(Boolean);
    if (under.length) meta += `<span class="preview">${esc(under.join(" · "))}</span>`;
    if (screen.body) {
      const { preview, done, total } = bodyMeta(r.fields[screen.body]);
      if (total) meta += `<span class="date">${done} of ${total}</span>`;
      if (preview) meta += `<span class="preview">${esc(preview)}</span>`;
    }
    // The link in a card is not dragged on its own: a browser would carry
    // it as a small box with the address in, rather than the card.
    const drags = writes && canDrag();
    return `<div class="row card${state === "done" ? " is-done" : ""}" data-id="${esc(r.id)}"${drags ? ` draggable="true"` : ""}>
      ${writes ? `<button class="tick" data-id="${esc(r.id)}" aria-label="${state === "done" ? "Not done" : "Done"}">${circle(state)}</button>`
        : stillTick(state, (lanes.find(([lane]) => lane === laneOf(r)) || [])[1] || "")}
      <a class="main" href="${sheetHash(at, model.id, r.id)}"${drags ? ` draggable="false"` : ""}>
        <span class="title">${esc(titleOf(model, r, title))}</span>${meta ? `<span class="meta">${meta}</span>` : ""}</a></div>`;
  };
  const show = () => {
    if (!lanes.length) {
      listing.innerHTML = `<p class="empty mascot"><b>No lanes yet</b>This board's lanes are ${
        esc(laneModel.label.toLowerCase())} records, and there are none here yet.</p>`;
      return;
    }
    // Nothing on it yet: on the phone, where empty lanes are not drawn,
    // the mascot points at the pen; on a computer the columns are there
    // with their pluses, and the mascot is not (kit.css).
    if (!records.length && !canAdd) {
      listing.innerHTML = nothing();
      return;
    }
    // Each lane is wrapped, which the phone cannot tell — a plain block
    // around what was already there — and which a computer lays out as
    // columns. A lane with nothing in it is hidden rather than skipped,
    // because on a board of columns an empty one is still somewhere to
    // drop a card.
    listing.innerHTML = (records.length ? "" : nothing()) +
      `<div class="board" style="--lanes: ${lanes.length}">` + lanes.map(([lane, label]) => {
      const rows = records.filter((r) => laneOf(r) === lane)
        .sort((a, b) => a.position - b.position);
      return `<div class="lane${rows.length ? "" : " lane-empty"}" data-lane="${esc(lane)}">` +
        `<p class="group-label">${esc(label)}${canAdd
          ? `<button type="button" class="lane-add" data-lane="${esc(lane)}" aria-label="New ${esc(noun)} in ${esc(label)}">${own.plus}</button>` : ""}</p>` +
        (rows.length
          ? `<div class="group">${rows.map(card).join("")}</div>`
          : `<div class="group nothing"><span>Nothing here</span></div>`) +
        `</div>`;
    }).join("") + `</div>`;
    for (const button of listing.querySelectorAll("button.tick")) {
      button.addEventListener("click", () => toggle(button.dataset.id));
    }
    // The plus under a lane's name: the same sheet the pen opens, with
    // the card already in that lane.
    for (const button of listing.querySelectorAll("button.lane-add")) {
      button.addEventListener("click", () => {
        const lane = button.dataset.lane;
        const label = (lanes.find(([value]) => value === lane) || [])[1] || lane;
        createSheet(quill, model, title, make, {
          ...offer, given: { ...given, [laneField.name]: lane }, where: [label, where].filter(Boolean).join(" on "),
        });
      });
    }
    if (writes) wireDragging();
  };

  // The circle is the short way through the lanes: tap to finish, tap
  // again to take it back to the start.
  const toggle = async (id) => {
    const record = records.find((r) => r.id === id);
    if (!record) return;
    const to = laneOf(record) === doneLane ? first : doneLane;
    try {
      const moved = await api("POST", recordsUrl(model.id, id) + "/move", { fields: { [laneField.name]: to } });
      records = records.map((r) => (r.id === id ? moved : r));
      show();
    } catch (err) { toast(err.message); }
  };

  recordMenus(listing, at, model, () => records, async () => {
    records = await api("GET", listUrl());
    show();
  });

  // -- dragging a card ------------------------------------------------------
  // What the mouse has instead of the circle and the lane control, and the
  // same move the TUI's own drag ends in (dragLanes). The whole board comes
  // back after it rather than the one card: moving a card renumbers the
  // lane it left and the lane it landed in.
  const moveTo = async (id, lane, index) => {
    try {
      await api("POST", recordsUrl(model.id, id) + "/move", { fields: { [laneField.name]: lane }, index });
      records = await api("GET", listUrl());
      show();
    } catch (err) { toast(err.message); }
  };

  function wireDragging() {
    dragLanes(listing, {
      card: ".row.card", lane: ".lane", group: ".group",
      drop: (card, lane, index) => moveTo(card.dataset.id, lane, index),
    });
  }

  show();
  return { canAdd, make, offer };
}

/** A board's lanes when they are records: [id, title, record], in their order,
    and — on a board with groups — only those that link to the group on screen. */
async function recordLanes(laneModel, groupModel, group) {
  const by = groupModel && group ? laneModel.fields.find((f) => f.kind === "link" && f.to === groupModel.id) : null;
  const rows = await api("GET", recordsUrl(laneModel.id) +
    (by ? `?${encodeURIComponent(by.name)}=${encodeURIComponent(group.id)}` : ""));
  return rows.sort((a, b) => a.position - b.position).map((r) => [r.id, titleOf(laneModel, r), r]);
}

// A group wants only a name, as a folder does in Notes. The new one opens
// as soon as it exists, with nothing in it yet.
async function newGroup(at, groupModel) {
  const text = (await askText(`${groupModel.label} name`) || "").trim();
  if (!text) return;
  try {
    const made = await api("POST", recordsUrl(groupModel.id), { fields: { [groupModel.title]: text } });
    replace(`${at.base}/${encodeURIComponent(made.id)}`);
    renderRoute();
  } catch (err) { toast(err.message); }
}

/** What an empty listing says: that the pen at the top makes the first, or —
    for somebody who may only look — that there is nothing to look at yet. */
export const emptyList = (model, writes) => (writes
  ? `<p class="empty mascot"><b>Nothing here yet</b>${esc(penSays(model))}</p>`
  : `<p class="empty mascot"><b>Nothing here yet</b>When there is, it will show up here.</p>`);

/** The words an empty screen says about the pen. */
export const penSays = (model) => `Make the first ${model.label.toLowerCase()} with the pen at the top.`;

/** The pen at the top of a screen: it opens the sheet that makes one. There
    is no line to type into on the page itself — making one is the pen's.
    *given* is what the screen already says (the lane, the group it is in),
    *also* names fields the sheet offers though the record could do without
    them (a board's body), and *create(fields)* makes the record from what
    the sheet adds to it. */
export function wirePen(quill, model, title, create, { given = {}, where = "", also = [] } = {}) {
  const pen = app.querySelector(".heading .compose");
  if (pen) pen.addEventListener("click", () => createSheet(quill, model, title, create, { given, where, also }));
}

/** The sheet that makes one: its title first, then each field it cannot be
    made without, then the ones the screen asked to offer, drawn with the
    record sheet's widgets as an action's form is. What goes wrong is said
    under the fields, and what was typed stays. */
export async function createSheet(quill, model, title, create, { given = {}, where = "", also = [] } = {}) {
  const named = fieldOf(model, title);
  const head = { ...(named || { name: title, kind: "string" }), label: named ? named.label : "Name", required: true };
  const needed = model.fields.filter((f) =>
    f.required && f.name !== title && !(f.name in given) && f.default === undefined);
  const offered = also.map((n) => fieldOf(model, n))
    .filter((f) => f && f.name !== title && !(f.name in given) && !needed.includes(f));
  const fields = [head, ...needed, ...offered];
  const links = await linksFor(quill, fields);
  const noun = model.label.toLowerCase();
  const { sheet, close } = openSheet(
    `<form class="act-form record kit-new" novalidate>` +
    `<p class="act-sheet-title">New ${esc(noun)}</p>` +
    (where ? `<p class="act-description">In ${esc(where)}</p>` : "") +
    formFields(fields, {}, links) +
    `<p class="act-error" role="alert" hidden></p>` +
    `<div class="act-buttons"><button type="button" class="act-button" data-cancel>Cancel</button>` +
    `<button type="submit" class="act-button primary">Create</button></div>` +
    `</form>`, "act-form-sheet");
  const form = sheet.querySelector("form");
  const errorEl = form.querySelector(".act-error");
  const showError = (text) => { errorEl.textContent = text; errorEl.hidden = !text; };
  wireFields(form);
  form.querySelector("[data-cancel]").addEventListener("click", close);
  const first = form.querySelector("input:not([type=checkbox]), textarea, select");
  if (first) first.focus();
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const read = readFields(form, fields);
    if (read.problem) { showError(read.problem); return; }
    const submit = form.querySelector("[type=submit]");
    submit.disabled = true;
    showError("");
    try {
      await create({ ...given, ...read.fields });
      close();
    } catch (err) {
      showError(err.message);
    } finally {
      submit.disabled = false;
    }
  });
}

// -- the list, and the detail -------------------------------------------------------
// A list is rows titled by one field, with a second under it and a circle
// for a bool if the screen names them. A detail is the same rows, saying
// the fields it names, and opening on a sheet that shows only those.
async function renderList(at) {
  const { quill, screen } = at;
  const model = quill.models[screen.model];
  const title = titleField(at, model);
  const tick = screen.kit === "list" && screen.tick ? fieldOf(model, screen.tick) : null;
  const under = screen.kit === "list"
    ? [screen.subtitle].filter(Boolean)
    : (screen.fields || []).filter((n) => n !== title).slice(0, 2);
  const underFields = under.map((n) => fieldOf(model, n)).filter(Boolean);
  const writes = mayWrite(model);
  let records = await api("GET", recordsUrl(model.id));
  const links = await linkTitles(quill, underFields);

  mount(nav({ title: screen.label }) + `
    <main>
      ${heading(screen.label, writes ? `<button class="compose" aria-label="New ${esc(model.label.toLowerCase())}">${icons.compose}</button>` : "")}
      <div class="install-slot">${installCard()}</div>
      <div class="listing"></div>
    </main>` + tabs(at.tab));
  wireShell();
  const listing = app.querySelector(".listing");

  const row = (r) => {
    const said = underFields.map((f) => spoken(f, r.fields[f.name], links[f.name])).filter(Boolean);
    const left = timeLeft(r.expires_at);
    const meta = (left ? `<span class="date expires">${left}</span>` : "") +
      (said.length ? `<span class="preview">${esc(said.join(" · "))}</span>` : "");
    const text = `<span class="title">${esc(titleOf(model, r, title))}</span>${meta ? `<span class="meta">${meta}</span>` : ""}`;
    if (!tick) {
      return `<a class="row" data-id="${esc(r.id)}" href="${sheetHash(at, model.id, r.id)}"><span class="main">${text}</span>${icons.chevronRight}</a>`;
    }
    const on = !!r.fields[tick.name];
    return `<div class="row card${on ? " is-done" : ""}" data-id="${esc(r.id)}">
      ${writes ? `<button class="tick" data-id="${esc(r.id)}" aria-label="${esc(tick.label)}" aria-pressed="${on}">${circle(on ? "done" : "")}</button>`
        : stillTick(on ? "done" : "", on ? tick.label : `Not ${tick.label.toLowerCase()}`)}
      <a class="main" href="${sheetHash(at, model.id, r.id)}">${text}</a></div>`;
  };
  const show = () => {
    listing.innerHTML = records.length
      ? `<div class="group kit-list">${records.map(row).join("")}</div>`
      : emptyList(model, writes);
    for (const button of listing.querySelectorAll("button.tick")) {
      button.addEventListener("click", () => flip(button.dataset.id));
    }
  };
  const flip = async (id) => {
    const record = records.find((r) => r.id === id);
    if (!record) return;
    try {
      const changed = await api("PATCH", recordsUrl(model.id, id),
        { fields: { [tick.name]: !record.fields[tick.name] }, rev: record.rev });
      records = records.map((r) => (r.id === id ? changed : r));
    } catch (err) {
      toast(err.status === 409 ? "That changed somewhere else" : err.message);
      records = await api("GET", recordsUrl(model.id));
    }
    show();
  };
  show();
  recordMenus(listing, at, model, () => records, async () => {
    records = await api("GET", recordsUrl(model.id));
    show();
  });
  wirePen(quill, model, title, async (fields) => {
    records.push(await api("POST", recordsUrl(model.id), { fields }));
    show();
  });
}

// The menu every row and card has — a right-click on a computer, a finger
// held on it on a phone: Open, and the actions on the record's datamodel,
// the ones its sheet has (actions.js). Wired once on the listing, which
// stays while the rows in it are drawn again.
function recordMenus(listing, at, model, recordsNow, again) {
  contextMenus(listing, ".row[data-id]", (el) => {
    const record = recordsNow().find((r) => r.id === el.dataset.id);
    return record ? recordChoices(record, { open: sheetHash(at, model.id, record.id), here: at, after: again }) : null;
  });
}

/** For each link field: the linked records' titles, by id.

    With the *record* they are for, a link stays inside what the record is
    in: when the record and the linked datamodel both link to the same
    thing — a deal and a stage, each in a book — only the linked records in
    the record's own are offered (and whatever it points at now). */
export async function linkTitles(quill, fields, record = null, model = null) {
  const out = {};
  for (const f of fields) {
    if (f.kind !== "link" || !quill.models[f.to]) continue;
    const target = quill.models[f.to];
    let rows = await api("GET", recordsUrl(target.id));
    if (record && model) {
      rows = rows.filter((r) => r.id === record.fields[f.name] || sameHome(target, r, model, record, f));
    }
    out[f.name] = Object.fromEntries(rows.map((r) => [r.id, titleOf(target, r)]));
  }
  return out;
}

/** Whether *linked* is where *record* is, by every other link the two share. */
function sameHome(target, linked, model, record, through) {
  return target.fields.every((g) => {
    if (g.kind !== "link" || !linked.fields[g.name]) return true;
    const mine = model.fields.find((h) => h.kind === "link" && h.to === g.to && h.name !== through.name);
    return !mine || !record.fields[mine.name] || record.fields[mine.name] === linked.fields[g.name];
  });
}

// -- the record sheet ------------------------------------------------------------------
// Every record opens here: the title large and first, as a note's is, and
// then each field with the widget its kind has. It saves as you go, as the
// editors do, and a record changed somewhere else since it was opened is
// shown afresh rather than written over.
let editor = null;

// The widget for each field kind. Every kind a datamodel may use is here —
// a test holds the list to the server's — because a kind with no widget is
// a field somebody's Quill cannot show. The plain ones are an <input> of
// the type named; the rest are drawn below by name.
export const WIDGET = {
  string: "text",
  text: "textarea",
  markdown: "textarea",
  bool: "switch",
  int: "number",
  decimal: "number",
  date: "date",
  datetime: "datetime-local",
  enum: "segments",
  email: "email",
  phone: "tel",
  url: "url",
  link: "select",
  json: "textarea",
};
const LONG = new Set(Object.keys(WIDGET).filter((kind) => WIDGET[kind] === "textarea"));

// A moment as a datetime-local box shows it. A wall-clock time — no zone —
// is shown as it was typed; one with a zone, in the reader's own time.
function localMoment(iso) {
  const text = String(iso || "");
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?$/.test(text)) return text.slice(0, 16);
  const ms = Date.parse(text);
  if (Number.isNaN(ms)) return "";
  return localMinute(new Date(ms));
}

export function widget(f, value, links, own = null) {
  const drawn = own && own.widget ? own.widget(f, value) : null;
  if (drawn) return drawn;
  const data = `data-field="${esc(f.name)}"`;
  const label = `aria-label="${esc(f.label)}"`;
  if (f.stamp) return `<span class="value" ${data} data-readonly>${esc(spoken(f, value) || "—")}</span>`;
  if (f.secret) return secretWidget(f, value);
  switch (WIDGET[f.kind]) {
    case "switch":
      return `<input type="checkbox" class="switch" ${data} ${label}${value ? " checked" : ""}>`;
    case "select": {
      const options = Object.entries(links[f.name] || {});
      return `<select ${data} ${label}>${f.required ? "" : `<option value="">None</option>`}` +
        options.map(([id, text]) => `<option value="${esc(id)}"${id === value ? " selected" : ""}>${esc(text)}</option>`).join("") +
        `</select>`;
    }
    case "datetime-local":
      return `<input type="datetime-local" ${data} ${label} value="${esc(localMoment(value))}">`;
    default: {
      const step = f.kind === "decimal" ? ' step="any"' : "";
      return `<input type="${WIDGET[f.kind] || "text"}"${step} ${data} ${label} value="${esc(value ?? "")}"` +
        ` placeholder="${f.required ? "" : "optional"}">`;
    }
  }
}

// A field for somebody who may only read it: what it holds, said, where the
// widget would be. A switch says yes or no, since saying nothing looks like a gap.
function sayWidget(f, value, links) {
  const text = f.kind === "bool" ? (value ? "Yes" : "No") : spoken(f, value, links);
  return `<span class="value" data-field="${esc(f.name)}" data-readonly>${esc(text || "—")}</span>`;
}

// An enum is a row of buttons, one lit: the lane control a task always had.
export const segments = (f, value) =>
  `<div class="segments" role="radiogroup" aria-label="${esc(f.label)}" data-field="${esc(f.name)}">` +
  lanesOf(f).map(([v, text]) => `<button type="button" role="radio" data-value="${esc(v)}"` +
    `${v === value ? ' class="active" aria-checked="true"' : ' aria-checked="false"'}>${esc(text)}</button>`).join("") +
  `</div>`;

/** What a widget holds now, as the record would store it. */
export function read(f, el) {
  switch (f.kind) {
    case "bool": return el.checked;
    case "enum": {
      const on = el.querySelector("button.active");
      return on ? on.dataset.value : null;
    }
    case "int": return el.value === "" ? null : Math.trunc(Number(el.value));
    case "decimal": return el.value === "" ? null : el.value;
    // The time on the wall, as typed, or a whole day from a date box.
    case "datetime": return el.value || null;
    case "json": {
      if (!el.value.trim()) return null;
      return JSON.parse(el.value);   // a SyntaxError is the caller's to show
    }
    case "string": case "text": case "markdown": return el.value;
    default: return el.value === "" ? null : el.value;
  }
}

// Whether two values are the same, as the server would store them: it
// writes decimals back as it likes and datetimes to the second.
function same(f, a, b) {
  if (a === b) return true;
  if ((a ?? "") === "" && (b ?? "") === "") return true;
  if (f.kind === "decimal") return a != null && b != null && Number(a) === Number(b);
  if (f.kind === "datetime") {
    if (!a || !b || String(a).length === 10 || String(b).length === 10) return String(a || "") === String(b || "");
    return Math.floor(Date.parse(a) / 60000) === Math.floor(Date.parse(b) / 60000);
  }
  return JSON.stringify(a) === JSON.stringify(b);
}

// -- a record's history ------------------------------------------------------------
// One line of it in words: "you changed phone and notes", "bram made it",
// "the tasks Quill moved it". Never a value: the record says what they are.
// The same words as quill/screens.py's history_said.
export function historySaid(line, model, me = "") {
  let who = String(line.by || "somebody");
  const kind = String(line.by_kind || "person");
  if (kind === "person") who = me && who === me ? "you" : who;
  else if (kind === "quill" || kind === "dataset") who = `the ${who} Quill`;
  else if (kind === "assistant") who = `an assistant, as ${who}`;
  const labels = Object.fromEntries((model.fields || []).map((f) => [f.name, f.label || f.name]));
  const names = (line.fields || []).map((n) => labels[n] || n);
  const action = String(line.action || "changed");
  let what;
  if (action === "created") what = "made it";
  else if (action === "deleted") what = "deleted it";
  else if (action === "expired") what = "let it expire";
  else if (action === "moved" && !names.length) what = "moved it";
  else if (names.length) {
    const joined = names.length === 1 ? names[0] : names.slice(0, -1).join(", ") + " and " + names[names.length - 1];
    what = `changed ${joined.toLowerCase()}`;
  } else what = "changed it";
  return `${who} ${what}`;
}

// Under the fields: who did what to this record, newest first, as the
// server keeps it for the life of the record. Nothing to type into.
async function drawHistory(slot, model, id) {
  if (!slot) return;
  let lines;
  try { lines = await api("GET", recordsUrl(model.id, id, "/history")); }
  catch { return; }
  if (!Array.isArray(lines) || !lines.length || !slot.isConnected) return;
  slot.innerHTML = `<p class="group-label">History</p><div class="group history">${lines.slice(0, 12).map((l) =>
    `<div class="row"><span class="main"><span class="title">${esc(historySaid(l, model, session.user))}</span>` +
    `<span class="meta"><span class="date">${esc(formatDate(seconds(l.at) || Date.now() / 1000, { long: true }))}</span></span></span></div>`).join("")}</div>`;
}

// A record that is a photo or a video (a file, opened from a gallery or a
// list) shows it above its fields: the picture, or the video playing, by a
// link that needs no token, since a <video> cannot send one. Nothing is
// shown when the server will not serve its bytes.
const previewable = (record) => /^(image|video)\//.test(String(record.fields.mime || ""));

async function showPreview(slot, model, record) {
  let made;
  try { made = await api("POST", recordsUrl(model.id, record.id, "/media")); }
  catch { slot.remove(); return; }
  if (!slot.isConnected) return;
  const name = String(record.fields.name || "");
  const video = String(record.fields.mime).startsWith("video/");
  slot.innerHTML = video
    ? `<video controls playsinline preload="metadata" src="${esc(made.url)}"></video>`
    : `<img alt="${esc(name)}" src="${esc(made.url)}">`;
  slot.removeAttribute("aria-busy");
  const media = slot.firstElementChild;
  media.addEventListener("error", () => slot.remove());
  if (!video) {
    // Tap the picture and it fills the screen; tap again and it is back.
    media.addEventListener("click", () => {
      const box = document.createElement("div");
      box.className = "lightbox";
      box.innerHTML = `<img src="${esc(made.url)}" alt="${esc(name)}">`;
      box.addEventListener("click", () => box.remove());
      document.body.appendChild(box);
    });
  }
}

export async function renderRecordSheet(at, modelId, id, arg) {
  const { quill, screen } = at;
  // An editor's own records open on its page, not on the sheet — beside
  // the list on a computer, whose title carries the gear as the list's does.
  if (WRITES_WORDS.has(screen.kit) && modelId === screen.model) setScreenSettings(gearFor(at));
  if (screen.kit === "editor" && modelId === screen.model) return renderEditorPage(at, id, arg);
  if (screen.kit === "sheet" && modelId === screen.model) return renderCellsPage(at, id, arg);
  if (screen.kit === "document" && modelId === screen.model) return renderDocsPage(at, id, arg);
  // A grid's own records are files: shown, sent and saved on a page of the
  // grid's rather than as a sheet of fields.
  if (screen.kit === "grid" && modelId === screen.model) return renderGridItem(at, id);
  const model = quill.models[modelId];
  let record;
  try { record = await api("GET", recordsUrl(model.id, id)); }
  catch (err) {
    if (err.status !== 404) throw err;
    toast(`That ${model.label.toLowerCase()} is gone`);
    replace(at.base);
    return renderRoute();
  }
  // A data screen is over every datamodel it has: each is its own.
  const onScreen = model.id === screen.model || screen.kit === "data";
  const title = titleField(at, model);
  const wanted = onScreen && screen.fields && screen.fields.length ? new Set([title, ...screen.fields]) : null;
  // What the screen's `made_as` sets is how the space was made, not a thing to change.
  const setBy = new Set(onScreen ? [] : Object.values(screen.made_as || {}).flatMap((f) => Object.keys(f)));
  // A link whose datamodel is not here — not yours to read, so the server
  // left it out — is left off too, rather than drawn as a picker of nothing.
  // Where a project's secrets are kept (a list's `vault`) is nobody's to type:
  // kit_projects.js writes it once, and a box for it would only write over that.
  const kept = onScreen && screen.kit === "list" ? screen.vault : null;
  const own = SHEETS[screen.kit] ? SHEETS[screen.kit](at, model) : null;
  // A sheet with settings (a project's): the fields the screen names are its
  // page, with what the kit adds under them. The datamodel's other fields,
  // who can see it, its history and deleting it are its settings, behind the
  // gear, at the same address with /settings on the end.
  const split = !!(own && own.settings && onScreen && wanted);
  const inSettings = split && arg.endsWith("/settings");
  const aside = (f) => split && !wanted.has(f.name);
  const fields = model.fields.filter((f) => f.name !== title && !setBy.has(f.name) &&
    (!wanted || split || wanted.has(f.name)) &&
    f.name !== kept && (f.kind !== "link" || !f.to || quill.models[f.to]));
  // In the order the screen names them, when it does; a split sheet's others after, as the datamodel has them.
  const placed = (f) => (aside(f) ? screen.fields.length : screen.fields.indexOf(f.name));
  if (wanted) fields.sort((a, b) => placed(a) - placed(b));
  const links = await linkTitles(quill, fields.filter((f) => f.kind === "link"), record, model);

  // Back to where it came from: a card to its board, a board to itself.
  const groupField = onScreen && screen.group ? fieldOf(model, screen.group) : null;
  let parent = at.base;
  let backLabel = screen.label;
  if (groupField && record.fields[groupField.name]) {
    parent = `${at.base}/${encodeURIComponent(record.fields[groupField.name])}`;
    backLabel = (links[groupField.name] || {})[record.fields[groupField.name]] ||
      (groupField.kind === "link" ? backLabel : String(record.fields[groupField.name]));
    // A list's second level, when it has one: back to exactly where it was.
    const sub = screen.subgroup ? fieldOf(model, screen.subgroup) : null;
    if (sub && record.fields[sub.name]) {
      parent += `/${encodeURIComponent(record.fields[sub.name])}`;
      if (sub.kind !== "link") backLabel = String(record.fields[sub.name]);
    }
  } else if (!onScreen && model.space && screen.space) {
    // A space drawn by a screen of things in spaces: back to the list of them.
    parent = `${at.base}/spaces`;
    backLabel = `${model.label}s`;
  } else if (!onScreen) {
    parent = `${at.base}/${encodeURIComponent(record.id)}`;
    backLabel = titleOf(model, record);
  }
  // Back to the day it is on, rather than to wherever the screen starts.
  if (own && own.parent && onScreen) parent = own.parent(record) || parent;
  if (own && own.backLabel) backLabel = own.backLabel;
  // Where leaving it goes — deleted, or left as a space — whichever of its two pages that was on.
  const left = parent;
  if (inSettings) { parent = sheetHash(at, model.id, record.id); backLabel = titleOf(model, record, title); }
  // A space is its manager's to change; everybody in it reads the same sheet.
  // And a record of a datamodel you may only read is read: its fields said,
  // not boxes to type in, and nothing to save or delete it with. A kit may
  // have its own reason (`own.looked`): a thing on a subscribed calendar.
  const looked = !mayWrite(model) || (model.space && !record.can_manage) ||
    !!(own && own.looked && await own.looked(record));
  const deletable = !looked && !(model.space && record.scope === "personal") && (!split || inSettings);
  const people = model.space ? await spaceSection(model, record) : "";

  const ed = { model, id, record, title, fields, own, dirty: false, saving: false, pending: false, timer: null };
  editor = ed;
  const hold = {
    stays: (name, a) => name === "r" && a === arg,
    leave: () => leaveSheet(ed),
    flush: () => { if (ed.dirty) { clearTimeout(ed.timer); saveSheet(ed, { keepalive: true }); } },
  };
  ed.hold = hold;
  occupy(hold);

  // Read, an enum is its value said, in the rows with the rest.
  const enums = looked ? [] : fields.filter((f) => f.kind === "enum" && !f.stamp);
  const long = fields.filter((f) => LONG.has(f.kind) && !f.stamp);
  const short = fields.filter((f) => !enums.includes(f) && !long.includes(f));
  const longArea = (f) => `<p class="group-label">${esc(f.label)}</p>` +
    `<textarea class="long" data-field="${esc(f.name)}" rows="3" aria-label="${esc(f.label)}"${looked ? " readonly" : ""}>${esc(f.kind === "json" && record.fields[f.name] != null ? JSON.stringify(record.fields[f.name], null, 2) : record.fields[f.name] ?? "")}</textarea>`;
  // The enums as segments, the short fields as rows, the long ones as boxes: of the page, or of its settings.
  const drawn = (mine) => {
    const some = enums.filter(mine);
    const rows = short.filter(mine);
    return some.map((f) => (some.length > 1 || inSettings ? `<p class="group-label">${esc(f.label)}</p>` : "") + segments(f, record.fields[f.name])).join("") +
      (rows.length ? `<div class="group fields">${rows.map((f) =>
        `<label class="row field kind-${esc(f.kind)}"><span class="main">${esc(f.label)}</span>${
          looked && !f.secret ? sayWidget(f, record.fields[f.name], links[f.name]) : widget(f, record.fields[f.name], links, own)}</label>`).join("")}</div>` : "") +
      more.filter(mine).map(longArea).join("");
  };
  // One long text is the body, as a task's notes were: no label, the rest
  // of the page to grow into. The board's own body if it names one, else
  // the first Markdown, else the first text; any other gets a heading.
  const body = long.find((f) => onScreen && f.name === screen.body)
    || long.find((f) => f.kind === "markdown" && !aside(f)) || long.find((f) => f.kind === "text" && !aside(f));
  const more = long.filter((f) => f !== body);
  const hint = body && onScreen && body.name === screen.body && screen.kit === "board"
    ? ", and subtasks as “- [ ]” lines…" : "…";
  const expires = timeLeft(record.expires_at);
  mount(nav({
    back: parent, backLabel, title: titleOf(model, record, title),
    right: (looked ? "" : `<button class="done strong" hidden>Done</button>`) +
      (split && !inSettings ? `<a class="button sheet-gear" href="${sheetHash(at, model.id, record.id)}/settings" aria-label="Settings" title="Settings">${pixelIcon("settings")}</a>` : "") +
      (deletable ? `<button class="delete" aria-label="Delete ${esc(model.label.toLowerCase())}">${icons.trash}</button>` : ""),
  }) + `
    <main class="${split ? `has-settings${inSettings ? " in-settings" : ""}` : ""}">
      ${previewable(record) ? `<figure class="sheet-preview" aria-busy="true"></figure>` : ""}
      <div class="editor record${looked ? " read-only" : ""}${own && own.snug ? " snug" : ""}">
        <input class="title" data-field="${esc(title)}" placeholder="${esc(fieldOf(model, title).label)}" value="${esc(record.fields[title] ?? "")}" autocapitalize="sentences" enterkeyhint="next"${looked ? " readonly" : ""}>
        <p class="stamp"><span class="when">${esc(formatDate(seconds(record.updated_at) || Date.now() / 1000, { long: true }))}</span>${
          expires ? `<span class="expires"> · ${esc(expires)}</span>` : ""}<span class="status"></span></p>
        ${split ? `<div class="sheet-aside"><h1 class="sheet-settings">Settings</h1>${drawn(aside)}</div>` : ""}
        ${drawn((f) => !aside(f))}
        ${body ? `<textarea class="body" data-field="${esc(body.name)}" aria-label="${esc(body.label)}" placeholder="${esc(looked ? "" : body.label + hint)}" rows="1"${looked ? " readonly" : ""}>${esc(
          body.kind === "json" && record.fields[body.name] != null ? JSON.stringify(record.fields[body.name], null, 2) : record.fields[body.name] ?? "")}</textarea>` : ""}
      </div>
      ${people}
      ${screen.kit === "data" ? "" : sheetSection(model.id, record)}
      <div class="own-slot"></div>
      <div class="history-slot"></div>
    </main>`);
  wireShell();
  app.querySelector(".nav").classList.add("lined");
  drawHistory(app.querySelector(".history-slot"), model, id);
  const preview = app.querySelector(".sheet-preview");
  if (preview) showPreview(preview, model, record);
  // What the kit adds under the fields, when it does: what links here, a
  // snapshot's attestations. Filled as it arrives; a failure leaves it empty.
  // A section that writes the record itself — where a project's secrets are
  // kept, once — hands back what it became, so the sheet saves over that.
  if (own && own.section) {
    own.section(app.querySelector(".own-slot"), record, (changed) => { if (editor === ed) ed.record = changed; }).catch(() => {});
  }
  // A secret is still a password box with its eye, only not one to type in.
  if (looked) for (const el of app.querySelectorAll(".editor input")) el.readOnly = true;
  if (own && own.wire && !looked) own.wire(app.querySelector(".editor"));
  if (model.space) wireSpace(app, model, record, { left });

  const box = app.querySelector(".editor");
  const titleEl = app.querySelector(".editor .title");
  const bodyEl = app.querySelector(".editor .body");
  const done = app.querySelector(".nav .done");
  const del = app.querySelector(".nav .delete");
  ed.statusEl = app.querySelector(".stamp .status");
  ed.doneEl = done;
  ed.box = box;

  const areas = [...box.querySelectorAll("textarea")];
  const grow = ed.grow = () => { for (const area of areas) fitArea(area); };
  grow();
  addEventListener("resize", grow);
  wireSecretWidgets(box);
  // An action runs on the record as saved, so what is being typed is saved
  // first; and afterwards the sheet is drawn again, with what it changed.
  wireSheetSection(app, {
    record: id,
    here: at,
    before: () => settle(ed),
    after: () => again(ed),
  });
  // Nothing to save: the rest of this is the writing.
  if (looked) return;

  // Typing waits for a pause; a choice — a lane, a tick, a date — is a
  // decision already made, and is saved the moment it is.
  const changed = (now = false) => {
    ed.dirty = true;
    setStatus(ed, "");
    clearTimeout(ed.timer);
    if (now) saveSheet(ed);
    else ed.timer = setTimeout(() => saveSheet(ed), SAVE_DELAY);
  };
  for (const el of box.querySelectorAll("input[data-field], textarea[data-field], select[data-field]")) {
    const typed = el.tagName === "TEXTAREA" || ["text", "email", "tel", "url", "number", "password"].includes(el.type);
    if (typed) el.addEventListener("input", () => { if (el.tagName === "TEXTAREA") grow(); changed(); });
    else el.addEventListener("change", () => changed(true));
  }
  for (const group of box.querySelectorAll(".segments")) {
    for (const button of group.querySelectorAll("button")) {
      button.addEventListener("click", () => {
        if (button.classList.contains("active")) return;
        for (const other of group.querySelectorAll("button")) {
          const on = other === button;
          other.classList.toggle("active", on);
          other.setAttribute("aria-checked", String(on));
        }
        changed(true);
      });
    }
  }
  titleEl.addEventListener("keydown", (event) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    if (bodyEl) { bodyEl.focus(); bodyEl.setSelectionRange(0, 0); } else titleEl.blur();
  });
  box.addEventListener("click", (event) => {
    if (event.target === box && bodyEl) { bodyEl.focus(); bodyEl.setSelectionRange(bodyEl.value.length, bodyEl.value.length); }
  });
  // While something is being typed, the bar's corner is the way to stop.
  const typing = (el) => el && (el.tagName === "TEXTAREA" || el === titleEl ||
    (el.tagName === "INPUT" && ["text", "email", "tel", "url", "number", "password"].includes(el.type)));
  box.addEventListener("focusin", (event) => {
    if (typing(event.target)) { done.hidden = false; litDone(ed); if (del) del.hidden = true; }
  });
  box.addEventListener("focusout", () => {
    setTimeout(() => {
      if (!typing(document.activeElement)) { done.hidden = true; if (del) del.hidden = false; }
    }, 0);
    if (ed.dirty) { clearTimeout(ed.timer); saveSheet(ed); }
  });
  done.addEventListener("click", () => document.activeElement && document.activeElement.blur());
  wireSaveKey(ed, box, saveSheet);

  if (del) del.addEventListener("click", async () => {
    // What goes with it, said before rather than found out after.
    const along = Object.values(quill.models).filter((m) => m.fields.some((f) =>
      f.kind === "link" && f.to === model.id && f.on_delete === "cascade"));
    const warning = along.length
      ? `\n\nEvery ${along.map((m) => m.label.toLowerCase()).join(" and ")} on it goes with it.` : "";
    if (!await ask(`Delete “${titleOf(model, ed.record, title)}”?${warning}`)) return;
    try {
      clearTimeout(ed.timer);
      ed.dirty = false;
      await api("DELETE", recordsUrl(model.id, id));
      vacate(hold);
      if (editor === ed) editor = null;
      // From its settings the way back is the page of what is gone: to the list instead.
      if (inSettings) { replace(left); renderRoute(); }
      else if (onScreen) back(parent);
      else { replace(at.base); renderRoute(); }
    } catch (err) { toast(err.message); }
  });
}

/** The fields whose widgets say something other than the record does. */
function changes(ed) {
  const out = {};
  for (const f of [fieldOf(ed.model, ed.title), ...ed.fields]) {
    if (!f || f.stamp) continue;
    const el = ed.box.querySelector(`[data-field="${CSS.escape(f.name)}"]`);
    if (!el) continue;
    let value = read(f, el);
    // A record with no title keeps the one it had.
    if (f.name === ed.title && !String(value || "").trim()) continue;
    if (f.kind === "string" && !f.secret && typeof value === "string") value = value.trim();
    if (!same(f, value, ed.record.fields[f.name])) out[f.name] = value;
  }
  if (ed.own && ed.own.adjust && Object.keys(out).length) {
    const { out: adjusted, redraw } = ed.own.adjust(out, ed.record);
    ed.redraw = redraw;
    return adjusted;
  }
  return out;
}

async function saveSheet(ed, { keepalive = false } = {}) {
  if (!ed.dirty) return;
  if (ed.saving) { ed.pending = true; return; }
  ed.dirty = false;
  let fields;
  try { fields = changes(ed); }
  catch {
    setStatus(ed, "Not saved: that is not JSON", true);
    return;
  }
  if (!Object.keys(fields).length) { setStatus(ed, "Saved"); return; }
  ed.saving = true;
  setStatus(ed, "Saving…");
  try {
    ed.record = await api("PATCH", recordsUrl(ed.model.id, ed.id), { fields, rev: ed.record.rev }, { keepalive });
    if (editor === ed) {
      const center = app.querySelector(".nav .center .text");
      if (center) center.textContent = titleOf(ed.model, ed.record, ed.title);
      // What the server sets itself — the moment a task was finished — has
      // moved with what was just saved.
      for (const el of ed.box.querySelectorAll("[data-readonly]")) {
        const f = fieldOf(ed.model, el.dataset.field);
        el.textContent = spoken(f, ed.record.fields[f.name]) || "—";
      }
    }
    setStatus(ed, "Saved");
    if (ed.redraw && editor === ed) {
      // What was saved moved another field with it — a whole day that is a
      // date now, an end that kept the length — so the sheet is drawn again.
      ed.redraw = false;
      ed.dirty = false;
      ed.pending = false;
      vacate(ed.hold);
      editor = null;
      removeEventListener("resize", ed.grow);
      renderRoute();
    }
  } catch (err) {
    if (err.status === 409 && editor === ed) {
      // Somebody — another window, the terminal — got there first. Their
      // version is shown; what was typed here since the last save is not
      // kept, because two versions of one field is not something a sheet
      // can put in front of you honestly.
      toast("This changed somewhere else, so here it is as it is now");
      ed.dirty = false;
      ed.saving = false;
      ed.pending = false;
      vacate(ed.hold);
      editor = null;
      removeEventListener("resize", ed.grow);
      renderRoute();
      return;
    }
    ed.dirty = true;
    setStatus(ed, "Not saved", true);
    if (err.status !== 401) toast(err.message);
  } finally {
    ed.saving = false;
    if (ed.pending) { ed.pending = false; ed.dirty = true; saveSheet(ed); }
  }
}

/** Save what is waiting to be, and wait for it. */
async function settle(ed) {
  clearTimeout(ed.timer);
  if (ed.dirty) await saveSheet(ed);
  while (ed.saving) await new Promise((r) => setTimeout(r, 50));
}

/** The sheet drawn again, as it is on the server now. */
async function again(ed) {
  if (editor !== ed) return;
  await leaveSheet(ed);
  vacate(ed.hold);
  await renderRoute();
}

async function leaveSheet(ed) {
  if (editor === ed) editor = null;
  clearTimeout(ed.timer);
  removeEventListener("resize", ed.grow);
  if (ed.dirty) await saveSheet(ed);
  while (ed.saving) await new Promise((r) => setTimeout(r, 50));
}
