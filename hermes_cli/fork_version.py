"""Fork build identity for this checkout.

Upstream stays ``X.Y.Z``. Each fork change on that base appends ``+uotc.N``
and resets to ``uotc.1`` on the next upstream tag. ``hermes_cli/FORK_VERSION``
is what ``hermes --version`` and Desktop About show, so a Mac source install
does not need the git tag present. The owner tags ``v`` plus that string after
merge. ``FORK_TAG_RE`` accepts the tag so the version walk does not drop it.
``STABLE_TAG_RE`` stays upstream-only: the source update check does not treat
a fork tag as a Nous stable release.
"""

from __future__ import annotations

import re
from pathlib import Path

_VERSION_CORE = r"(?:0|[1-9]\d{0,2})\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)"
FORK_VERSION_RE = re.compile(rf"^(?P<core>{_VERSION_CORE})\+uotc\.(?P<seq>[1-9]\d*)$")
FORK_TAG_RE = re.compile(rf"^v(?P<core>{_VERSION_CORE})\+uotc\.(?P<seq>[1-9]\d*)$")

_FORK_VERSION_NAME = "FORK_VERSION"


def fork_tag_version(tag: str) -> str | None:
    """``v1.0.5+uotc.1`` → ``1.0.5+uotc.1``. Anything else, including ``v1.0.5``, is None."""
    match = FORK_TAG_RE.fullmatch(tag.strip())
    if not match:
        return None
    return f"{match['core']}+uotc.{match['seq']}"


def version_sort_key(version: str) -> tuple[int, ...]:
    """Order ``X.Y.Z`` and ``X.Y.Z+uotc.N``. The same core with a fork suffix sorts newer."""
    core, _, local = version.partition("+")
    parts = tuple(int(part) for part in core.split("."))
    seq = int(local.removeprefix("uotc.")) if local.startswith("uotc.") else 0
    return (*parts, seq)


def numeric_bundle_versions(version: str) -> tuple[str, str] | None:
    """``(short, file)`` for metadata that rejects ``+``.

    ``1.0.5+uotc.1`` → short ``1.0.5`` (CFBundleShortVersionString) and file
    ``1.0.5.1`` (CFBundleVersion and the Windows file version).
    """
    match = FORK_VERSION_RE.fullmatch(version)
    if not match:
        return None
    return match["core"], f"{match['core']}.{match['seq']}"


def merged_release_versions(tags: str | None, stable) -> list[str]:
    """Stable ``vX.Y.Z`` cores plus fork tags ``vX.Y.Z+uotc.N``.

    ``stable`` is ``STABLE_TAG_RE.fullmatch``. Fork tags stay out of that regex
    so the source updater does not treat them as Nous stable releases.
    """
    found: list[str] = []
    for tag in (tags or "").splitlines():
        if stable(tag):
            found.append(tag[1:])
        elif parsed := fork_tag_version(tag):
            found.append(parsed)
    return found


def read_repo_fork_version(repo_dir: Path) -> str | None:
    """The checkout's ``hermes_cli/FORK_VERSION`` when it names a fork build, else None."""
    path = Path(repo_dir) / "hermes_cli" / _FORK_VERSION_NAME
    try:
        text = path.read_text(encoding="utf-8-sig").strip()
    except OSError:
        return None
    return text if FORK_VERSION_RE.fullmatch(text) else None
