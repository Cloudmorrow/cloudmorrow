"""Mounting a share here: which tool, what it is told, and what is written down.

Nothing is really mounted — the shell-outs are caught and inspected — so
these run anywhere, including on the machine that has neither rclone nor
Finder.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from cloudmorrow.client import mounts

URL = "https://cloudmorrow.example/dav/media/"


class Shell:
    """Stands in for every command `mounts` runs, and remembers each one."""

    def __init__(self, *, fail: str | None = None, hang: str | None = None, mount_listing: str = "") -> None:
        self.calls: list[tuple[list[str], dict]] = []
        self.fail = fail
        self.hang = hang
        self.mount_listing = mount_listing

    def __call__(self, command: list[str], **kwargs) -> subprocess.CompletedProcess:
        self.calls.append((command, kwargs))
        if self.hang and command[0] == self.hang:
            raise mounts.MountTimeout(f"{command[0]} gave no answer in {mounts.MOUNT_TIMEOUT} seconds")
        if self.fail and command[0] == self.fail:
            return subprocess.CompletedProcess(command, 1, stdout="", stderr="boom\nno such host")
        if Path(command[0]).name == "rclone" and command[1:2] == ["obscure"]:
            return subprocess.CompletedProcess(command, 0, stdout="OBSCURED\n", stderr="")
        if command == ["mount"]:
            return subprocess.CompletedProcess(command, 0, stdout=self.mount_listing, stderr="")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    def commands(self, name: str) -> list[list[str]]:
        return [command for command, _ in self.calls if command[0] == name]


@pytest.fixture()
def linux(monkeypatch):
    # Not a systemd service, whatever ran the tests: no scope around rclone.
    monkeypatch.delenv("INVOCATION_ID", raising=False)
    monkeypatch.setattr(mounts, "platform", lambda: "linux")
    monkeypatch.setattr(mounts.shutil, "which", lambda name: f"/usr/bin/{name}")


@pytest.fixture()
def macos(monkeypatch):
    monkeypatch.setattr(mounts, "platform", lambda: "darwin")
    monkeypatch.setattr(mounts.shutil, "which", lambda name: f"/usr/bin/{name}")


@pytest.fixture()
def not_mounted(monkeypatch):
    monkeypatch.setattr(mounts.os.path, "ismount", lambda path: False)


# -- Linux: rclone ----------------------------------------------------------------


def test_on_linux_rclone_mounts_it_where_you_say(linux, not_mounted, monkeypatch, tmp_path):
    shell = Shell()
    monkeypatch.setattr(mounts, "_run", shell)
    target = tmp_path / "Fileshares" / "media"
    mounted = mounts.mount("media", URL, "bram", "the-token", path=target)
    assert mounted.path == target and mounted.tool == "rclone"
    assert target.is_dir()
    (command, kwargs) = next((command, kwargs) for command, kwargs in shell.calls if command[1:2] == ["mount"])
    assert command[2:4] == [":webdav:", str(target)]
    assert "--daemon" in command and "writes" in command
    # The credentials go in the environment, obscured, not on the command line.
    env = kwargs["env"]
    assert env["RCLONE_WEBDAV_URL"] == URL
    assert env["RCLONE_WEBDAV_USER"] == "bram"
    assert env["RCLONE_WEBDAV_PASS"] == "OBSCURED"
    assert "the-token" not in " ".join(command)
    # And what happened is written down for the TUI and for unmount.
    assert mounts.lookup("media").path == target


def test_the_default_place_on_linux_is_under_fileshares(linux):
    assert mounts.default_mountpoint("media") == Path.home() / "Fileshares" / "media"


def test_without_rclone_the_message_says_what_to_install(monkeypatch, not_mounted):
    monkeypatch.setattr(mounts, "platform", lambda: "linux")
    monkeypatch.setattr(mounts.shutil, "which", lambda name: None)
    with pytest.raises(mounts.MountError, match="rclone"):
        mounts.mount("media", URL, "bram", "the-token")


def test_a_directory_with_things_in_it_is_not_mounted_over(linux, not_mounted, monkeypatch, tmp_path):
    monkeypatch.setattr(mounts, "_run", Shell())
    target = tmp_path / "media"
    target.mkdir()
    (target / "keep.txt").write_text("x")
    with pytest.raises(mounts.MountError, match="not empty"):
        mounts.mount("media", URL, "bram", "the-token", path=target)


def test_a_failed_mount_says_why_and_remembers_nothing(linux, not_mounted, monkeypatch, tmp_path):
    monkeypatch.setattr(mounts, "_run", Shell(fail="/usr/bin/rclone"))
    with pytest.raises(mounts.MountError, match="no such host"):
        mounts.mount("media", URL, "bram", "the-token", path=tmp_path / "media")
    assert mounts.lookup("media") is None


def test_unmount_on_linux_uses_fusermount_and_forgets(linux, monkeypatch, tmp_path):
    shell = Shell()
    monkeypatch.setattr(mounts, "_run", shell)
    monkeypatch.setattr(mounts.os.path, "ismount", lambda path: False)
    mounts.mount("media", URL, "bram", "the-token", path=tmp_path / "media")
    monkeypatch.setattr(mounts.os.path, "ismount", lambda path: True)
    gone = mounts.unmount("media")
    assert gone.path == tmp_path / "media"
    assert shell.commands("fusermount3") == [["fusermount3", "-u", str(tmp_path / "media")]]
    assert mounts.lookup("media") is None


def test_unmounting_what_was_never_mounted(linux):
    with pytest.raises(mounts.MountError, match="not mounted"):
        mounts.unmount("media")


def test_a_mount_that_went_away_is_reported_as_gone(linux, monkeypatch, tmp_path):
    monkeypatch.setattr(mounts, "_run", Shell())
    monkeypatch.setattr(mounts.os.path, "ismount", lambda path: False)
    mounted = mounts.mount("media", URL, "bram", "the-token", path=tmp_path / "media")
    assert mounted.active is False
    # Mounting again is allowed: the record is stale, not the mount.
    mounts.mount("media", URL, "bram", "the-token", path=tmp_path / "media")


def test_mounting_twice_is_refused_while_the_first_is_up(linux, monkeypatch, tmp_path):
    monkeypatch.setattr(mounts, "_run", Shell())
    monkeypatch.setattr(mounts.os.path, "ismount", lambda path: False)
    mounts.mount("media", URL, "bram", "the-token", path=tmp_path / "media")
    monkeypatch.setattr(mounts.os.path, "ismount", lambda path: True)
    with pytest.raises(mounts.MountError, match="already mounted"):
        mounts.mount("media", URL, "bram", "the-token", path=tmp_path / "media")


# -- macOS: Finder ------------------------------------------------------------------


def test_on_a_mac_finder_mounts_it_and_says_where(macos, not_mounted, monkeypatch, tmp_path):
    shell = Shell(
        mount_listing=(
            "/dev/disk1s1 on / (apfs, local)\n"
            "https://cloudmorrow.example/dav/media on /Volumes/media-1 (webdav, nodev)\n"
        )
    )
    monkeypatch.setattr(mounts, "_run", shell)
    mounted = mounts.mount("media", URL, "bram", "the-token", path=tmp_path / "ignored")
    assert mounted.tool == "finder"
    # Finder chose the place — a path given is ignored, and the real one read back.
    assert mounted.path == Path("/Volumes/media-1")
    (command, kwargs) = shell.calls[0]
    assert command == ["osascript"]
    script = kwargs["input"]
    assert script.startswith(f'mount volume "{URL}"')
    assert 'as user name "bram"' in script and 'with password "the-token"' in script


def test_on_a_mac_the_volume_is_assumed_when_mount_does_not_list_it(macos, not_mounted, monkeypatch):
    monkeypatch.setattr(mounts, "_run", Shell())
    assert mounts.mount("media", URL, "bram", "the-token").path == Path("/Volumes/media")


def test_a_command_that_never_answers_is_a_mount_error(monkeypatch):
    def hangs(command, **kwargs):
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(mounts.subprocess, "run", hangs)
    with pytest.raises(mounts.MountError, match="osascript gave no answer in 90 seconds"):
        mounts._run(["osascript"], input="the script")


def test_a_command_that_is_not_there_is_a_mount_error(monkeypatch):
    def missing(command, **kwargs):
        raise FileNotFoundError(2, "No such file or directory")

    monkeypatch.setattr(mounts.subprocess, "run", missing)
    with pytest.raises(mounts.MountError, match="could not run diskutil"):
        mounts._run(["diskutil", "unmount", "/Volumes/media"])


def test_on_a_mac_a_slow_finder_that_got_there_is_a_mount(macos, not_mounted, monkeypatch):
    # osascript was stopped, but Finder carried on and the volume is up.
    shell = Shell(
        hang="osascript",
        mount_listing="https://cloudmorrow.example/dav/media on /Volumes/media (webdav, nodev)\n",
    )
    monkeypatch.setattr(mounts, "_run", shell)
    mounted = mounts.mount("media", URL, "bram", "the-token")
    assert mounted.path == Path("/Volumes/media")
    assert mounts.lookup("media") == mounted


def test_on_a_mac_a_finder_that_never_answers_says_so_and_remembers_nothing(macos, not_mounted, monkeypatch):
    monkeypatch.setattr(mounts, "_run", Shell(hang="osascript"))
    with pytest.raises(mounts.MountError, match="Finder did not finish mounting media in 90 seconds"):
        mounts.mount("media", URL, "bram", "the-token")
    assert mounts.lookup("media") is None


def test_unmount_on_a_mac_uses_diskutil(macos, monkeypatch):
    shell = Shell()
    monkeypatch.setattr(mounts, "_run", shell)
    monkeypatch.setattr(mounts.os.path, "ismount", lambda path: False)
    mounts.mount("media", URL, "bram", "the-token")
    monkeypatch.setattr(mounts.os.path, "ismount", lambda path: True)
    mounts.unmount("media")
    assert shell.commands("diskutil") == [["diskutil", "unmount", "/Volumes/media"]]


def test_a_quote_in_the_secret_does_not_break_the_script():
    assert mounts.applescript_string('a"b\\c') == '"a\\"b\\\\c"'


# -- after a restart ------------------------------------------------------------


def _rclone_mounts(shell: Shell) -> list[list[str]]:
    return [command for command, _ in shell.calls if "mount" in command and ":webdav:" in command]


def test_restore_mounts_again_what_is_written_down_and_gone(linux, monkeypatch, tmp_path):
    monkeypatch.setattr(mounts, "_run", Shell())
    monkeypatch.setattr(mounts.os.path, "ismount", lambda path: False)
    mounts.mount("media", URL, "bram", "the-token", path=tmp_path / "media")
    mounts.mount("family", URL + "x/", "bram", "the-token", path=tmp_path / "family")
    shell = Shell()
    monkeypatch.setattr(mounts, "_run", shell)
    done = mounts.restore("bram", "the-token")
    assert sorted(done) == ["family", "media"]
    assert all(isinstance(m, mounts.Mount) for m in done.values())
    assert {command[3] for command in _rclone_mounts(shell)} == {str(tmp_path / "media"), str(tmp_path / "family")}


def test_restore_leaves_what_is_still_mounted_and_what_it_is_told_to_skip(linux, monkeypatch, tmp_path):
    monkeypatch.setattr(mounts, "_run", Shell())
    monkeypatch.setattr(mounts.os.path, "ismount", lambda path: False)
    mounts.mount("media", URL, "bram", "the-token", path=tmp_path / "media")
    mounts.mount("family", URL, "bram", "the-token", path=tmp_path / "family")
    shell = Shell()
    monkeypatch.setattr(mounts, "_run", shell)
    monkeypatch.setattr(mounts.os.path, "ismount", lambda path: Path(path).name == "media")
    assert mounts.restore("bram", "the-token", skip={"family"}) == {}
    assert _rclone_mounts(shell) == []


def test_one_share_that_will_not_mount_does_not_keep_the_others_away(linux, monkeypatch, tmp_path):
    monkeypatch.setattr(mounts, "_run", Shell())
    monkeypatch.setattr(mounts.os.path, "ismount", lambda path: False)
    mounts.mount("media", URL, "bram", "the-token", path=tmp_path / "media")
    mounts.mount("family", URL, "bram", "the-token", path=tmp_path / "family")
    (tmp_path / "media" / "stray.txt").write_text("x")
    done = mounts.restore("bram", "the-token")
    assert isinstance(done["media"], mounts.MountError)
    assert isinstance(done["family"], mounts.Mount)
    # Still written down: it is tried again later, not forgotten.
    assert mounts.lookup("media") is not None


def test_a_dead_fuse_mount_is_cleared_before_mounting(linux, monkeypatch, tmp_path):
    shell = Shell()
    monkeypatch.setattr(mounts, "_run", shell)
    monkeypatch.setattr(mounts.os.path, "ismount", lambda path: False)
    monkeypatch.setattr(mounts, "_dead", lambda path: True)
    mounts.mount("media", URL, "bram", "the-token", path=tmp_path / "media")
    assert shell.commands("fusermount3") == [["fusermount3", "-uz", str(tmp_path / "media")]]


def test_as_a_service_rclone_runs_in_a_scope_of_its_own(linux, monkeypatch, tmp_path):
    runtime = tmp_path / "run"
    runtime.mkdir()
    (runtime / "bus").write_text("")
    monkeypatch.setenv("INVOCATION_ID", "abc")
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    shell = Shell()
    monkeypatch.setattr(mounts, "_run", shell)
    monkeypatch.setattr(mounts.os.path, "ismount", lambda path: False)
    mounts.mount("media", URL, "bram", "the-token", path=tmp_path / "media")
    (command,) = _rclone_mounts(shell)
    assert command[:5] == ["systemd-run", "--user", "--scope", "--quiet", "--collect"]
    assert command[6] == "mount"
