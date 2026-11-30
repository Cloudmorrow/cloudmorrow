"""Pydantic wire models."""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, Field

from cloudmorrow.dotenv import DEFAULT_ENVIRONMENT, DEFAULT_VAULT


class UserOut(BaseModel):
    username: str
    display_name: str = ""
    # 'administrator', 'user' or 'dashboard_displayer'; is_admin says the same
    # thing about the first of those, and is what the older clients read.
    role: str = "user"
    # 'human', 'agent' or 'systems_user'.
    user_type: str = "human"
    is_admin: bool = False
    is_active: bool = True
    system_uid: int | None = None
    created_at: str = ""
    # The apps this person marked favorites, by tab name, in order.
    favorites: list[str] = []
    # How their spelling is checked: {check, language, words}.
    spelling: dict = {}
    # Their profile photo's stamp, or '' for none: the picture is at
    # /api/people/<username>/photo?v=<stamp>.
    photo: str = ""


class Favorites(BaseModel):
    """The apps a person marks favorites, by tab name, in the order marked."""

    favorites: list[str] = Field(default_factory=list, max_length=50)


class Spelling(BaseModel):
    """How a person's spelling is checked, in the web app's editors: whether
    Cloudmorrow checks it (the browser's own checker is off either way),
    the language a document or note is checked in unless a part of it says
    otherwise, and the words they added to their dictionary."""

    check: bool = False
    language: str = Field(default="", max_length=8)
    words: list[str] = Field(default_factory=list, max_length=2000)


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: dt.datetime
    user: UserOut


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)


class UserCreate(BaseModel):
    username: str
    password: str = Field(min_length=8)
    display_name: str = ""
    # The role decides it when it is given; is_admin is still honoured for
    # the clients that were written before roles existed.
    role: str | None = None
    user_type: str = "human"
    is_admin: bool = False


class UserUpdate(BaseModel):
    display_name: str | None = None
    password: str | None = Field(default=None, min_length=8)
    role: str | None = None
    user_type: str | None = None
    is_admin: bool | None = None
    is_active: bool | None = None
    system_uid: int | None = None


class FeatureOut(BaseModel):
    """One switchable area of the server."""

    key: str
    label: str
    description: str = ""
    enabled: bool = True
    # The kinds of data this app reads and writes: keys from /api/types.
    types: list[str] = Field(default_factory=list)
    # The administrator who last switched it, and when. Empty while nobody has.
    changed_by: str = ""
    updated_at: str = ""


class TypeFieldOut(BaseModel):
    name: str
    kind: str
    description: str = ""
    ref: str | None = None


class TypeOut(BaseModel):
    """One kind of data there is, and who reaches it."""

    key: str
    label: str
    description: str = ""
    provided_by: str
    foundation: bool = False
    scopes: list[str] = Field(default_factory=list)
    fields: list[TypeFieldOut] = Field(default_factory=list)
    sealed: list[str] = Field(default_factory=list)
    assistant: bool = False
    used_by: list[str] = Field(default_factory=list)


class MyFeatureOut(BaseModel):
    """One feature, as the person signed in may switch it.

    No `changed_by`: who threw the server's switch is the administrator's
    business, and what is listed here is only what this account can decide.
    """

    key: str
    label: str
    description: str = ""
    enabled: bool = True


class FeatureUpdate(BaseModel):
    enabled: bool


class NoteWrite(BaseModel):
    content: str
    # Revision the client last saw; omit to force-write.
    rev: str | None = None


class NoteCreate(BaseModel):
    path: str
    content: str = ""


class NoteMove(BaseModel):
    src: str
    dest: str


class NoteOut(BaseModel):
    path: str
    content: str
    rev: str
    size: int
    modified: float


class ImageOut(BaseModel):
    name: str
    # What a note writes to show it: `img/<name>`.
    path: str
    size: int
    content_type: str


class SecretOut(BaseModel):
    key: str
    environment: str
    vault: str = DEFAULT_VAULT
    # Filled in only when the caller asked to reveal it.
    value: str | None = None
    length: int = 0
    # Keyed digest: enough to tell two values apart, never enough to guess one.
    fingerprint: str = ""
    created_at: str = ""
    updated_at: str = ""


class SecretWrite(BaseModel):
    value: str
    environment: str = DEFAULT_ENVIRONMENT


