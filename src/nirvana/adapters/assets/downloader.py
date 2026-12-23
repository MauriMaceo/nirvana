"""Descargador de modelos y voces descargables de Nirvana.

Implementa la política de design.md §5.2 con la biblioteca estándar:
selección pura de faltantes, descarga en streaming a ``*.part``,
verificación sha256, descompresión zip/tar.bz2 y renombrado atómico.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import sys
import tarfile
import tempfile
import tomllib
import urllib.request
import uuid
import zipfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

CHUNK_SIZE = 1024 * 1024
ARCHIVE_KINDS = ("zip", "tar.bz2", "none")
ASSET_KINDS = ("stt", "tts-voice")
NETWORK_ATTEMPTS = 2

ProgressCallback = Callable[["Asset", int, int], None]


@dataclass(frozen=True, slots=True)
class Asset:
    """Entrada validada del manifiesto de descargas."""

    id: str
    kind: str
    engine: str
    url: str
    archive: str
    sha256: str
    size_bytes: int
    dest: str
    license: str
    required_on: tuple[str, ...] = ()
    optional: bool = False


@dataclass(frozen=True, slots=True)
class DownloadResult:
    """Resultado de intentar instalar un asset."""

    asset_id: str
    ok: bool
    path: Path | None = None
    error: str = ""
    downloaded: bool = False
    bytes_downloaded: int = 0


def default_manifest_path() -> Path:
    #//El manifiesto viaja como package-data junto al catálogo de voces//
    return Path(__file__).resolve().parents[2] / "data" / "assets.toml"


def platform_key(platform: str | None = None) -> str:
    #//Normaliza sys.platform a los nombres usados en el manifiesto//
    value = (platform or sys.platform).lower()
    if value.startswith("win"):
        return "windows"
    if value.startswith("linux"):
        return "linux"
    if value in ("darwin", "macos") or value.startswith("mac"):
        return "macos"
    return value


def _validate_dest(dest: str) -> str:
    raw = (dest or "").replace("\\", "/")
    path = PurePosixPath(raw)
    if (
        not raw
        or path.is_absolute()
        or ".." in path.parts
        or (path.parts and ":" in path.parts[0])
    ):
        raise ValueError(f"dest inválido en el manifiesto: {dest!r}")
    return str(path)


def _parse_asset(raw: Any, index: int) -> Asset:
    if not isinstance(raw, dict):
        raise ValueError(f"Asset #{index} no es una tabla TOML")
    asset_id = str(raw.get("id", "")).strip()
    if not asset_id:
        raise ValueError(f"Asset #{index} sin id")
    kind = str(raw.get("kind", "")).strip()
    if kind not in ASSET_KINDS:
        raise ValueError(f"Asset {asset_id!r}: kind inválido: {kind!r}")
    engine = str(raw.get("engine", "")).strip()
    if not engine:
        raise ValueError(f"Asset {asset_id!r}: engine vacío")
    url = str(raw.get("url", "")).strip()
    if not url.startswith(("http://", "https://")):
        raise ValueError(f"Asset {asset_id!r}: URL no válida: {url!r}")
    archive = str(raw.get("archive", "")).strip()
    if archive not in ARCHIVE_KINDS:
        raise ValueError(f"Asset {asset_id!r}: archive inválido: {archive!r}")
    sha256 = str(raw.get("sha256", "")).strip().lower()
    if len(sha256) != 64 or any(c not in "0123456789abcdef" for c in sha256):
        raise ValueError(f"Asset {asset_id!r}: sha256 inválido")
    size_raw = raw.get("size_bytes")
    if (
        not isinstance(size_raw, int)
        or isinstance(size_raw, bool)
        or size_raw <= 0
    ):
        raise ValueError(f"Asset {asset_id!r}: size_bytes inválido")
    dest = _validate_dest(str(raw.get("dest", "")).strip())
    license_name = str(raw.get("license", "")).strip()
    if not license_name:
        raise ValueError(f"Asset {asset_id!r}: license vacía")
    required_raw = raw.get("required_on", [])
    if not isinstance(required_raw, list) or not all(
        isinstance(item, str) and item.strip() for item in required_raw
    ):
        raise ValueError(f"Asset {asset_id!r}: required_on inválido")
    optional = raw.get("optional", False)
    if not isinstance(optional, bool):
        raise ValueError(f"Asset {asset_id!r}: optional debe ser booleano")
    return Asset(
        id=asset_id,
        kind=kind,
        engine=engine,
        url=url,
        archive=archive,
        sha256=sha256,
        size_bytes=size_raw,
        dest=dest,
        license=license_name,
        required_on=tuple(item.strip() for item in required_raw),
        optional=optional,
    )


def load_manifest(path: Path | None = None) -> tuple[Asset, ...]:
    """Carga y valida el manifiesto TOML de assets descargables."""
    manifest_path = Path(path) if path is not None else default_manifest_path()
    data = tomllib.loads(manifest_path.read_text(encoding="utf-8"))
    raw_assets = data.get("assets")
    if not isinstance(raw_assets, list) or not raw_assets:
        raise ValueError("El manifiesto debe declarar [[assets]]")
    assets: list[Asset] = []
    seen: set[str] = set()
    for index, raw in enumerate(raw_assets, start=1):
        asset = _parse_asset(raw, index)
        if asset.id in seen:
            raise ValueError(f"Asset duplicado en el manifiesto: {asset.id!r}")
        seen.add(asset.id)
        assets.append(asset)
    return tuple(assets)


def asset_path(asset: Asset, data_dir: Path) -> Path:
    """Resuelve el destino final del asset bajo ``data_dir``."""
    dest = PurePosixPath(_validate_dest(asset.dest))
    root = Path(data_dir)
    path = root.joinpath(*dest.parts)
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError(f"Destino fuera de data_dir: {asset.dest!r}") from exc
    return path


def _marker_path(asset: Asset, data_dir: Path) -> Path:
    final = asset_path(asset, data_dir)
    return final.parent / f".{final.name}.sha256"


def sha256_file(path: Path) -> str:
    """Calcula el sha256 de un archivo leyendo por bloques."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def asset_is_present(asset: Asset, data_dir: Path) -> bool:
    """True si el asset ya está instalado y su integridad cuadra."""
    final = asset_path(asset, data_dir)
    if asset.archive == "none":
        if not final.is_file():
            return False
        try:
            return sha256_file(final) == asset.sha256
        except OSError:
            return False
    if not final.is_dir():
        return False
    try:
        marker = _marker_path(asset, data_dir).read_text(encoding="utf-8")
    except OSError:
        return False
    return marker.strip().lower() == asset.sha256


