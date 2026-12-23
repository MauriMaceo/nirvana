from __future__ import annotations

import hashlib
import io
import tarfile
import zipfile
from pathlib import Path

import pytest

import nirvana.adapters.assets.downloader as downloader
from nirvana.adapters.assets.downloader import (
    Asset,
    AssetManager,
    asset_is_present,
    asset_path,
    download_asset,
    download_assets,
    load_manifest,
    missing_optional_assets,
    missing_required_assets,
    optional_assets,
    required_assets,
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _asset(
    data: bytes = b"hola",
    *,
    asset_id: str = "demo",
    archive: str = "none",
    dest: str = "voices/demo.onnx",
    required_on: tuple[str, ...] = ("linux", "windows"),
    optional: bool = False,
) -> Asset:
    return Asset(
        id=asset_id,
        kind="tts-voice",
        engine="piper",
        url="https://example.invalid/demo",
        archive=archive,
        sha256=_sha(data),
        size_bytes=len(data),
        dest=dest,
        license="CC-BY-4.0",
        required_on=required_on,
        optional=optional,
    )


class FakeResponse:
    def __init__(self, data: bytes) -> None:
        self._buffer = io.BytesIO(data)
        self.closed = False

    def read(self, size: int = -1) -> bytes:
        return self._buffer.read(size)

    def close(self) -> None:
        self.closed = True


def test_load_manifest_validates_schema(tmp_path: Path):
    manifest = tmp_path / "assets.toml"
    manifest.write_text(
        '''
[[assets]]
id = "voz"
kind = "tts-voice"
engine = "piper"
url = "https://example.invalid/voz.onnx"
archive = "none"
sha256 = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
size_bytes = 12
dest = "voices/voz.onnx"
license = "CC-BY-4.0"
required_on = ["linux", "windows"]
''',
        encoding="utf-8",
    )
    assets = load_manifest(manifest)
    assert len(assets) == 1
    assert assets[0].id == "voz"
    assert assets[0].required_on == ("linux", "windows")
    assert assets[0].optional is False

    manifest.write_text(
        '''
[[assets]]
id = "malo"
kind = "tts-voice"
engine = "piper"
url = "https://example.invalid/voz.onnx"
archive = "none"
sha256 = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
size_bytes = 12
dest = "../fuera.onnx"
license = "CC-BY-4.0"
''',
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load_manifest(manifest)


def test_seleccion_de_faltantes_por_plataforma(tmp_path: Path):
    required = _asset(dest="voices/req.onnx")
    optional = _asset(
        dest="models/opt.onnx",
        asset_id="opt",
        optional=True,
        required_on=(),
    )
    assets = (required, optional)
    assert required_assets(assets, platform="linux") == (required,)
    assert optional_assets(assets) == (optional,)
    assert missing_required_assets(
        assets, tmp_path / "data", platform="linux"
    ) == (required,)
    assert missing_optional_assets(assets, tmp_path / "data") == (optional,)

    target = asset_path(required, tmp_path / "data")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"hola")
    assert not missing_required_assets(
        assets, tmp_path / "data", platform="linux"
    )
    assert missing_optional_assets(assets, tmp_path / "data") == (optional,)
    assert required_assets(assets, platform="macos") == ()


def test_descarga_ok_verifica_sha_y_es_idempotente(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    data = b"contenido-onnx"
    asset = _asset(data)
    calls = {"n": 0}

    def fake_urlopen(url, timeout=60):
        calls["n"] += 1
        return FakeResponse(data)

    monkeypatch.setattr(downloader.urllib.request, "urlopen", fake_urlopen)
    result = download_asset(asset, tmp_path / "data")
    assert result.ok is True
    assert result.downloaded is True
    assert result.path == tmp_path / "data" / "voices" / "demo.onnx"
    assert result.path.read_bytes() == data
    assert calls["n"] == 1
    assert asset_is_present(asset, tmp_path / "data") is True
    if target_mode := (result.path.stat().st_mode & 0o777):
        assert target_mode == 0o600

    second = download_asset(asset, tmp_path / "data")
    assert second.ok is True
    assert second.downloaded is False
    assert calls["n"] == 1


def test_sha256_incorrecto_no_deja_archivo_ni_lanza(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    expected_data = b"contenido-bueno"
    wrong_data = b"X" * len(expected_data)
    asset = _asset(expected_data)
    calls = {"n": 0}

    def fake_urlopen(url, timeout=60):
        calls["n"] += 1
        return FakeResponse(wrong_data)

    monkeypatch.setattr(downloader.urllib.request, "urlopen", fake_urlopen)
    result = download_asset(asset, tmp_path / "data")
    assert result.ok is False
    assert "sha256" in result.error.lower()
    assert not asset_path(asset, tmp_path / "data").exists()
    assert not list((tmp_path / "data").rglob("*.part"))


def test_fallo_de_red_reintenta_una_vez(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    data = b"reintento-ok"
    asset = _asset(data)
    calls = {"n": 0}

    def flaky_urlopen(url, timeout=60):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("red caída")
        return FakeResponse(data)

    monkeypatch.setattr(downloader.urllib.request, "urlopen", flaky_urlopen)
    result = download_asset(asset, tmp_path / "data")
    assert result.ok is True
    assert calls["n"] == 2
    assert result.path.read_bytes() == data


def test_fallo_de_red_persistente_devuelve_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    asset = _asset(b"no-llega")
    calls = {"n": 0}

    def broken_urlopen(url, timeout=60):
        calls["n"] += 1
        raise OSError("sin red")

    monkeypatch.setattr(downloader.urllib.request, "urlopen", broken_urlopen)
    result = download_asset(asset, tmp_path / "data")
    assert result.ok is False
    assert calls["n"] == 2
    assert "no se pudo descargar" in result.error.lower()
    assert not asset_path(asset, tmp_path / "data").exists()


def test_descarga_y_descomprime_zip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("paquete/uno.txt", "uno")
        zf.writestr("paquete/sub/dos.txt", "dos")
    data = buffer.getvalue()
    asset = _asset(
        data,
        asset_id="vosk",
        archive="zip",
        dest="models/vosk-demo",
    )
    monkeypatch.setattr(
        downloader.urllib.request,
        "urlopen",
        lambda url, timeout=60: FakeResponse(data),
    )
    progress: list[tuple[str, int, int]] = []
    result = download_asset(
        asset,
        tmp_path / "data",
        progress=lambda a, d, t: progress.append((a.id, d, t)),
    )
    assert result.ok is True
    final = tmp_path / "data" / "models" / "vosk-demo"
    assert (final / "uno.txt").read_text(encoding="utf-8") == "uno"
    assert (final / "sub" / "dos.txt").read_text(encoding="utf-8") == "dos"
    assert asset_is_present(asset, tmp_path / "data") is True
    assert progress
    assert progress[-1][1] == len(data)
    if final_mode := (final.stat().st_mode & 0o777):
        assert final_mode == 0o700


def test_descarga_y_descomprime_tar_bz2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:bz2") as tf:
        for name, content in (
            ("nemo/encoder.int8.onnx", b"encoder"),
            ("nemo/tokens.txt", b"tokens"),
        ):
            info = tarfile.TarInfo(name)
            info.size = len(content)
            tf.addfile(info, io.BytesIO(content))
    data = buffer.getvalue()
    asset = _asset(
        data,
        asset_id="nemo",
        archive="tar.bz2",
        dest="models/nemo-demo",
    )
    monkeypatch.setattr(
        downloader.urllib.request,
        "urlopen",
        lambda url, timeout=60: FakeResponse(data),
    )
    result = download_asset(asset, tmp_path / "data")
    assert result.ok is True
    final = tmp_path / "data" / "models" / "nemo-demo"
    assert (final / "encoder.int8.onnx").read_bytes() == b"encoder"
    assert (final / "tokens.txt").read_bytes() == b"tokens"


def test_descompresion_fallida_devuelve_error_sin_romper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    data = b"esto-no-es-un-zip"
    asset = _asset(
        data,
        asset_id="roto",
        archive="zip",
        dest="models/roto",
    )
    monkeypatch.setattr(
        downloader.urllib.request,
        "urlopen",
        lambda url, timeout=60: FakeResponse(data),
    )
    result = download_asset(asset, tmp_path / "data")
    assert result.ok is False
    assert "no se pudo instalar" in result.error.lower()
    assert not asset_path(asset, tmp_path / "data").exists()


def test_download_assets_omite_presentes_y_manager(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    data = b"voz"
    asset = _asset(data)
    monkeypatch.setattr(
        downloader.urllib.request,
        "urlopen",
        lambda url, timeout=60: FakeResponse(data),
    )
    results = download_assets([asset], tmp_path / "data")
    assert len(results) == 1 and results[0].ok is True

    manager = AssetManager(
        assets=(asset,), data_dir=tmp_path / "data", platform="linux"
    )
    assert manager.missing_required() == ()
    assert manager.missing_optional() == ()
    second = manager.install([asset])
    assert second[0].ok is True
    assert second[0].downloaded is False


def test_manifiesto_empaquetado_es_valido():
    from nirvana.adapters.assets.downloader import default_manifest_path

    manifest = default_manifest_path()
    assert manifest.exists()
    assets = load_manifest(manifest)
    by_id = {asset.id: asset for asset in assets}
    assert "vosk-small-es" in by_id
    assert "nemo-es-int8" in by_id
    assert by_id["nemo-es-int8"].optional is True
    assert by_id["vosk-small-es"].required_on == ("windows", "linux")
    voices = [asset for asset in assets if asset.kind == "tts-voice"]
    assert len(voices) == 6
    assert all(asset.archive == "none" for asset in voices)
    for asset in assets:
        assert len(asset.sha256) == 64
        assert asset.size_bytes > 0
        assert asset.url.startswith("https://")
        assert asset.license


def test_manager_usa_fallback_de_repo_en_desarrollo(tmp_path: Path):
    data = b"voz-local"
    asset = _asset(data, dest="voices/demo.onnx")
    fallback = tmp_path / "repo"
    target = fallback / "voices" / "demo.onnx"
    target.parent.mkdir(parents=True)
    target.write_bytes(data)
    manager = AssetManager(
        assets=(asset,), data_dir=tmp_path / "data", fallback_dir=fallback
    )
    assert manager.missing_required() == ()
    assert manager.missing_optional() == ()
    target.write_bytes(b"otra-cosa")
    assert manager.missing_required() == (asset,)
