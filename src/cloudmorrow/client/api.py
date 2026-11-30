"""Async HTTP client for the Cloudmorrow API."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import httpx

from cloudmorrow.client.config import ClientConfig, StoredCredentials
from cloudmorrow.httpcommon import ServerError, from_the_server
from cloudmorrow.httpcommon import detail as _detail

TIMEOUT = httpx.Timeout(10.0, connect=5.0)
# A deploy is a git fetch, a pip install and a wheel build. It is the one call
# that is allowed to take minutes.
DEPLOY_TIMEOUT = httpx.Timeout(600.0, connect=5.0)
# An install fetches the Quill and whatever runtime it needs — ffmpeg is over
# 100 MB — before it answers.
INSTALL_TIMEOUT = httpx.Timeout(600.0, connect=5.0)
# A picture over a slow link.
UPLOAD_TIMEOUT = httpx.Timeout(120.0, connect=5.0)


class ApiError(ServerError):
    """What the client raises: the server's refusal, in its words, or no server at all."""


class AuthError(ApiError):
    """Credentials are missing, wrong or expired."""


class ConflictError(ApiError):
    """The note changed on the server since we last read it."""

    def __init__(self, message: str, *, rev: str = "", content: str = "") -> None:
        super().__init__(message, status_code=409)
        self.rev = rev
        self.content = content


@dataclass(slots=True)
class Session:
    username: str
    access_token: str
    expires_at: str = ""