class SecretImport(BaseModel):
    entries: dict[str, str] = Field(default_factory=dict)
    # A .env file as it is, read here instead: what the web app sends up.
    text: str | None = None
    environment: str = DEFAULT_ENVIRONMENT
    # Delete keys the import does not mention, so the environment matches it exactly.
    prune: bool = False
    # Off keeps values that already exist, filling in only what is missing.
    overwrite: bool = True
    # Report what would happen and write nothing.
    dry_run: bool = False


class SecretImportOut(BaseModel):
    environment: str
    added: list[str] = Field(default_factory=list)
    updated: list[str] = Field(default_factory=list)
    unchanged: list[str] = Field(default_factory=list)
    skipped: list[str] = Field(default_factory=list)
    removed: list[str] = Field(default_factory=list)
    dry_run: bool = False


class EnvironmentOut(BaseModel):
    environment: str
    secrets: int = 0
    updated_at: str = ""


class EnvironmentRename(BaseModel):
    to: str


class VaultOut(BaseModel):
    vault: str
    secrets: int = 0
    environments: int = 0
    updated_at: str = ""


class EnrollTokenRequest(BaseModel):
    label: str = ""
    ttl_minutes: int = Field(default=60, ge=1, le=60 * 24)


class EnrollTokenResponse(BaseModel):
    enrollment_token: str
    expires_at: str


class EnrollRequest(BaseModel):
    enrollment_token: str
    name: str
    hostname: str = ""
    platform: str = ""
    version: str = ""
    capabilities: list[str] = Field(default_factory=list)


class EnrollSelfRequest(BaseModel):
    name: str
    hostname: str = ""
    platform: str = ""
    version: str = ""
    capabilities: list[str] = Field(default_factory=list)


class EnrollResponse(BaseModel):
    agent_id: int
    name: str
    agent_token: str


class AgentOut(BaseModel):
    id: int
    name: str
    hostname: str = ""
    platform: str = ""
    version: str = ""
    capabilities: list[str] = Field(default_factory=list)
    last_seen: str | None = None
    enrolled_at: str = ""
    online: bool = False


class HeartbeatRequest(BaseModel):
    hostname: str = ""
    platform: str = ""
    version: str = ""
    # Re-reported every time, so a machine that grows a capability since
    # enrolment says so without enrolling again.
    capabilities: list[str] = Field(default_factory=list)


class HeartbeatResponse(BaseModel):
    agent_id: int
    queued_jobs: int
    poll_seconds: int = 30
    # Always empty. Agents served machine shares once, and one from then
    # reads this list as what to serve: empty, it stops.
    shares: list[dict] = Field(default_factory=list)


class JobCreate(BaseModel):
    type: str
    payload: dict = Field(default_factory=dict)


class JobResult(BaseModel):
    status: str = Field(pattern="^(done|failed)$")
    result: dict = Field(default_factory=dict)


class JobOut(BaseModel):
    id: int
    agent_id: int
    type: str
    payload: dict = Field(default_factory=dict)
    status: str
    result: dict | None = None
    created_at: str = ""
    started_at: str | None = None
    finished_at: str | None = None


class SetupRequest(BaseModel):
    """The first visit to a server with nobody on it: a name and an administrator."""

    name: str = Field(min_length=1, max_length=64)
    username: str
    password: str = Field(min_length=8)
    # The standard quills to have, by id. Left out, the server's own boot
    # work installs the catalog's foundation quills: Files, Calendar, Notes
    # and Tasks.
    quills: list[str] | None = None


class SetupOut(BaseModel):
    name: str
    username: str
    # Said when a chosen quill could not be installed; empty otherwise.
    note: str = ""


class ServerReleaseOut(BaseModel):
    """One release the server could move onto, as the Server page lists it."""

    tag: str
    version: str
    date: str = ""
    notes: str = ""
    changes: list[str] = []


class ServerUpdatesOut(BaseModel):
    """Whether a newer release is out than the one this server runs, and which."""

    running_version: str = ""
    running_commit: str = ""
    latest_version: str = ""
    available: bool = False
    # Newest first: everything from after the running release to the latest.
    releases: list[ServerReleaseOut] = []
    checked_at: str = ""
    # Why the server could not look — no checkout, no network — else "".
    error: str = ""


class ServerSettingsOut(BaseModel):
    """What the server has been told about itself."""

    name: str
    # Where the front page's weather is for; empty for no weather.
    weather_place: str = ""


class ServerSettingsUpdate(BaseModel):
    """What to change; a field left out is left alone."""

    name: str | None = Field(default=None, min_length=1, max_length=64)
    weather_place: str | None = Field(default=None, max_length=120)


