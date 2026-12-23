"""Diálogo de descarga de modelos y voces de Nirvana."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


def format_size(size_bytes: int) -> str:
    """Formatea bytes en KB/MB para la lista del diálogo."""
    size = max(0, int(size_bytes))
    if size >= 1024 * 1024:
        return f"{size / (1024 * 1024):.1f} MB"
    if size >= 1024:
        return f"{size / 1024:.0f} KB"
    return f"{size} B"


class _DownloadWorker(QThread):
    progress = Signal(str, object, object)
    results_ready = Signal(list)
    failed = Signal(str)

    def __init__(
        self,
        assets: Sequence[Any],
        data_dir: Path,
        download_fn: Callable[..., Sequence[Any]],
    ) -> None:
        super().__init__()
        self._assets = list(assets)
        self._data_dir = Path(data_dir)
        self._download_fn = download_fn

    def _emit_progress(self, asset: Any, downloaded: int, total: int) -> None:
        asset_id = str(getattr(asset, "id", ""))
        self.progress.emit(asset_id, int(downloaded), int(total))

    def run(self) -> None:
        try:
            results = self._download_fn(
                self._assets,
                self._data_dir,
                progress=self._emit_progress,
            )
            self.results_ready.emit(list(results))
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class AssetDownloadDialog(QDialog):
    """Muestra los assets faltantes y descarga en un hilo aparte."""

    download_completed = Signal()

    def __init__(
        self,
        assets: Sequence[Any],
        data_dir: Path,
        download_fn: Callable[..., Sequence[Any]],
        parent: QWidget | None = None,
        *,
        optional_assets: Sequence[Any] = (),
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Modelos y voces de Nirvana")
        self.setModal(True)
        self.setMinimumWidth(620)

        self._assets = tuple(assets)
        self._optional_assets = tuple(optional_assets)
        self._data_dir = Path(data_dir)
        self._download_fn = download_fn
        self._worker: _DownloadWorker | None = None
        self._completed = False
        self._status_labels: dict[str, QLabel] = {}
        self._optional_checks: list[tuple[Any, QCheckBox]] = []
        self._row_status: dict[str, QLabel] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        if self._assets:
            intro_text = (
                "Faltan modelos necesarios para la voz o el reconocimiento "
                "de voz. Nirvana puede descargarlos ahora; se verificarán "
                "con sha256 antes de instalarlos."
            )
        else:
            intro_text = (
                "Hay modelos opcionales disponibles para descargar. Puedes "
                "incluirlos ahora; se verificarán con sha256 antes de "
                "instalarlos."
            )
        intro = QLabel(intro_text)
        intro.setWordWrap(True)
        layout.addWidget(intro)

        total = sum(int(getattr(a, "size_bytes", 0)) for a in self._assets)
        if self._assets:
            summary_text = f"Tamaño total de lo necesario: {format_size(total)}"
        else:
            summary_text = "No faltan modelos necesarios."
        self.summary_label = QLabel(summary_text)
        layout.addWidget(self.summary_label)

        self._rows_layout = QVBoxLayout()
        self._rows_layout.setSpacing(6)
        for asset in self._assets:
            self._add_asset_row(asset, optional=False)
        for asset in self._optional_assets:
            self._add_asset_row(asset, optional=True)
        layout.addLayout(self._rows_layout)

        self.progress_label = QLabel(
            "Pulsa «Descargar ahora» para iniciar la descarga."
        )
        self.progress_label.setWordWrap(True)
        layout.addWidget(self.progress_label)

        self.error_label = QLabel()
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet("color: #b42318;")
        self.error_label.hide()
        layout.addWidget(self.error_label)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.later_btn = QPushButton("Más tarde")
        self.later_btn.clicked.connect(self.reject)
        buttons.addWidget(self.later_btn)

        self.retry_btn = QPushButton("Reintentar")
        self.retry_btn.clicked.connect(self._start_download)
        self.retry_btn.hide()
        buttons.addWidget(self.retry_btn)

        self.download_btn = QPushButton("Descargar ahora")
        self.download_btn.setDefault(True)
        self.download_btn.clicked.connect(self._start_download)
        self.download_btn.setEnabled(bool(self._assets or self._optional_assets))
        buttons.addWidget(self.download_btn)
        layout.addLayout(buttons)

    #//--- construcción --------------------------------------------------//

    def _add_asset_row(self, asset: Any, *, optional: bool) -> None:
        row = QHBoxLayout()
        row.setSpacing(8)
        asset_id = str(getattr(asset, "id", ""))
        title = (
            f"{asset_id} — {format_size(int(getattr(asset, 'size_bytes', 0)))}"
            f" — {getattr(asset, 'license', '')}"
        )
        if optional:
            check = QCheckBox(f"Incluir {title} (opcional)")
            check.setChecked(False)
            self._optional_checks.append((asset, check))
            row.addWidget(check, 1)
        else:
            label = QLabel(title)
            label.setWordWrap(True)
            row.addWidget(label, 1)
        status = QLabel("Pendiente")
        status.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self._status_labels[asset_id] = status
        self._row_status[asset_id] = status
        row.addWidget(status, 0)
        self._rows_layout.addLayout(row)

    #//--- descarga ------------------------------------------------------//

    def _selected_assets(self) -> list[Any]:
        selected = list(self._assets)
        selected.extend(
            asset
            for asset, check in self._optional_checks
            if check.isChecked()
        )
        return selected

    def _set_busy(self, busy: bool) -> None:
        self.download_btn.setEnabled(
            not busy
            and not self._completed
            and bool(self._assets or self._optional_assets)
        )
        self.retry_btn.setEnabled(not busy)
        self.later_btn.setEnabled(not busy)
        for _asset, check in self._optional_checks:
            check.setEnabled(not busy)

    def _start_download(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        selected = self._selected_assets()
        if not selected:
            self.error_label.setText("No hay modelos seleccionados.")
            self.error_label.show()
            return
        self.error_label.hide()
        self.retry_btn.hide()
        self._set_busy(True)
        self.progress_label.setText("Iniciando descarga…")
        for status in self._status_labels.values():
            status.setText("En espera")

        worker = _DownloadWorker(selected, self._data_dir, self._download_fn)
        worker.progress.connect(self._on_progress)
        worker.results_ready.connect(self._on_results)
        worker.failed.connect(self._on_failed)
        worker.finished.connect(self._on_worker_finished)
        self._worker = worker
        worker.start()

    def _on_progress(
        self, asset_id: str, downloaded: int, total: int
    ) -> None:
        downloaded = max(0, int(downloaded))
        total = max(0, int(total))
        percent = int(downloaded * 100 / total) if total else 0
        self.progress_label.setText(
            f"Descargando {asset_id}: {percent}% "
            f"({format_size(downloaded)} / {format_size(total)})"
        )
        status = self._status_labels.get(asset_id)
        if status is not None:
            status.setText(
                f"Descargando… {percent}% "
                f"({format_size(downloaded)} / {format_size(total)})"
            )

    def _on_results(self, results: list[Any]) -> None:
        errors: list[str] = []
        for result in results:
            asset_id = str(getattr(result, "asset_id", ""))
            status = self._status_labels.get(asset_id)
            if bool(getattr(result, "ok", False)):
                if status is not None:
                    status.setText("Listo")
            else:
                error = str(getattr(result, "error", "Error desconocido"))
                errors.append(f"{asset_id}: {error}")
                if status is not None:
                    status.setText("Error")
        self._set_busy(False)
        if errors:
            self.error_label.setText(
                "No se pudieron descargar todos los modelos:\n"
                + "\n".join(errors)
            )
            self.error_label.show()
            self.retry_btn.show()
            self.later_btn.setText("Continuar sin modelos")
            self.progress_label.setText(
                "La descarga terminó con errores; puedes reintentar o "
                "continuar sin los modelos que faltan."
            )
            return
        self._completed = True
        self.error_label.hide()
        self.retry_btn.hide()
        self.download_btn.setEnabled(False)
        self.later_btn.setText("Cerrar")
        self.progress_label.setText("Todos los modelos están listos.")
        self.download_completed.emit()

    def _on_failed(self, message: str) -> None:
        self._set_busy(False)
        self.error_label.setText(
            f"No se pudo completar la descarga:\n{message}"
        )
        self.error_label.show()
        self.retry_btn.show()
        self.later_btn.setText("Continuar sin modelos")
        self.progress_label.setText("La descarga falló.")

    def _on_worker_finished(self) -> None:
        worker = self._worker
        self._worker = None
        if worker is not None:
            worker.deleteLater()

    def reject(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self.progress_label.setText(
                "Espera a que termine la descarga en curso…"
            )
            return
        super().reject()