def required_assets(
    assets: Sequence[Asset], platform: str | None = None
) -> tuple[Asset, ...]:
    plat = platform_key(platform)
    return tuple(
        asset
        for asset in assets
        if not asset.optional and plat in asset.required_on
    )


def optional_assets(assets: Sequence[Asset]) -> tuple[Asset, ...]:
    return tuple(asset for asset in assets if asset.optional)


def missing_assets(
    assets: Sequence[Asset],
    data_dir: Path,
    *,
    platform: str | None = None,
    include_optional: bool = False,
) -> tuple[Asset, ...]:
    """Assets que faltan y aplican a la plataforma actual."""
    plat = platform_key(platform)
    selected: list[Asset] = []
    for asset in assets:
        if asset.optional:
            if not include_optional:
                continue
        elif plat not in asset.required_on:
            continue
        if not asset_is_present(asset, data_dir):
            selected.append(asset)
    return tuple(selected)


def missing_required_assets(
    assets: Sequence[Asset],
    data_dir: Path,
    *,
    platform: str | None = None,
) -> tuple[Asset, ...]:
    return missing_assets(
        assets, data_dir, platform=platform, include_optional=False
    )


def missing_optional_assets(
    assets: Sequence[Asset], data_dir: Path
) -> tuple[Asset, ...]:
    return tuple(
        asset
        for asset in optional_assets(assets)
        if not asset_is_present(asset, data_dir)
    )


def _chmod(path: Path, mode: int) -> None:
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def _remove_path(path: Path) -> None:
    try:
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink(missing_ok=True)
    except OSError:
        pass


def _secure_tree(root: Path) -> None:
    if root.is_file():
        _chmod(root, 0o600)
        return
    _chmod(root, 0o700)
    for current, dirs, files in os.walk(root):
        base = Path(current)
        for name in dirs:
            _chmod(base / name, 0o700)
        for name in files:
            _chmod(base / name, 0o600)


def _safe_member_name(name: str) -> PurePosixPath:
    raw = (name or "").replace("\\", "/")
    path = PurePosixPath(raw)
    if (
        not raw
        or path.is_absolute()
        or ".." in path.parts
        or (path.parts and ":" in path.parts[0])
    ):
        raise ValueError(f"Ruta insegura en el archivo comprimido: {name!r}")
    return path


def _extract_zip(archive: Path, destination: Path) -> None:
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            _safe_member_name(info.filename)
            mode = (info.external_attr >> 16) & 0o170000
            if mode == 0o120000:
                raise ValueError("El zip contiene un enlace simbólico")
        zf.extractall(destination)


