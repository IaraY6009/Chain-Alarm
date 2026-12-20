"""GitHub Releases 기반 자체 업데이트."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

API_URL = "https://api.github.com/repos/IaraY6009/Chain-Alarm/releases/latest"
ASSET = "ChainAlarm.exe"


@dataclass
class Release:
    version: str
    url: str
    size: int = 0
    sha256: str | None = None  # GitHub가 제공하는 파일 해시(없으면 확인 생략)


def parse_version(tag: str) -> tuple[int, int, int]:
    parts = tag.strip().lstrip("vV").split(".")
    nums = [int(p) for p in parts[:3]]
    return tuple(nums + [0] * (3 - len(nums)))  # type: ignore[return-value]


def _http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "ChainAlarm-Updater",
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.read()


def check(current: str, fetch: Callable[[str], bytes] = _http_get) -> Release | None:
    try:
        doc = json.loads(fetch(API_URL))
        tag = doc["tag_name"]
        if parse_version(tag) <= parse_version(current):
            return None
        for a in doc.get("assets", []):
            if a.get("name") == ASSET:
                digest = a.get("digest") or ""
                sha = digest[7:].lower() if isinstance(digest, str) and digest.startswith("sha256:") else None
                return Release(tag.lstrip("vV"), a["browser_download_url"], int(a.get("size") or 0), sha)
    except Exception:  # 네트워크/형식 오류는 "확인 실패"로 조용히 처리
        return None
    return None


def apply(rel: Release, exe: Path, fetch: Callable[[str], bytes] = _http_get,
          before_swap: Callable[[], None] | None = None) -> None:
    """내려받아 확인한 뒤 before_swap(엔진 정지/저장)을 부르고 exe를 바꿔 새 버전을 실행한다."""
    exe = Path(exe)
    new = exe.with_name(exe.name + ".new")
    old = exe.with_name(exe.name + ".old")
    data = fetch(rel.url)
    if not data:
        raise RuntimeError("내려받은 파일이 비어 있습니다.")
    if data[:2] != b"MZ" or (rel.size and len(data) != rel.size) or \
            (rel.sha256 and hashlib.sha256(data).hexdigest() != rel.sha256):
        raise RuntimeError("내려받은 파일이 올바른 실행 파일이 아닙니다. 잠시 후 다시 시도하세요.")
    with open(new, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())  # 교체 직후 전원이 꺼져도 잘린 exe가 남지 않게
    if before_swap:
        before_swap()
    if old.exists():
        old.unlink()
    os.replace(exe, old)  # 실행 중인 exe도 이름 변경은 가능
    try:
        os.replace(new, exe)
    except OSError:
        os.replace(old, exe)
        raise
    # PyInstaller onefile: 새 exe가 옛 프로세스의 압축 해제 폴더(_MEI)를 재사용하지 않도록 한다.
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    subprocess.Popen([str(exe)], env=env)


def cleanup_old(exe: Path) -> None:
    for suffix in (".old", ".new"):
        try:
            Path(str(exe) + suffix).unlink(missing_ok=True)
        except OSError:
            pass


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))
