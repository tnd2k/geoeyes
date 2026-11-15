"""Partial reads of NISAR HDF5 products on ASF: a seekable file object over HTTP range requests (Earthdata login
from ``_netrc`` / ``.netrc``), so that h5py reads only the chunks of a window (~55 MB for a 15 x 9 km window of a
6-11 GB GSLC)."""
from __future__ import annotations

import netrc
import os
from pathlib import Path

from geoeyes.core.errors import DataError

BLOCK = 4 * 1024 * 1024
RETRIES = 6                         # ~10 min of pauses in all before a read gives up
URS = "urs.earthdata.nasa.gov"


def earthdata_credentials() -> tuple[str, str]:
    """(user, password) of urs.earthdata.nasa.gov from the user's netrc."""
    home = Path(os.environ.get("USERPROFILE") or os.environ.get("HOME") or "~").expanduser()
    for name in ("_netrc", ".netrc"):
        p = home / name
        if p.exists():
            auth = netrc.netrc(str(p)).authenticators(URS)
            if auth:
                return auth[0], auth[2]
    raise DataError(f"NISAR download needs an Earthdata login: add 'machine {URS} login ... password ...' to "
                    f"{home / '_netrc'}")


def retry(fn, *args, tries: int = RETRIES, **kw):
    """``fn(*args, **kw)`` again after a dropped connection or a DNS failure, with a growing pause (an ASF search
    failed this way on HCMC 2026-11-15)."""
    import time

    import requests
    for k in range(tries):
        try:
            return fn(*args, **kw)
        except (requests.ConnectionError, requests.Timeout, ConnectionError, TimeoutError):
            if k == tries - 1:
                raise
            time.sleep(min(10 * 2 ** k, 300))


def session():
    """An ASF session authenticated with the Earthdata login."""
    import asf_search as asf
    user, pw = earthdata_credentials()
    return asf.ASFSession().auth_with_creds(user, pw)


class RangeFile:
    """Read-only, seekable view of a remote file through HTTP range requests (blocks of ``BLOCK`` bytes, cached)."""

    def __init__(self, url: str, sess, size: int | None = None):
        self.base, self.url, self.s, self.pos, self.cache, self.nbytes = url, url, sess, 0, {}, 0
        self.size = size if size is not None else self._resolve()

    def _resolve(self) -> int:
        r = self.s.get(self.base, headers={"Range": "bytes=0-0"}, allow_redirects=True, timeout=120)
        r.raise_for_status()
        self.url = r.url                                   # the signed URL after the redirects
        return int(r.headers["Content-Range"].split("/")[1])

    def _get(self, a: int, b: int, tries: int = RETRIES):
        """One range request; a dropped connection or a DNS failure is retried with a growing pause (HCMC
        2026-11-15: 'Remote end closed connection' after 9 of 11 dates)."""
        import time

        import requests
        for k in range(tries):
            try:
                return self.s.get(self.url, headers={"Range": f"bytes={a}-{b}"}, timeout=300)
            except (requests.ConnectionError, requests.Timeout):
                if k == tries - 1:
                    raise
                time.sleep(min(10 * 2 ** k, 300))

    def _block(self, k: int) -> bytes:
        if k not in self.cache:
            a, b = k * BLOCK, min((k + 1) * BLOCK, self.size) - 1
            r = self._get(a, b)
            if r.status_code in (401, 403):                 # the signed URL expired: sign again
                self._resolve()
                r = self._get(a, b)
            r.raise_for_status()
            self.cache[k] = r.content
            self.nbytes += len(r.content)
        return self.cache[k]

    def read(self, n: int = -1) -> bytes:
        n = self.size - self.pos if n < 0 else max(0, min(n, self.size - self.pos))
        out, p = [], self.pos
        while n > 0:
            k, off = divmod(p, BLOCK)
            take = self._block(k)[off:off + n]
            out.append(take)
            p += len(take)
            n -= len(take)
        self.pos = p
        return b"".join(out)

    def readinto(self, b) -> int:
        data = self.read(len(b))
        b[:len(data)] = data
        return len(data)

    def seek(self, off: int, whence: int = 0) -> int:
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos

    def tell(self) -> int:
        return self.pos

    def seekable(self) -> bool:
        return True

    def readable(self) -> bool:
        return True

    def close(self) -> None:
        self.cache.clear()