def _extract_tar_bz2(archive: Path, destination: Path) -> None:
    with tarfile.open(archive, "r:bz2") as tf:
        members = []
        for member in tf.getmembers():
            if member.issym() or member.islnk() or member.isdev() or member.isfifo():
                raise ValueError("El tar contiene enlaces o dispositivos")
            if not (member.isfile() or member.isdir()):
                raise ValueError("El tar contiene entradas no soportadas")
            _safe_member_name(member.name)
            members.append(member)
        if hasattr(tarfile, "data_filter"):
            tf.extractall(destination, members=members, filter="data")
        else:
            tf.extractall(destination, members=members)


def _replace_path(source: Path, final: Path) -> None:
    #//Renombrado atómico; si existe destino se aparta y se restaura al fallar//
    final.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not final.exists() and not final.is_symlink():
        os.replace(source, final)
        return
    backup = final.with_name(f".{final.name}.old-{uuid.uuid4().hex[:8]}")
    os.replace(final, backup)
    try:
        os.replace(source, final)
    except Exception:
        try:
            os.replace(backup, final)
        except OSError:
            pass
        raise
    else:
        _remove_path(backup)


def _install_archive(asset: Asset, archive: Path, data_dir: Path) -> Path:
    final = asset_path(asset, data_dir)
    final.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    staging = Path(
        tempfile.mkdtemp(prefix=f".{final.name}-", dir=str(final.parent))
    )
    _chmod(staging, 0o700)
    try:
        extract_root = staging / "content"
        extract_root.mkdir(mode=0o700)
        if asset.archive == "zip":
            _extract_zip(archive, extract_root)
        else:
            _extract_tar_bz2(archive, extract_root)
        entries = list(extract_root.iterdir())
        if not entries:
            raise ValueError("El archivo comprimido está vacío")
        source = (
            entries[0]
            if len(entries) == 1 and entries[0].is_dir()
            else extract_root
        )
        _secure_tree(source)
        _replace_path(source, final)
        _secure_tree(final)
    finally:
        _remove_path(staging)
    marker = _marker_path(asset, data_dir)
    tmp_marker = marker.with_name(f".{marker.name}.tmp")
    tmp_marker.write_text(asset.sha256 + "\n", encoding="utf-8")
    _chmod(tmp_marker, 0o600)
    os.replace(tmp_marker, marker)
    return final


