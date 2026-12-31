import io
import tarfile
import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from rq.exceptions import NoSuchJobError

from app.api.v1.studio_packages import read_archive_chunk
from app.services.archive_safety import BoundedTarInfo, MAX_TAR_METADATA_BYTES
from app.services.package_service import PackageService


def test_tar_rejects_oversized_extended_header_before_reading_payload():
    header = tarfile.TarInfo("metadata")
    header.type = tarfile.XHDTYPE
    header.size = MAX_TAR_METADATA_BYTES + 1
    with pytest.raises(tarfile.ReadError, match="metadata"):
        tarfile.open(fileobj=io.BytesIO(header.tobuf()), mode="r:", tarinfo=BoundedTarInfo)


def test_tar_accepts_regular_and_pax_long_names():
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w", format=tarfile.PAX_FORMAT) as archive:
        info = tarfile.TarInfo("a" * 120 + ".ts")
        info.size = 3
        archive.addfile(info, io.BytesIO(b"abc"))
    data.seek(0)
    with tarfile.open(fileobj=data, mode="r:", tarinfo=BoundedTarInfo) as archive:
        member = next(iter(archive))
        assert archive.extractfile(member).read() == b"abc"


class ChunkRequest:
    def __init__(self, length, chunks):
        self.headers = {} if length is None else {"content-length": length}
        self.chunks = chunks

    async def stream(self):
        for chunk in self.chunks:
            yield chunk


@pytest.mark.asyncio
@pytest.mark.parametrize("length,chunks,code", [
    (None, [], 411), ("bad", [], 400), ("33554433", [], 413),
    ("2", [b"abc"], 413), ("3", [b"ab"], 400),
])
async def test_archive_chunk_rejects_invalid_lengths(length, chunks, code):
    with pytest.raises(HTTPException) as error:
        await read_archive_chunk(ChunkRequest(length, chunks))
    assert error.value.status_code == code


@pytest.mark.asyncio
async def test_archive_chunk_accepts_split_body():
    assert await read_archive_chunk(ChunkRequest("3", [b"a", b"bc"])) == b"abc"


@pytest.mark.asyncio
async def test_dispatch_retries_missing_job_and_keeps_existing_job():
    connection = MagicMock()
    queue = MagicMock()
    job = MagicMock()
    job.get_status.return_value = "queued"
    with patch("app.services.package_service.Redis.from_url", return_value=connection), \
         patch("app.services.package_service.Queue", return_value=queue), \
         patch("app.services.package_service.Job.fetch", side_effect=[NoSuchJobError(), job]):
        sid = uuid.uuid4()
        await PackageService.ensure_verification_job(sid)
        await PackageService.ensure_verification_job(sid)
    assert queue.enqueue.call_count == 1
