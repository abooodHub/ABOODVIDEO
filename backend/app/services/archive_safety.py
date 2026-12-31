"""Bound TAR metadata before tarfile reads extended headers into memory."""
import tarfile

from app.core.config import settings

MAX_TAR_METADATA_BYTES = 64 * 1024
_EXTENDED = (tarfile.XHDTYPE, tarfile.XGLTYPE, tarfile.GNUTYPE_LONGNAME, tarfile.GNUTYPE_LONGLINK)


class BoundedTarInfo(tarfile.TarInfo):
    def _proc_member(self, archive):
        count = getattr(archive, "_abv_header_count", 0) + 1
        depth = getattr(archive, "_abv_header_depth", 0) + 1
        if count > 2 * (settings.MAX_PACKAGE_FILES + 2) or depth > 4:
            raise tarfile.ReadError("Too many or excessively nested TAR headers")
        if self.size < 0 or self.type == tarfile.GNUTYPE_SPARSE:
            raise tarfile.ReadError("Unsupported TAR member")
        if self.type in _EXTENDED and self.size > MAX_TAR_METADATA_BYTES:
            raise tarfile.ReadError("TAR metadata exceeds the allowed size")
        archive._abv_header_count = count
        archive._abv_header_depth = depth
        try:
            return super()._proc_member(archive)
        finally:
            archive._abv_header_depth = depth - 1