def _download_once(
    asset: Asset, part: Path, progress: ProgressCallback | None
) -> tuple[str, int]:
    digest = hashlib.sha256()
    downloaded = 0
    total = asset.size_bytes
    if progress is not None:
        try:
            progress(asset, 0, total)
        except Exception:
            pass
    with part.open("wb") as handle:
        response = urllib.request.urlopen(asset.url, timeout=60)
        try:
            while True:
                chunk = response.read(CHUNK_SIZE)
                if not chunk:
                    break
                data = bytes(chunk)
                digest.update(data)
                handle.write(data)
                downloaded += len(data)
                if progress is not None:
                    try:
                        progress(asset, downloaded, total)
                    except Exception:
                        pass
        finally:
            close = getattr(response, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass
    return digest.hexdigest(), downloaded


def _fetch_with_retry(
    asset: Asset, part: Path, progress: ProgressCallback | None
) -> DownloadResult | tuple[str, int]:
    last_error = ""
    for attempt in range(NETWORK_ATTEMPTS):
        try:
            digest, size = _download_once(asset, part, progress)
            return digest, size
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            _remove_path(part)
            if attempt + 1 < NETWORK_ATTEMPTS:
                continue
    return DownloadResult(
        asset_id=asset.id,
        ok=False,
        error=f"No se pudo descargar {asset.id}: {last_error}",
    )


def download_asset(
    asset: Asset,
    data_dir: Path,
    *,
    progress: ProgressCallback | None = None,
) -> DownloadResult:
    """Descarga e instala un asset; devuelve error sin lanzar."""
    final = asset_path(asset, data_dir)
    if asset_is_present(asset, data_dir):
        return DownloadResult(asset_id=asset.id, ok=True, path=final)

    root = Path(data_dir)
    try:
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        final.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    except OSError as exc:
        return DownloadResult(
            asset_id=asset.id,
            ok=False,
            error=f"No se pudo preparar {root}: {exc}",
        )

    if asset.archive == "none":
        part = final.with_name(f"{final.name}.part")
    else:
        part = root / f".{asset.id}.part"
    _remove_path(part)

    result = _fetch_with_retry(asset, part, progress)
    if isinstance(result, DownloadResult):
        return result
    digest, size = result
    if size != asset.size_bytes:
        _remove_path(part)
        return DownloadResult(
            asset_id=asset.id,
            ok=False,
            error=(
                f"Tamaño incorrecto para {asset.id}: se esperaban "
                f"{asset.size_bytes} bytes y llegaron {size}."
            ),
            bytes_downloaded=size,
        )
    if digest != asset.sha256:
        _remove_path(part)
        return DownloadResult(
            asset_id=asset.id,
            ok=False,
            error=f"sha256 incorrecto para {asset.id}.",
            bytes_downloaded=size,
        )

    try:
        if asset.archive == "none":
            _chmod(part, 0o600)
            os.replace(part, final)
            installed = final
        else:
            installed = _install_archive(asset, part, root)
    except Exception as exc:
        _remove_path(part)
        return DownloadResult(
            asset_id=asset.id,
            ok=False,
            error=f"No se pudo instalar {asset.id}: {exc}",
            bytes_downloaded=size,
        )
    finally:
        _remove_path(part)
    return DownloadResult(
        asset_id=asset.id,
        ok=True,
        path=installed,
        downloaded=True,
        bytes_downloaded=size,
    )


def download_assets(
    assets: Sequence[Asset],
    data_dir: Path,
    *,
    progress: ProgressCallback | None = None,
    stop_event: Any = None,
) -> list[DownloadResult]:
    """Instala los assets indicados; los ya presentes se omiten."""
    results: list[DownloadResult] = []
    for asset in assets:
        if stop_event is not None and getattr(stop_event, "is_set", lambda: False)():
            results.append(
                DownloadResult(
                    asset_id=asset.id,
                    ok=False,
                    error=f"Descarga cancelada antes de {asset.id}.",
                )
            )
            continue
        results.append(download_asset(asset, data_dir, progress=progress))
    return results


def download_missing(
    assets: Sequence[Asset],
    data_dir: Path,
    *,
    platform: str | None = None,
    include_optional: bool = False,
    progress: ProgressCallback | None = None,
) -> list[DownloadResult]:
    selected = missing_assets(
        assets,
        data_dir,
        platform=platform,
        include_optional=include_optional,
    )
    return download_assets(selected, data_dir, progress=progress)


def _fallback_asset_present(asset: Asset, root: Path) -> bool:
    #//En desarrollo se reutilizan modelos/voces ya presentes en el repo//
    try:
        candidate = asset_path(asset, root)
    except ValueError:
        return False
    if asset.archive == "none":
        if not candidate.is_file():
            return False
        try:
            return sha256_file(candidate) == asset.sha256
        except OSError:
            return False
    try:
        return candidate.is_dir() and any(candidate.iterdir())
    except OSError:
        return False


@dataclass
class AssetManager:
    """Fachada de assets que consume el composition root y la UI."""

    assets: tuple[Asset, ...]
    data_dir: Path
    platform: str | None = None
    fallback_dir: Path | None = None

    @classmethod
    def from_manifest(
        cls,
        manifest_path: Path | None = None,
        data_dir: Path | None = None,
        platform: str | None = None,
    ) -> "AssetManager":
        from ... import config

        fallback: Path | None = None
        if data_dir is None and not config.is_frozen_build():
            fallback = config._development_root()
        resolved_data_dir = (
            Path(data_dir) if data_dir is not None else config.default_data_dir()
        )
        return cls(
            assets=load_manifest(manifest_path),
            data_dir=resolved_data_dir,
            platform=platform,
            fallback_dir=fallback,
        )

    def _is_present(self, asset: Asset) -> bool:
        if asset_is_present(asset, self.data_dir):
            return True
        return self.fallback_dir is not None and _fallback_asset_present(
            asset, self.fallback_dir
        )

    def required(self) -> tuple[Asset, ...]:
        return required_assets(self.assets, self.platform)

    def missing_required(self) -> tuple[Asset, ...]:
        return tuple(
            asset
            for asset in self.assets
            if not asset.optional
            and (self.platform or platform_key()) in asset.required_on
            and not self._is_present(asset)
        )

    def missing_optional(self) -> tuple[Asset, ...]:
        return tuple(
            asset
            for asset in optional_assets(self.assets)
            if not self._is_present(asset)
        )

    def install(
        self,
        assets: Sequence[Asset],
        *,
        progress: ProgressCallback | None = None,
        stop_event: Any = None,
    ) -> list[DownloadResult]:
        return download_assets(
            assets,
            self.data_dir,
            progress=progress,
            stop_event=stop_event,
        )
