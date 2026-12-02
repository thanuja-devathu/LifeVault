"""Runtime settings, storage usage and About information."""

from __future__ import annotations

from contextlib import ExitStack
from datetime import UTC, datetime
from tempfile import TemporaryFile
from typing import Any

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from app.api.deps import ContainerDep
from app.core.errors import ValidationFailed
from app.schemas.common import ApiModel
from app.schemas.system import AboutInfo, SettingsPatchResponse, StorageInfo
from app.services.backup_service import write_backup
from app.storage.file_store import CHUNK

router = APIRouter(prefix="/settings", tags=["settings"])


class SettingsPatch(ApiModel):
    """Partial settings update keyed by group; omitted groups and keys are left unchanged."""

    general: dict[str, Any] | None = None
    indexing: dict[str, Any] | None = None
    storage: dict[str, Any] | None = None


@router.get("")
def get_settings(container: ContainerDep) -> dict[str, dict[str, Any]]:
    return container.settings.as_nested()


@router.patch("", response_model=SettingsPatchResponse)
def patch_settings(container: ContainerDep, body: SettingsPatch) -> SettingsPatchResponse:
    partial = {group: values for group, values in body.model_dump().items() if values}
    if not partial:
        raise ValidationFailed("No settings provided")
    reindex, warnings = container.settings.patch(partial)
    return SettingsPatchResponse(
        settings=container.settings.as_nested(), reindex_required=reindex, warnings=warnings
    )


@router.get("/storage", response_model=StorageInfo)
def storage(container: ContainerDep) -> StorageInfo:
    return container.system_info.storage_info()


@router.get(
    "/backup",
    response_class=StreamingResponse,
    responses={200: {"content": {"application/zip": {}}}},
)
def backup(container: ContainerDep) -> StreamingResponse:
    database = container.env.database_path
    if database is None:
        raise ValidationFailed("Backup requires a file-based SQLite database.")
    with ExitStack() as cleanup:
        archive = cleanup.enter_context(TemporaryFile(dir=container.files.temp_dir))
        write_backup(database, container.files, archive)
        size = archive.tell()
        archive.seek(0)
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%SZ")
        response = StreamingResponse(
            iter(lambda: archive.read(CHUNK), b""),
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="lifevault-backup-{stamp}.zip"',
                "Content-Length": str(size),
                "Cache-Control": "no-store",
            },
        )
        response.background = BackgroundTask(cleanup.pop_all().close)
        return response


@router.get("/about", response_model=AboutInfo)
def about(container: ContainerDep) -> AboutInfo:
    return container.system_info.about()
