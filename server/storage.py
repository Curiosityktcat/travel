"""私有媒体存储抽象层，本地与未来对象存储共用相对路径契约。"""

from __future__ import annotations

import hashlib
import hmac
import os
import shutil
import time
from pathlib import Path, PurePosixPath
from urllib.parse import quote


MEDIA_ROOT = Path(os.environ.get("TRAVEL_MEDIA_ROOT", "~/travel-media")).expanduser().resolve()
PART_ROOT = MEDIA_ROOT / ".uploads"


def _safe_relative(rel_path: str) -> str:
    path = PurePosixPath(rel_path.replace("\\", "/"))
    if path.is_absolute() or not path.parts or any(part in ("", ".", "..") for part in path.parts):
        raise ValueError("媒体相对路径不合法")
    return path.as_posix()


def local_path(rel_path: str) -> Path:
    return MEDIA_ROOT.joinpath(*PurePosixPath(_safe_relative(rel_path)).parts)


def save(fileobj, rel_path: str) -> str:
    destination = local_path(rel_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as output:
        shutil.copyfileobj(fileobj, output)
    return _safe_relative(rel_path)


def delete(rel_path: str) -> None:
    path = local_path(rel_path)
    if path.is_file():
        path.unlink()


def exists(rel_path: str) -> bool:
    return local_path(rel_path).is_file()


def resolve(rel_path: str) -> tuple[str | None, str | None]:
    path = local_path(rel_path)
    return ("local", str(path)) if path.is_file() else (None, None)


def write_part(upload_id: str, part_number: int, stream) -> tuple[int, str]:
    if not upload_id or "/" in upload_id or part_number < 0:
        raise ValueError("分片标识不合法")
    directory = PART_ROOT / upload_id
    directory.mkdir(parents=True, exist_ok=True)
    temporary = directory / f"{part_number}.part.tmp"
    digest = hashlib.sha256()
    size = 0
    with temporary.open("wb") as output:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
            output.write(chunk)
            size += len(chunk)
    os.replace(temporary, directory / f"{part_number}.part")
    return size, digest.hexdigest()


def delete_part(upload_id: str, part_number: int) -> None:
    part = PART_ROOT / upload_id / f"{part_number}.part"
    if part.is_file():
        part.unlink()


def checksum(rel_path: str) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    with local_path(rel_path).open("rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
            size += len(chunk)
    return size, digest.hexdigest()


def assemble_parts(upload_id: str, part_count: int, rel_path: str) -> tuple[int, str]:
    destination = local_path(rel_path)
    if destination.exists():
        raise FileExistsError("目标媒体已存在，拒绝覆盖原文件")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.{upload_id}.tmp")
    digest = hashlib.sha256()
    size = 0
    try:
        with temporary.open("wb") as output:
            for number in range(part_count):
                part = PART_ROOT / upload_id / f"{number}.part"
                if not part.is_file():
                    raise FileNotFoundError(f"缺少分片 {number}")
                with part.open("rb") as source:
                    while chunk := source.read(1024 * 1024):
                        digest.update(chunk)
                        output.write(chunk)
                        size += len(chunk)
        os.replace(temporary, destination)
    finally:
        if temporary.exists():
            temporary.unlink()
    return size, digest.hexdigest()


def cleanup_parts(upload_id: str) -> None:
    directory = PART_ROOT / upload_id
    if directory.is_dir():
        shutil.rmtree(directory)


def signed_url(rel_path: str, user_id: str, filename: str = "", inline: bool = False, expires: int | None = None) -> str:
    """把访问者写入签名，防止成员把仍有效的媒体链接转给另一账号。"""
    secret = os.environ.get("TRAVEL_SIGNING_SECRET", "")
    if not secret:
        return ""
    duration = expires or int(os.environ.get("TRAVEL_URL_EXPIRES", "600"))
    deadline = int(time.time()) + duration
    safe_path = _safe_relative(rel_path)
    disposition = "inline" if inline else "attachment"
    payload = f"{safe_path}\n{deadline}\n{disposition}\n{filename}\n{user_id}"
    signature = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"/api/media?path={quote(safe_path)}&expires={deadline}&disposition={disposition}&filename={quote(filename)}&user_id={quote(user_id)}&signature={signature}"


def verify_signature(rel_path: str, expires: int, disposition: str, filename: str, user_id: str, signature: str) -> bool:
    secret = os.environ.get("TRAVEL_SIGNING_SECRET", "")
    if not secret or expires < int(time.time()):
        return False
    try:
        safe_path = _safe_relative(rel_path)
    except ValueError:
        return False
    payload = f"{safe_path}\n{expires}\n{disposition}\n{filename}\n{user_id}"
    expected = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