class ServerUpdateRequest(BaseModel):
    """What `cloudmorrow update server` asks the server to deploy."""

    branch: str | None = None
    force: bool = False
    # Off leaves the new code on disk and the old code running, which is what
    # you want when you would rather pick the moment yourself.
    restart: bool = True


class ServerUpdateOut(BaseModel):
    source: str
    branch: str
    old_commit: str
    new_commit: str
    # The release either end, from the tags. "" when nothing is tagged yet, and
    # then the commit is the only name the deploy has.
    old_version: str = ""
    new_version: str = ""
    commit_subject: str = ""
    changed_files: int = 0
    changed: bool = False
    # Commits the checkout had that its remote does not, thrown away to deploy.
    # Nought on an ordinary deploy; a force-push or a rollback makes it more.
    discarded: int = 0
    reinstalled: bool = False
    published_wheel: str = ""
    # Commands the reinstall brought to the venv but could not put on the
    # server's PATH: `cm`, on a server from before it was there, since the
    # service user may not write /usr/local/bin. Root's to finish.
    commands_unlinked: list[str] = []
    # Whether the server is on its way down to come back on the new code, and
    # if it is not, why not.
    restarting: bool = False
    restart_blocked: str = ""


class ShareMemberOut(BaseModel):
    # "user", "circle" or "everyone".
    kind: str
    # A username, a circle's id, or "*".
    who: str
    # "write" or "read".
    access: str
    # What to call them: a display name, a circle's name, "Everybody".
    label: str = ""
    added_by: str = ""


class ShareOut(BaseModel):
    name: str
    # "drive" for the caller's own My Files, "server" for a share.
    kind: str = "server"
    # Whoever made it, and decides who has it.
    owner: str = ""
    # The directory on the server. Said to whoever manages the share, and
    # "" to everybody else: where it is on the server is not theirs to know.
    path: str = ""
    # In the server's Shares folder, and so deletable with the share. False
    # for a directory an administrator pointed it at.
    managed: bool = True
    # Always true: a share is on the server.
    online: bool = True
    description: str = ""
    # Where to point a WebDAV client: `<public_url>/dav/<name>/`.
    url: str
    # What the caller may do in it: "write" or "read".
    access: str = "write"
    # Whether the caller decides about it: who has it, where it is, whether
    # it stays. Its owner.
    can_manage: bool = False
    # Who it is shared with, besides its owner.
    members: list[ShareMemberOut] = Field(default_factory=list)
    # What is wrong with its directory now — permissions the server cannot
    # use, a folder that went. Only for whoever manages it.
    warnings: list[str] = Field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""


class ShareMemberIn(BaseModel):
    # "user", "circle" or "everyone" (administrators only).
    kind: str
    # A username or a circle (its id or its name); nothing for everyone.
    who: str = ""
    # "write" (the default) or "read".
    access: str = "write"


class ShareCreate(BaseModel):
    name: str
    # Administrators only: a directory elsewhere on the server to share.
    # Left out, the share is the folder of its name in the Shares folder.
    path: str | None = None
    description: str = ""
    # Who to share it with from the start.
    members: list[ShareMemberIn] = Field(default_factory=list)


class ShareChange(BaseModel):
    description: str | None = None
    # Administrators only. "" puts it back in its own folder in Shares.
    path: str | None = None


class SharePathCheck(BaseModel):
    """Whether a directory on the server could be shared, before it is."""

    path: str
    ok: bool
    # Reasons it cannot be.
    errors: list[str] = Field(default_factory=list)
    # Things to fix for it to work as expected.
    warnings: list[str] = Field(default_factory=list)


class ShareCandidatesOut(BaseModel):
    """Who a share could be shared with."""

    people: list[dict] = Field(default_factory=list)
    circles: list[dict] = Field(default_factory=list)
    # Whether the caller may share with everybody: administrators.
    everyone: bool = False
    # Where a new share's folder goes, for a dialog to show.
    directory: str = ""


class ShareFoldersOut(BaseModel):
    """An admin's Shares directory on the server, and what is in it unshared."""

    directory: str
    # Folders in it that no share is made of yet, by name.
    folders: list[str]


class ConfigFileIn(BaseModel):
    """One file in a bundle, as a machine sends it."""

    path: str
    content: str
    sha256: str = ""
    mode: int = 0o644


class ConfigFileOut(ConfigFileIn):
    pass


class ConfigFileMeta(BaseModel):
    path: str
    sha256: str
    mode: int = 0o644


class BundleOut(BaseModel):
    """The manifest: enough to tell whether you are behind, without the bytes."""

    bundle: str
    revision: int = 0
    origin: str = ""
    claimed_by: str = ""
    claimed_at: str = ""
    updated_at: str = ""
    files: list[ConfigFileMeta] = Field(default_factory=list)