class CloudmorrowClient:
    """Everything the TUI needs to talk to the server."""

    def __init__(self, config: ClientConfig, token: str | None = None, vault: str | None = None) -> None:
        self.config = config
        self._token = token
        # The vault every secrets call names when it does not name one
        # itself: the CLI sets it from its config, so `cm secret get KEY`
        # works in the vault you chose. The TUI leaves it None and passes
        # `vault=` where it means one — there is no selected vault there.
        self.vault = vault
        ApiError.refuse_insecure(config.api_url, allow_insecure=config.allow_insecure_http)
        self._client = httpx.AsyncClient(
            base_url=config.api_url,
            timeout=TIMEOUT,
            verify=config.verify_tls,
            headers={"User-Agent": "cloudmorrow-tui"},
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    # `async with api:` closes the connection pool however the block ends.
    async def __aenter__(self) -> CloudmorrowClient:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.aclose()

    @property
    def token(self) -> str | None:
        return self._token

    def _headers(self, vault: str | None = None) -> dict[str, str]:
        headers = {"Authorization": f"Bearer {self._token}"} if self._token else {}
        scope = vault or self.vault
        if scope:
            headers["X-Cloudmorrow-Vault"] = scope
        return headers

    async def _request(
        self,
        method: str,
        url: str,
        *,
        vault: str | None = None,
        headers_extra: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> httpx.Response:
        """One call. *vault* names the vault for this call alone."""
        headers = {**self._headers(vault), **(headers_extra or {})}
        try:
            response = await self._client.request(method, url, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            raise ApiError.unreachable(self.config.api_url, exc) from exc
        if response.status_code == 401:
            # The server's own wording ("invalid username or password",
            # "token expired") is more useful than a generic message.
            raise AuthError(str(_detail(response)), status_code=401)
        if response.status_code == 409:
            detail = _detail(response)
            if isinstance(detail, dict) and detail.get("error") == "conflict":
                raise ConflictError(
                    str(detail.get("message", "conflict")),
                    rev=str(detail.get("rev", "")),
                    content=str(detail.get("content", "")),
                )
            raise ApiError(str(detail), status_code=409, payload=detail)
        if response.status_code in (502, 503, 504) and not from_the_server(response):
            raise ApiError.behind_proxy(self.config.api_url, response.status_code)
        if response.status_code >= 400:
            detail = _detail(response)
            # A Quill's code answers {kind, message}: the words are the message.
            if isinstance(detail, dict) and isinstance(detail.get("message"), str):
                raise ApiError(detail["message"], status_code=response.status_code, payload=detail)
            raise ApiError(str(detail), status_code=response.status_code)
        return response

    # -- auth --------------------------------------------------------------
    async def login(self, username: str, password: str) -> Session:
        response = await self._request("POST", "/api/auth/login", json={"username": username, "password": password})
        data = response.json()
        self._token = data["access_token"]
        return Session(
            username=data["user"]["username"],
            access_token=data["access_token"],
            expires_at=str(data.get("expires_at", "")),
        )

    async def me(self) -> dict:
        return (await self._request("GET", "/api/auth/me")).json()

    async def change_password(self, current: str, new: str) -> None:
        """Set a new password. The server answers 403 when *current* is wrong."""
        await self._request(
            "POST",
            "/api/auth/password",
            json={"current_password": current, "new_password": new},
        )

    async def health(self) -> dict:
        return (await self._request("GET", "/api/health")).json()

    async def notices(self) -> AsyncIterator[tuple[str, dict]]:
        """The change feed's notices, as (event, data), for as long as the line is up.

        Every event but the record changes themselves: `quills` when the
        Quills moved, `bye` when the server is stopping for an update — the
        stream ends after it. Raises AuthError for an ended session and
        ApiError when the server cannot be reached."""
        try:
            async with self._client.stream(
                "GET", "/api/changes", headers=self._headers(None), timeout=httpx.Timeout(None, connect=5.0)
            ) as response:
                if response.status_code == 401:
                    raise AuthError("signed out", status_code=401)
                if response.status_code >= 400:
                    raise ApiError(f"the change feed answered {response.status_code}", status_code=response.status_code)
                name, data = "", ""
                async for line in response.aiter_lines():
                    if line.startswith("event:"):
                        name = line[6:].strip()
                    elif line.startswith("data:"):
                        data += line[5:].strip()
                    elif not line:
                        if name and name not in ("hello", "change"):
                            try:
                                said = json.loads(data or "{}")
                            except ValueError:
                                said = {}
                            yield name, said if isinstance(said, dict) else {}
                        name, data = "", ""
        except httpx.HTTPError as exc:
            raise ApiError.unreachable(self.config.api_url, exc) from exc

    async def client_release(self) -> dict:
        """The package this server hands out, for `cloudmorrow update`."""
        return (await self._request("GET", "/api/client")).json()

    async def update_server(self, *, branch: str | None = None, force: bool = False, restart: bool = True) -> dict:
        """Deploy the server from git. Admin only, and it restarts underneath you."""
        return (
            await self._request(
                "POST",
                "/api/server/update",
                json={"branch": branch, "force": force, "restart": restart},
                timeout=DEPLOY_TIMEOUT,
            )
        ).json()

    # -- backups (admin) -----------------------------------------------------
    async def backup_status(self) -> dict:
        """Where backups go, what is running, and what last happened."""
        return (await self._request("GET", "/api/server/backup")).json()

    async def set_backup_settings(self, **changes: object) -> dict:
        return (await self._request("PATCH", "/api/server/backup", json=changes)).json()

    async def test_backup_destination(self) -> dict:
        return (await self._request("POST", "/api/server/backup/test", timeout=120.0)).json()

    async def run_backup(self, parts: list[str] | None = None) -> dict:
        return (await self._request("POST", "/api/server/backup/run", json={"parts": parts})).json()

    async def backups(self) -> list[dict]:
        return (await self._request("GET", "/api/server/backups", timeout=120.0)).json()

    async def backup(self, stamp: str) -> dict:
        return (await self._request("GET", f"/api/server/backups/{stamp}", timeout=120.0)).json()

    async def backup_files(self, stamp: str, where: str, path: str = "") -> dict:
        """What a backup holds under one folder of `drives/<name>` or `shares/<name>`."""
        params = {"where": where, "path": path}
        return (await self._request("GET", f"/api/server/backups/{stamp}/files", params=params, timeout=120.0)).json()

    async def backup_file(self, stamp: str, path: str) -> bytes:
        """One file as it was in a backup: `drives/<name>/<path>`."""
        response = await self._request(
            "GET", f"/api/server/backups/{stamp}/file", params={"path": path}, timeout=DEPLOY_TIMEOUT
        )
        return response.content

    async def delete_backup(self, stamp: str) -> None:
        await self._request("DELETE", f"/api/server/backups/{stamp}", timeout=120.0)

    async def restore_backup(self, stamp: str, **choice: object) -> dict:
        return (await self._request("POST", f"/api/server/backups/{stamp}/restore", json=choice)).json()

    # -- administration ----------------------------------------------------
    async def users(self) -> list[dict]:
        """Every account on the server. Admin only."""
        return (await self._request("GET", "/api/users")).json()

    async def create_user(
        self,
        username: str,
        password: str,
        *,
        display_name: str = "",
        role: str = "user",
        user_type: str = "human",
    ) -> dict:
        return (
            await self._request(
                "POST",
                "/api/users",
                json={
                    "username": username,
                    "password": password,
                    "display_name": display_name,
                    "role": role,
                    "user_type": user_type,
                },
            )
        ).json()

    async def update_user(self, username: str, **fields: object) -> dict:
        """Change one account: display_name, role, user_type, password, is_active."""
        return (await self._request("PATCH", f"/api/users/{username}", json=fields)).json()

    async def delete_user(self, username: str) -> None:
        await self._request("DELETE", f"/api/users/{username}")

    async def features(self) -> list[dict]:
        """What this server offers, and what an admin has switched off."""
        return (await self._request("GET", "/api/server/features")).json()

    async def set_feature(self, key: str, enabled: bool) -> dict:
        return (await self._request("PATCH", f"/api/server/features/{key}", json={"enabled": enabled})).json()

    async def my_features(self) -> list[dict]:
        """What this account may switch, with its own answer on each.

        Only what the server offers, so this is the list a client draws its
        tabs from — one that is off here is off for this person, whichever
        of the two switches did it.
        """
        return (await self._request("GET", "/api/me/features")).json()

    async def set_my_feature(self, key: str, enabled: bool) -> dict:
        return (await self._request("PATCH", f"/api/me/features/{key}", json={"enabled": enabled})).json()

    # -- circles: who may use which data (docs/CIRCLES.md) -------------------
    # A circle is named by its id or its name; the server takes either.
    async def circles(self) -> list[dict]:
        """Every circle, with its rules and its people. Admin only."""
        return (await self._request("GET", "/api/circles")).json()

    async def create_circle(
        self, name: str, *, rules: dict[str, str] | None = None, members: list[str] | None = None
    ) -> dict:
        body = {"name": name, "rules": rules or {}, "members": members or []}
        return (await self._request("POST", "/api/circles", json=body)).json()

    async def update_circle(self, circle: str, **fields: object) -> dict:
        """Change one circle: name, rules (replaced whole), default."""
        return (await self._request("PATCH", f"/api/circles/{circle}", json=fields)).json()

    async def set_circle_rule(self, circle: str, model: str, access: str) -> dict:
        """One rule of a circle, the others kept: `write`, `read` or `none`."""
        return (await self._request("PUT", f"/api/circles/{circle}/rules/{model}", json={"access": access})).json()

    async def delete_circle(self, circle: str) -> None:
        await self._request("DELETE", f"/api/circles/{circle}")

    async def join_circle(self, circle: str, username: str) -> dict:
        return (await self._request("PUT", f"/api/circles/{circle}/members/{username}")).json()

    async def leave_circle(self, circle: str, username: str) -> dict:
        return (await self._request("DELETE", f"/api/circles/{circle}/members/{username}")).json()

    async def my_access(self) -> dict:
        """What you may do with each datamodel, and the circles — and rules of your own — that say so."""
        return (await self._request("GET", "/api/me/access")).json()

    async def access_of(self, username: str) -> dict:
        """One person's access: their circles, their own rules, and the most of both. Admin only."""
        return (await self._request("GET", f"/api/access/{username}")).json()

    async def set_person_rules(self, username: str, rules: dict[str, str]) -> dict:
        """A person's own rules, replaced whole."""
        return (await self._request("PUT", f"/api/access/{username}", json={"rules": rules})).json()

    async def set_person_rule(self, username: str, model: str, access: str) -> dict:
        """One rule of a person's own, the others kept: `write`, `read` or `none`."""
        return (await self._request("PUT", f"/api/access/{username}/{model}", json={"access": access})).json()

    async def clear_person_rule(self, username: str, model: str) -> dict:
        """Take one of a person's own rules away: the datamodel follows their circles again."""
        return (await self._request("DELETE", f"/api/access/{username}/{model}")).json()

    # -- roles, approvals and flows (docs/FLOWS.md) --------------------------
    async def roles(self) -> list[dict]:
        """Every role, with who holds it."""
        return (await self._request("GET", "/api/roles")).json()

    async def my_roles(self) -> dict:
        return (await self._request("GET", "/api/me/roles")).json()

    async def create_role(self, name: str, description: str = "") -> dict:
        body = {"name": name, "description": description}
        return (await self._request("POST", "/api/roles", json=body)).json()

    async def delete_role(self, role: str) -> None:
        await self._request("DELETE", f"/api/roles/{role}")

    async def give_role(self, role: str, username: str, circle: str = "") -> dict:
        params = {"circle": circle} if circle else None
        return (await self._request("PUT", f"/api/roles/{role}/holders/{username}", params=params)).json()

    async def take_role(self, role: str, username: str, circle: str = "") -> dict:
        params = {"circle": circle} if circle else None
        return (await self._request("DELETE", f"/api/roles/{role}/holders/{username}", params=params)).json()

    async def approvals(self) -> dict:
        """What waits for your answer, and what you asked: {"waiting": [...], "asked": [...]}."""
        return (await self._request("GET", "/api/approvals")).json()

    async def ask_approval(self, role: str, question: str, **rest: object) -> dict:
        body = {"role": role, "question": question, **rest}
        return (await self._request("POST", "/api/approvals", json=body)).json()

    async def answer_approval(self, approval_id: str, status: str, note: str = "") -> dict:
        body = {"status": status, "note": note}
        return (await self._request("POST", f"/api/approvals/{approval_id}/answer", json=body)).json()

    async def run_flow(self, flow_id: str, *, model: str = "", record: str = "") -> dict:
        body = {"model": model, "record": record}
        return (await self._request("POST", f"/api/flows/{flow_id}/run", json=body)).json()

    # -- secrets -----------------------------------------------------------
    async def secrets(
        self,
        environment: str | None = None,
        *,
        reveal: bool = False,
        vault: str | None = None,
    ) -> list[dict]:
        """Secrets in one environment, or in all of them when it is None.

        Values come back only with *reveal*; otherwise each secret is described
        by its length and fingerprint.
        """
        params: dict[str, str | bool] = {"reveal": reveal}
        if environment:
            params["env"] = environment
        return (await self._request("GET", "/api/secrets", params=params, vault=vault)).json()

    async def secret_vaults(self) -> list[dict]:
        """The vaults that hold something, whichever one is selected."""
        return (await self._request("GET", "/api/secrets/vaults")).json()

    async def secret_environments(self, *, vault: str | None = None) -> list[dict]:
        return (await self._request("GET", "/api/secrets/environments", vault=vault)).json()

    async def read_secret(self, key: str, environment: str, *, vault: str | None = None) -> dict:
        return (
            await self._request(
                "GET",
                f"/api/secrets/item/{key}",
                params={"env": environment},
                vault=vault,
            )
        ).json()

    async def write_secret(self, key: str, value: str, environment: str, *, vault: str | None = None) -> dict:
        return (
            await self._request(
                "PUT",
                f"/api/secrets/item/{key}",
                json={"value": value, "environment": environment},
                vault=vault,
            )
        ).json()

    async def delete_secret(self, key: str, environment: str, *, vault: str | None = None) -> None:
        await self._request(
            "DELETE",
            f"/api/secrets/item/{key}",
            params={"env": environment},
            vault=vault,
        )

    async def import_secrets(
        self,
        entries: dict[str, str],
        environment: str,
        *,
        prune: bool = False,
        overwrite: bool = True,
        dry_run: bool = False,
        filename: str = "",
        vault: str | None = None,
    ) -> dict:
        return (
            await self._request(
                "POST",
                "/api/secrets/import",
                json={
                    "entries": entries,
                    "environment": environment,
                    "prune": prune,
                    "overwrite": overwrite,
                    "dry_run": dry_run,
                    # What it was called here, so a clone elsewhere can match it.
                    "filename": filename,
                },
                vault=vault,
            )
        ).json()

    async def export_secrets(self, environment: str, *, vault: str | None = None) -> dict[str, str]:
        """Every value in one environment, as plain pairs to render locally."""
        return (
            await self._request(
                "GET",
                "/api/secrets/export",
                params={"env": environment, "format": "json"},
                vault=vault,
            )
        ).json()

    async def delete_environment(self, environment: str, *, vault: str | None = None) -> dict:
        return (await self._request("DELETE", f"/api/secrets/environment/{environment}", vault=vault)).json()

    async def rename_environment(self, environment: str, to: str, *, vault: str | None = None) -> dict:
        return (
            await self._request("POST", f"/api/secrets/environment/{environment}/rename", json={"to": to}, vault=vault)
        ).json()

    async def delete_vault(self, vault: str) -> dict:
        return (await self._request("DELETE", f"/api/secrets/vault/{vault}")).json()

    # -- Quills, and the records of every datamodel -------------------------
    async def quills(self) -> list[dict]:
        """Every installed Quill, with its screens and its datamodels in full."""
        return (await self._request("GET", "/api/quills")).json()

    async def quill_view(self, quill_id: str, screen_id: str, *, record: str = "", **params: str) -> dict:
        """A view of a Quill's, drawn for you: `{"tree": …}`, primitives (cloudmorrow.quill.ui)."""
        query = dict(params)
        if record:
            query["record"] = record
        return (await self._request("GET", f"/api/quills/{quill_id}/views/{screen_id}", params=query)).json()

    async def quill_action(
        self, quill_id: str, action_id: str, *, record: str = "", fields: dict | None = None
    ) -> list[dict]:
        """Press a Quill's action, as you: what to do next, as effects."""
        body = {"record": record, "fields": fields or {}}
        response = await self._request("POST", f"/api/quills/{quill_id}/actions/{action_id}", json=body)
        return response.json()["effects"]

    async def quill_catalog(self) -> dict:
        return (await self._request("GET", "/api/quills/catalog")).json()

    async def plan_quill(self, *, id: str = "", source: str = "", ref: str = "") -> dict:
        """What installing a Quill would add, without installing it."""
        body = {"id": id, "source": source, "ref": ref}
        return (await self._request("POST", "/api/quills/plan", json=body)).json()

    async def install_quill(
        self, *, id: str = "", source: str = "", ref: str = "", audience: dict | None = None
    ) -> dict:
        """Install a Quill — or install it again, which is how it is updated. With
        *audience* (circles and people), who it is for goes with it; without, it is
        for everyone."""
        body: dict = {"id": id, "source": source, "ref": ref}
        if audience is not None:
            body["audience"] = audience
        return (await self._request("POST", "/api/quills", json=body, timeout=INSTALL_TIMEOUT)).json()

    async def upload_quill(self, data: bytes, *, plan_only: bool = False) -> dict:
        """Install a Quill from a .tar.gz of its folder — or, with plan_only, only say what it adds."""
        response = await self._request(
            "POST",
            "/api/quills/upload",
            params={"plan_only": str(plan_only).lower()},
            content=data,
            headers_extra={"Content-Type": "application/gzip"},
            timeout=INSTALL_TIMEOUT,
        )
        return response.json()

    async def quill_brought(self, quill_id: str) -> list[dict]:
        """What the Quill brought — datamodels, fields — and how many records hold each."""
        return (await self._request("GET", f"/api/quills/{quill_id}/brought")).json()

    async def uninstall_quill(self, quill_id: str, drop: list[str] | None = None) -> dict:
        """Take a Quill away. *drop* names what it brought that should go with it, records and all."""
        params = {"drop": ",".join(drop)} if drop else {}
        return (await self._request("DELETE", f"/api/quills/{quill_id}", params=params)).json()

    async def set_quill_audience(self, quill_id: str, *, circles: list[str] = (), people: list[str] = ()) -> dict:
        """Who a server Quill is for: circles and people, or nobody named, which is everyone (admin)."""
        body = {"circles": list(circles), "people": list(people)}
        return (await self._request("PUT", f"/api/quills/{quill_id}/audience", json=body)).json()

    # -- Quills of your own: yours, shared, asked for, promoted (docs/SHARING.md) ----------
    async def quill_policy(self) -> dict:
        return (await self._request("GET", "/api/quills/policy")).json()

    async def set_quill_policy(self, **settings: str) -> dict:
        """personal_quills (on, ask, off), personal_quill_code, personal_quill_sharing,
        personal_quill_create (on, off). Admin."""
        return (await self._request("PUT", "/api/quills/policy", json=settings)).json()

    async def quill_policy_for(self, username: str) -> dict:
        """What stands for one person: the server's, their own, the effective. Admin."""
        return (await self._request("GET", f"/api/quills/policy/{username}")).json()

    async def set_quill_policy_for(self, username: str, **settings: str) -> dict:
        """The same settings for one person, or `inherit` for the server's answer. Admin."""
        return (await self._request("PUT", f"/api/quills/policy/{username}", json=settings)).json()

    async def my_quills(self) -> dict:
        """Your own Quills and who has them, what you were offered, what you asked for."""
        return (await self._request("GET", "/api/quills/mine")).json()

    async def plan_my_quill(self, *, id: str = "", source: str = "", ref: str = "") -> dict:
        body = {"id": id, "source": source, "ref": ref}
        return (await self._request("POST", "/api/quills/mine/plan", json=body)).json()

    async def install_my_quill(self, *, id: str = "", source: str = "", ref: str = "") -> dict:
        body = {"id": id, "source": source, "ref": ref}
        return (await self._request("POST", "/api/quills/mine", json=body, timeout=INSTALL_TIMEOUT)).json()

    async def upload_my_quill(self, data: bytes, *, plan_only: bool = False) -> dict:
        response = await self._request(
            "POST",
            "/api/quills/mine/upload",
            params={"plan_only": str(plan_only).lower()},
            content=data,
            headers_extra={"Content-Type": "application/gzip"},
            timeout=INSTALL_TIMEOUT,
        )
        return response.json()

    async def my_quill_brought(self, quill_id: str) -> list[dict]:
        return (await self._request("GET", f"/api/quills/mine/{quill_id}/brought")).json()

    async def remove_my_quill(self, quill_id: str, drop: list[str] | None = None) -> dict:
        params = {"drop": ",".join(drop)} if drop else {}
        return (await self._request("DELETE", f"/api/quills/mine/{quill_id}", params=params)).json()

    async def share_my_quill(
        self, quill_id: str, *, people: list[str] = (), circles: list[str] = (), rules: dict | None = None
    ) -> list[dict]:
        """Offer it, with what each may do with its own datamodels (`rules`: write or read per
        datamodel; nothing named is write). Offered again to somebody who has it, only their rules change."""
        body: dict = {"people": list(people), "circles": list(circles)}
        if rules:
            body["rules"] = dict(rules)
        return (await self._request("PUT", f"/api/quills/mine/{quill_id}/share", json=body)).json()

    async def unshare_my_quill(self, quill_id: str, username: str) -> list[dict]:
        return (await self._request("DELETE", f"/api/quills/mine/{quill_id}/share/{username}")).json()

    async def export_my_quill(self, quill_id: str, *, datasets: list[str] = ()) -> bytes:
        """Your Quill as a repository would hold it, as a .tar.gz."""
        params = {"datasets": ",".join(datasets)} if datasets else {}
        return (await self._request("GET", f"/api/quills/mine/{quill_id}/export", params=params)).content

    async def fork_quill(self, quill_id: str, new_id: str, *, name: str = "") -> dict:
        body = {"id": quill_id, "new_id": new_id, "name": name}
        return (await self._request("POST", "/api/quills/mine/fork", json=body)).json()

    async def answer_quill_offer(self, owner: str, quill_id: str, accept: bool) -> dict:
        verb = "accept" if accept else "decline"
        return (await self._request("POST", f"/api/quills/offers/{owner}/{quill_id}/{verb}")).json()

    async def leave_quill(self, owner: str, quill_id: str, drop: list[str] | None = None) -> dict:
        """Take a Quill shared with you off your shelf. The last to have it takes it off the
        server, and *drop* names what it brought that goes with it."""
        params = {"drop": ",".join(drop)} if drop else {}
        return (await self._request("DELETE", f"/api/quills/offers/{owner}/{quill_id}", params=params)).json()

    async def shared_quill_brought(self, owner: str, quill_id: str) -> list[dict]:
        """What a Quill shared with you brought, and how many records hold each."""
        return (await self._request("GET", f"/api/quills/offers/{owner}/{quill_id}/brought")).json()

    async def quill_requests(self, *, all: bool = False) -> list[dict]:  # noqa: A002
        return (await self._request("GET", "/api/quills/requests", params={"all": str(all).lower()})).json()

    async def request_quill(
        self, *, kind: str = "install", id: str = "", source: str = "", ref: str = "", note: str = ""
    ) -> dict:
        body = {"kind": kind, "id": id, "source": source, "ref": ref, "note": note}
        return (await self._request("POST", "/api/quills/requests", json=body)).json()

    async def approve_quill_request(
        self,
        request_id: int,
        *,
        circles: list[str] = (),
        people: list[str] = (),
        give_to: list[str] = (),
        note: str = "",
    ) -> dict:
        body = {"audience": {"circles": list(circles), "people": list(people)}, "give_to": list(give_to), "note": note}
        return (await self._request("POST", f"/api/quills/requests/{request_id}/approve", json=body)).json()

    async def decline_quill_request(self, request_id: int, *, note: str = "") -> dict:
        return (await self._request("POST", f"/api/quills/requests/{request_id}/decline", json={"note": note})).json()

    async def withdraw_quill_request(self, request_id: int) -> dict:
        return (await self._request("DELETE", f"/api/quills/requests/{request_id}")).json()

    async def all_quills(self) -> dict:
        """Every Quill there is, whose it is, who has it (admin)."""
        return (await self._request("GET", "/api/quills/all")).json()

    async def their_quill_brought(self, owner: str, quill_id: str) -> list[dict]:
        """What somebody's own Quill brought, and how many records hold each (admin)."""
        return (await self._request("GET", f"/api/quills/personal/{owner}/{quill_id}/brought")).json()

    async def remove_their_quill(self, owner: str, quill_id: str, drop: list[str] | None = None) -> dict:
        """Somebody's own Quill off the server, off every shelf it is on (admin)."""
        params = {"drop": ",".join(drop)} if drop else {}
        return (await self._request("DELETE", f"/api/quills/personal/{owner}/{quill_id}", params=params)).json()

    async def promote_quill(
        self, owner: str, quill_id: str, *, circles: list[str] = (), people: list[str] = (), give_to: list[str] = ()
    ) -> dict:
        body = {
            "owner": owner,
            "id": quill_id,
            "audience": {"circles": list(circles), "people": list(people)},
            "give_to": list(give_to),
        }
        return (await self._request("POST", "/api/quills/promote", json=body)).json()

    # -- a Quill's code, for an administrator --------------------------------
    async def quill_services(self) -> list[dict]:
        """Every Quill that runs code: services and their state, jobs, webhooks, APIs."""
        return (await self._request("GET", "/api/quillservices")).json()

    async def quill_logs(self, quill_id: str, service: str = "", lines: int = 100) -> dict:
        params: dict = {"lines": lines}
        if service:
            params["service"] = service
        return (await self._request("GET", f"/api/quillservices/{quill_id}/logs", params=params)).json()

    async def rotate_quill_token(self, quill_id: str) -> dict:
        return (await self._request("POST", f"/api/quillservices/{quill_id}/token")).json()

    async def restart_quill(self, quill_id: str) -> dict:
        return (await self._request("POST", f"/api/quillservices/{quill_id}/restart")).json()

    async def rotate_webhook_secret(self, quill_id: str, hook_id: str) -> dict:
        return (await self._request("POST", f"/api/quillservices/{quill_id}/webhooks/{hook_id}/secret")).json()

    async def datamodels(self) -> list[dict]:
        return (await self._request("GET", "/api/datamodels")).json()

    # -- snapshots and attestations (docs/ATTESTATIONS.md) ----------------------
    async def take_snapshot(
        self,
        space_model: str,
        space_id: str,
        *,
        title: str = "",
        series: str = "",
        models: list[str] | None = None,
        period: dict | None = None,
        notes: str = "",
        scope: str | None = None,
        members: list[str] | None = None,
    ) -> dict:
        """Copy a space's records into a sealed snapshot. Answers as `snapshot` does."""
        body = {
            "space_model": space_model,
            "space_id": space_id,
            "title": title,
            "series": series,
            "models": models or [],
            "period": period,
            "notes": notes,
            "scope": scope,
            "members": members or [],
        }
        return (await self._request("POST", "/api/snapshots", json=body)).json()

    async def snapshot(self, snapshot_id: str) -> dict:
        """The snapshot, its attestations, whether its bundle is intact, and its guest links."""
        return (await self._request("GET", f"/api/snapshots/{snapshot_id}")).json()

    async def snapshot_bundle(self, snapshot_id: str) -> tuple[bytes, str]:
        """The bundle's bytes, exactly as hashed, and the digest the server has for it."""
        response = await self._request("GET", f"/api/snapshots/{snapshot_id}/bundle")
        return response.content, response.headers.get("X-Snapshot-Digest", "")

    async def withdraw_snapshot(self, snapshot_id: str) -> dict:
        return (await self._request("POST", f"/api/snapshots/{snapshot_id}/withdraw")).json()

    async def attest_snapshot(self, snapshot_id: str, document: dict) -> dict:
        """Bring a signed attestation back to the snapshot it is on."""
        return (await self._request("POST", f"/api/snapshots/{snapshot_id}/attestations", json=document)).json()

    async def invite_snapshot_guest(self, snapshot_id: str, *, label: str = "", days: int | None = None) -> dict:
        body: dict = {"label": label}
        if days is not None:
            body["days"] = days
        return (await self._request("POST", f"/api/snapshots/{snapshot_id}/guests", json=body)).json()

    async def snapshot_guests(self, snapshot_id: str) -> list[dict]:
        return (await self._request("GET", f"/api/snapshots/{snapshot_id}/guests")).json()

    async def revoke_snapshot_guest(self, snapshot_id: str, guest_id: int) -> None:
        await self._request("DELETE", f"/api/snapshots/{snapshot_id}/guests/{guest_id}")

    async def identity(self) -> dict:
        """This server's signing key, public half, and its fingerprint."""
        return (await self._request("GET", "/api/identity")).json()

    async def sign_attestation(
        self,
        *,
        digest: str,
        verdict: str,
        statement: str = "",
        snapshot: str = "",
        series: str = "",
        version: int = 0,
    ) -> dict:
        """An attestation on a digest, signed with this server's identity in your name."""
        body = {
            "digest": digest,
            "verdict": verdict,
            "statement": statement,
            "snapshot": snapshot,
            "series": series,
            "version": version,
        }
        return (await self._request("POST", "/api/attest", json=body)).json()

    async def records(
        self, model: str, *, last: int | None = None, since: str | None = None, **where: object
    ) -> list[dict]:
        """Every record of *model* you have, filtered on indexed fields, in order.

        *last* keeps the newest so many; *since* only what changed at or after it.
        """
        params = {k: ("true" if v is True else "false" if v is False else v) for k, v in where.items()}
        if last is not None:
            params["_last"] = last
        if since:
            params["_since"] = since
        return (await self._request("GET", f"/api/records/{model}", params=params)).json()

    async def record(self, model: str, record_id: str) -> dict:
        return (await self._request("GET", f"/api/records/{model}/{record_id}")).json()

    async def record_history(self, model: str, record_id: str) -> list[dict]:
        """Who did what to the record, newest first; which fields, never a value."""
        return (await self._request("GET", f"/api/records/{model}/{record_id}/history")).json()

    async def create_record(
        self,
        model: str,
        fields: dict,
        *,
        index: int | None = None,
        scope: str | None = None,
        members: list[str] | None = None,
        unique: bool = False,
    ) -> dict:
        """Make a record. A space takes a scope, a shared one its people.

        With *unique*, the space with exactly you and *members* in it (and
        the same indexed fields) comes back if there is one already.
        """
        body: dict = {"fields": fields}
        if index is not None:
            body["index"] = index
        if scope:
            body["scope"] = scope
        if members:
            body["members"] = list(members)
        if unique:
            body["unique"] = True
        return (await self._request("POST", f"/api/records/{model}", json=body)).json()

    async def update_record(self, model: str, record_id: str, fields: dict, *, rev: int | None = None) -> dict:
        body: dict = {"fields": fields}
        if rev is not None:
            body["rev"] = rev
        return (await self._request("PATCH", f"/api/records/{model}/{record_id}", json=body)).json()

    async def move_record(self, model: str, record_id: str, fields: dict, index: int | None = None) -> dict:
        body = {"fields": fields, "index": index}
        return (await self._request("POST", f"/api/records/{model}/{record_id}/move", json=body)).json()

    async def delete_record(self, model: str, record_id: str) -> None:
        await self._request("DELETE", f"/api/records/{model}/{record_id}")

    # -- the people in a space (a shared calendar, a channel) ------------------
    async def people(self) -> list[dict]:
        """Everybody on the server a space could be shared with."""
        return (await self._request("GET", "/api/people")).json()

    async def add_member(self, model: str, space_id: str, username: str) -> dict:
        """Put somebody in a shared space. Returns the space, members and all."""
        return (
            await self._request("POST", f"/api/records/{model}/{space_id}/members", json={"username": username})
        ).json()

    async def remove_member(self, model: str, space_id: str, username: str) -> None:
        """Take somebody out of a shared space; with your own name, leave it."""
        await self._request("DELETE", f"/api/records/{model}/{space_id}/members/{username}")

    async def mark_seen(self, model: str, space_id: str) -> None:
        """You have looked in this space: what is in it is not unread any more."""
        await self._request("POST", f"/api/records/{model}/{space_id}/seen")

    # A datamodel's folders and attachments, where its backend keeps them
    # (the model's `can` says so): a note's folders, and its pictures.
    # *where* on each of these says which root the folders or the pictures
    # are under, for a datamodel kept in more than one place: a file's
    # `share` and `within`.
    async def record_folders(self, model: str, **where: object) -> list[dict]:
        return (await self._request("GET", f"/api/records/{model}/_folders", params=where)).json()

    async def make_record_folder(self, model: str, path: str, **where: object) -> dict:
        url = f"/api/records/{model}/_folders"
        return (await self._request("POST", url, json={"path": path}, params=where)).json()

    async def move_record_folder(self, model: str, path: str, to: str, **where: object) -> dict:
        body = {"path": path, "to": to}
        return (await self._request("PATCH", f"/api/records/{model}/_folders", json=body, params=where)).json()

    async def delete_record_folder(self, model: str, path: str, **where: object) -> None:
        await self._request("DELETE", f"/api/records/{model}/_folders", params={"path": path, **where})

    async def attach(self, model: str, data: bytes, *, filename: str = "", **where: object) -> dict:
        """Keep a file beside *model*'s records: `{name, path, …}`, `path` for Markdown."""
        return (
            await self._request(
                "POST",
                f"/api/records/{model}/_attachments",
                content=data,
                params={"filename": filename, **where},
                timeout=UPLOAD_TIMEOUT,
            )
        ).json()

    async def attachment(self, model: str, name: str, **where: object) -> bytes:
        url = f"/api/records/{model}/_attachments/{name}"
        response = await self._request("GET", url, params=where, timeout=UPLOAD_TIMEOUT)
        return response.content

    # The bytes beside a record, for a datamodel that keeps some: a file's.
    async def record_content(self, model: str, record_id: str) -> bytes:
        response = await self._request("GET", f"/api/records/{model}/{record_id}/content", timeout=UPLOAD_TIMEOUT)
        return response.content

    async def record_media(self, model: str, record_id: str) -> dict:
        """A link to a record's bytes that needs no token, for six hours: {url, expires}."""
        return (await self._request("POST", f"/api/records/{model}/{record_id}/media")).json()

    async def quill_api(self, path: str, params: dict | None = None) -> httpx.Response:
        """GET one of a Quill's [[apis]], under /api/q/: a timeline's frames, as JPEG or JSON."""
        return await self._request(
            "GET", "/api/q/" + path.removeprefix("/api/q/").lstrip("/"), params=params, timeout=UPLOAD_TIMEOUT
        )

    async def record_thumb(self, model: str, record_id: str, *, size: int = 256) -> bytes:
        """A JPEG with its long edge at *size* or so; a 415 when the server
        cannot make one of that record's bytes."""
        response = await self._request("GET", f"/api/records/{model}/{record_id}/thumb", params={"size": size})
        return response.content

    async def copy_record(self, model: str, record_id: str, fields: dict) -> dict:
        """A copy of a record with bytes, where *fields* say; nothing said is a duplicate."""
        response = await self._request("POST", f"/api/records/{model}/{record_id}/copy", json={"fields": fields})
        return response.json()

    async def upload_record(self, model: str, fields: dict, data: bytes) -> dict:
        """A new record from bytes: *fields* say where it goes and what it is called."""
        response = await self._request(
            "POST",
            f"/api/records/{model}/upload",
            params={k: str(v) for k, v in fields.items()},
            content=data,
            headers_extra={"Content-Type": "application/octet-stream"},
            timeout=UPLOAD_TIMEOUT,
        )
        return response.json()

    # -- fileshares --------------------------------------------------------
    async def shares(self) -> list[dict]:
        return (await self._request("GET", "/api/shares")).json()

    async def get_share(self, name: str) -> dict:
        return (await self._request("GET", f"/api/shares/{name}")).json()

    async def share_folders(self) -> dict:
        """The Shares folder on the server, and the folders in it that are
        not shares yet: {"directory": ..., "folders": [...]}. Admins only."""
        return (await self._request("GET", "/api/shares/folders")).json()

    async def share_candidates(self) -> dict:
        """Who a share could be shared with: {"people", "circles", "everyone", "directory"}."""
        return (await self._request("GET", "/api/shares/candidates")).json()

    async def check_share_path(self, path: str, *, share: str = "") -> dict:
        """Whether a directory on the server could be a share: {"ok", "errors", "warnings"}. Admins only."""
        return (await self._request("GET", "/api/shares/check", params={"path": path, "share": share})).json()

    async def create_share(
        self,
        name: str,
        *,
        path: str | None = None,
        description: str = "",
        members: list[dict] | None = None,
    ) -> dict:
        """A new share, yours: the folder of that name in the Shares folder on
        the server, or — for an administrator — the directory *path* there.
        *members* are {"kind": "user"|"circle"|"everyone", "who", "access"}.
        What is wrong with the directory's permissions is in `warnings`."""
        payload: dict = {"name": name, "description": description, "members": members or []}
        if path:
            payload["path"] = path
        return (await self._request("POST", "/api/shares", json=payload)).json()

    async def change_share(self, name: str, *, path: str | None = None, description: str | None = None) -> dict:
        """Change what a share says, or (an administrator) where it is; "" puts it back in Shares."""
        payload: dict = {}
        if path is not None:
            payload["path"] = path
        if description is not None:
            payload["description"] = description
        return (await self._request("PATCH", f"/api/shares/{name}", json=payload)).json()

    async def share_with(self, name: str, kind: str, who: str = "", access: str = "write") -> dict:
        """Share it with a person, a circle or everybody, or change what they may do."""
        payload = {"kind": kind, "who": who, "access": access}
        return (await self._request("PUT", f"/api/shares/{name}/members", json=payload)).json()

    async def unshare(self, name: str, kind: str, who: str = "") -> None:
        """Stop sharing it with somebody; with your own username, leave it."""
        await self._request("DELETE", f"/api/shares/{name}/members/{kind}/{who or '*'}")

    async def delete_share(self, name: str, *, remove_files: bool = False) -> None:
        await self._request("DELETE", f"/api/shares/{name}", params={"remove_files": remove_files})

    # What is in a server share, the way the web app asks: a folder's
    # listing, a file, and a small copy of a picture for a grid or a panel.
    async def share_listing(self, name: str, path: str = "") -> dict:
        """{"share", "path", "entries": [{name, is_dir, size, modified, mime}]}."""
        return (await self._request("GET", f"/api/shares/{name}/ls", params={"path": path})).json()

    async def share_file(self, name: str, path: str) -> bytes:
        response = await self._request("GET", f"/api/shares/{name}/file", params={"path": path}, timeout=UPLOAD_TIMEOUT)
        return response.content

    async def share_thumb(self, name: str, path: str, *, size: int = 256) -> bytes:
        """A JPEG with its long edge at *size* or so; a 415 when the server
        cannot make one of that file."""
        response = await self._request("GET", f"/api/shares/{name}/thumb", params={"path": path, "size": size})
        return response.content

    # -- agents ------------------------------------------------------------
    async def agents(self) -> list[dict]:
        return (await self._request("GET", "/api/agents")).json()

    async def enroll_self(
        self,
        *,
        name: str,
        hostname: str = "",
        platform: str = "",
        version: str = "",
        capabilities: list[str] | None = None,
    ) -> dict:
        """Enrol the machine we are signed in from, as the signed-in user."""
        return (
            await self._request(
                "POST",
                "/api/agents/enroll-self",
                json={
                    "name": name,
                    "hostname": hostname,
                    "platform": platform,
                    "version": version,
                    "capabilities": capabilities or [],
                },
            )
        ).json()

    async def enroll_token(self, label: str = "") -> dict:
        return (
            await self._request("POST", "/api/agents/enroll-token", json={"label": label, "ttl_minutes": 60})
        ).json()

    async def delete_agent(self, agent_id: int) -> None:
        await self._request("DELETE", f"/api/agents/{agent_id}")

    async def create_job(self, agent_id: int, job_type: str, payload: dict | None = None) -> dict:
        return (
            await self._request(
                "POST",
                f"/api/agents/{agent_id}/jobs",
                json={"type": job_type, "payload": payload or {}},
            )
        ).json()

    async def jobs(self, agent_id: int, limit: int = 25) -> list[dict]:
        return (await self._request("GET", f"/api/agents/{agent_id}/jobs", params={"limit": limit})).json()

    # -- notifications -----------------------------------------------------
    async def notifications(self, *, limit: int = 50, unread: bool = False) -> list[dict]:
        return (await self._request("GET", "/api/notifications", params={"limit": limit, "unread": unread})).json()

    async def mark_notifications_read(self, ids: list[int] | None = None) -> dict:
        return (await self._request("POST", "/api/notifications/read", json={"ids": ids})).json()


def client_from_credentials(config: ClientConfig, credentials: StoredCredentials | None) -> CloudmorrowClient:
    token = credentials.access_token if credentials else None
    return CloudmorrowClient(config, token=token, vault=config.vault or None)
