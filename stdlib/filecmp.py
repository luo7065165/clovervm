"""Compare files and groups of files using POSIX string paths."""

import io
import os
import stat


__all__ = ["clear_cache", "cmp", "cmpfiles"]

_BUFSIZE = 8192
_cache = {}


def clear_cache():
    """Clear cached content comparison results."""
    _cache.clear()


def _signature(path):
    if not isinstance(path, str):
        raise TypeError("filecmp requires string paths")
    # The native stat wrapper passes the UTF-8 path to a C string API.
    if str.find(path, "\x00") != -1:
        raise ValueError("embedded null character in path")
    info = os.stat(path)
    return (stat.S_IFMT(info[stat.ST_MODE]), info[stat.ST_SIZE], info[stat.ST_MTIME])


def _compare_contents(f1, f2):
    with io.FileIO(f1, "rb") as raw1, io.BufferedReader(raw1) as reader1:
        with io.FileIO(f2, "rb") as raw2, io.BufferedReader(raw2) as reader2:
            while True:
                chunk1 = reader1.read(_BUFSIZE)
                chunk2 = reader2.read(_BUFSIZE)
                if chunk1 != chunk2:
                    return False
                if not chunk1:
                    return True


def cmp(f1, f2, shallow=True):
    """Compare two regular files, accepting a matching stat signature by default."""
    sig1 = _signature(f1)
    sig2 = _signature(f2)
    if sig1[0] != stat.S_IFREG or sig2[0] != stat.S_IFREG:
        return False
    if shallow and sig1 == sig2:
        return True
    if sig1[1] != sig2[1]:
        return False

    key = (f1, f2, sig1, sig2)
    outcome = _cache.get(key)
    if outcome is None:
        outcome = _compare_contents(f1, f2)
        if len(_cache) > 100:
            clear_cache()
        _cache[key] = outcome
    return outcome


def cmpfiles(a, b, common, shallow=True):
    """Return lists of matching, mismatching, and uncomparable names."""
    matches = []
    mismatches = []
    errors = []
    for name in common:
        f1 = os.path.join(a, name)
        f2 = os.path.join(b, name)
        try:
            group = matches if cmp(f1, f2, shallow) else mismatches
        except OSError:
            group = errors
        except ValueError:
            group = errors
        group.append(name)
    return matches, mismatches, errors