class BundleFilesOut(BaseModel):
    bundle: str
    revision: int
    origin: str = ""
    files: list[ConfigFileOut] = Field(default_factory=list)


class BundlePush(BaseModel):
    """A machine's whole copy of a bundle, and what it thinks it is based on."""

    files: list[ConfigFileIn] = Field(default_factory=list)
    # The revision this machine last had. null claims an unclaimed bundle —
    # true for exactly one machine, the first one to tick the box.
    base_revision: int | None = None


class BundleStatusOut(BundleOut):
    """The bundle, plus which machines are keeping it."""

    machines: list[str] = Field(default_factory=list)


class NotificationOut(BaseModel):
    id: int
    kind: str = "info"
    machine: str = ""
    title: str
    body: str = ""
    created_at: str = ""
    read_at: str | None = None
    unread: bool = True
    # Where it opens: a Quill's screen (`#/q/…`), or '' for none.
    url: str = ""


class NotificationCreate(BaseModel):
    title: str
    kind: str = "info"
    body: str = ""


class NotificationsRead(BaseModel):
    """Which to mark read. Omit the ids to mark the lot."""

    ids: list[int] | None = None


class NotificationsReadOut(BaseModel):
    marked: int
    unread: int


# -- backups (backups.py) ----------------------------------------------------------
class BackupSettingsOut(BaseModel):
    """Where backups go and when. The secret key is never sent back; `has_secret` says one is kept."""

    endpoint: str = ""
    bucket: str = ""
    region: str = ""
    prefix: str = ""
    access_key: str = ""
    has_secret: bool = False
    time: str = "03:00"
    keep_days: int = 30
    parts: list[str] = []
    seal_key: bool = False
    enabled: bool = False
    configured: bool = False


class BackupSettingsUpdate(BaseModel):
    """What to change; a field left out is left alone. A blank secret keeps the old one."""

    endpoint: str | None = Field(default=None, max_length=300)
    bucket: str | None = Field(default=None, max_length=63)
    region: str | None = Field(default=None, max_length=40)
    prefix: str | None = Field(default=None, max_length=200)
    access_key: str | None = Field(default=None, max_length=200)
    secret_key: str | None = Field(default=None, max_length=400)
    time: str | None = Field(default=None, max_length=5)
    keep_days: int | None = Field(default=None, ge=1, le=3650)
    parts: list[str] | None = None
    seal_key: bool | None = None
    enabled: bool | None = None


class BackupStatusOut(BaseModel):
    """What is going on, and what last happened."""

    settings: BackupSettingsOut
    # "backup", "restore", or null when nothing runs.
    running: str | None = None
    started_at: str = ""
    by: str = ""
    step: str = ""
    lines: list[str] = []
    last: dict | None = None
    last_restore: dict | None = None
    # What the content store holds: objects, bytes, and when that was counted.
    store: dict | None = None


class BackupRunRequest(BaseModel):
    """Back up now: these parts, or the ones the settings name."""

    parts: list[str] | None = None


class BackupSummaryOut(BaseModel):
    stamp: str
    made_at: str = ""
    cloud: str = ""
    version: str = ""
    # 1: an archive per drive; 2: the content store, with single files to browse and restore.
    format: int = 1
    parts: list[str] = []
    # What the backup is a picture of, and what it added to the bucket.
    size: int = 0
    added: int = 0
    files: int = 0
    took: float = 0
    drives: int = 0
    shares: int = 0
    key_matches: bool = False
    by: str = ""


class BackupRestoreRequest(BaseModel):
    """What to put back from one backup."""

    database: bool = False
    drives: list[str] = []
    shares: list[str] = []
    # Single files or folders: `drives/<name>/<path>`, `shares/<name>/<path>`; a folder ends in a slash.
    paths: list[str] = []
    quills: bool = False
    keys: bool = False
    restart: bool = True
    force: bool = False


class BackupFolderOut(BaseModel):
    name: str
    files: int = 0
    size: int = 0


class BackupFileOut(BaseModel):
    name: str
    size: int = 0
    modified: str = ""


class BackupFilesOut(BaseModel):
    """What a backup holds under one folder of a drive or a share."""

    stamp: str
    where: str
    path: str = ""
    folders: list[BackupFolderOut] = []
    files: list[BackupFileOut] = []


class BackupTestOut(BaseModel):
    ok: bool = True
    backups: int = 0
    where: str = ""
