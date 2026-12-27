"""Checks for the POSIX fixture prepared by check_clovervm_cli.cmake."""

import errno
import io
import os
from pathlib import Path, PurePosixPath


def expect_error(expected, function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except expected as error:
        return error
    raise AssertionError("expected an exception")


def expect_resolve_error(path, expected_errno, filename):
    error = expect_error(OSError, path.resolve, strict=True)
    assert error.errno == expected_errno
    assert error.filename == str(filename)


class BytesPayload(bytes):
    def __bytes__(self):
        raise AssertionError("used the conversion hook")

    def __len__(self):
        raise AssertionError("used the length hook")

    def __getitem__(self, key):
        raise AssertionError("used the item hook")


class TextPayload(str):
    def __len__(self):
        raise AssertionError("used the length hook")

    def replace(self, old, new):
        raise AssertionError("used the replacement hook")

    def encode(self, encoding):
        raise AssertionError("used the encoding hook")


class ConversionOnly:
    def __bytes__(self):
        raise AssertionError("used the conversion hook")


class Redirect(Path):
    def __str__(self):
        self.mutable[0] = 65
        return self.destination


class InjectedFailure(Exception):
    pass


class TestRaw:
    def __init__(self, path, mode):
        self.file = TestRaw.file_io(path, mode)
        TestRaw.streams.append(self.file)

    @property
    def closed(self):
        return self.file.closed

    def writable(self):
        if TestRaw.failure == "construct":
            raise InjectedFailure(TestRaw.failure)
        return self.file.writable()

    def readall(self):
        raise InjectedFailure(TestRaw.failure)

    def write(self, data):
        if TestRaw.failure in ("transfer", "flush"):
            raise InjectedFailure(TestRaw.failure)
        return self.file.write(data[:2])

    def close(self):
        self.file.close()


script = Path(__file__).resolve(strict=True)
root = script.parents[1]
logics = root / "LOGICS.md"
assert root.name == "pathlib-project"
assert isinstance(root, Path) and isinstance(logics, Path)
assert str(Path(PurePosixPath(str(root)), "LOGICS.md")) == str(logics)
assert str(Path().resolve()) == os.getcwd()
expect_error(TypeError, Path, b"LOGICS.md")

relative = root / "relative"
absolute = root / "absolute"
dangling = root / "dangling"
cycle = root / "cycle"
assert str(relative.resolve(strict=True)) == str(root / "nested" / "dir")
assert str((relative / "..").resolve()) == str(root / "nested")
assert str((relative / ".." / "new").resolve()) == str(root / "nested" / "new")
assert str((relative / ".." / ".." / "relative").resolve(strict=True)) == str(relative.resolve())
assert str(absolute.resolve(True)) == str(logics)
assert str((root / "long").resolve(True)) == str(logics)
assert str((dangling / "child").resolve()) == str(root / "missing" / "child")
assert str((dangling / ".." / "absolute").resolve()) == str(logics)
assert str((cycle / "child").resolve()) == str(cycle / "child")
assert str((logics / "..").resolve()) == str(root)
expect_resolve_error(dangling / "child", errno.ENOENT, root / "missing")
expect_resolve_error(relative / "new", errno.ENOENT, root / "nested" / "dir" / "new")
expect_resolve_error(logics / "..", errno.ENOTDIR, logics)
expect_resolve_error(root / "trailing", errno.ENOTDIR, logics)
expect_resolve_error(cycle, errno.ELOOP, cycle)

nul = root / "LOGICS.md\x00suffix"
expect_error(ValueError, nul.resolve)
expect_error(ValueError, nul.resolve, strict=True)
missing_prefix = root / "missing" / "child\x00suffix"
file_prefix = logics / "child\x00suffix"
expect_resolve_error(missing_prefix, errno.ENOENT, root / "missing")
expect_resolve_error(file_prefix, errno.ENOTDIR, logics)
expect_error(ValueError, missing_prefix.resolve)
expect_error(ValueError, file_prefix.resolve)
assert logics.is_file() and logics.is_file(follow_symlinks=False)
assert absolute.is_file() and not absolute.is_file(follow_symlinks=False)
for path in (root, relative, dangling, cycle, logics / "child", nul):
    assert not path.is_file() and not path.is_file(follow_symlinks=False)
expect_error(TypeError, logics.is_file, False)

# The directory listing temporarily opens one descriptor both times.
fd_dir = "/dev/fd"
has_fd_dir = os.path.isdir(fd_dir)
if has_fd_dir:
    before = sorted(os.listdir(fd_dir))
assert logics.read_text() == "caf\u00e9\nnext\nlast\n"
assert absolute.read_text(encoding="utf-8") == "caf\u00e9\nnext\nlast\n"
assert logics.read_text("utf-8", "strict", "") == "caf\u00e9\r\nnext\rlast\n"
expect_error(LookupError, logics.read_text, encoding="no-such-codec")
expect_error(ValueError, logics.read_text, newline="invalid")
expect_error(UnicodeDecodeError, (root / "invalid.txt").read_text)
expect_error(FileNotFoundError, dangling.read_text)
expect_error(FileNotFoundError, dangling.read_text, encoding="no-such-codec")
expect_error(FileNotFoundError, dangling.read_text, newline="invalid")
for option in ("encoding", "errors", "newline"):
    expect_error(TypeError, dangling.read_text, **{option: 1})
    expect_error(ValueError, dangling.read_text, **{option: "\x00"})
expect_error(IsADirectoryError, root.read_text)
expect_error(ValueError, nul.read_text)


def check_binary_paths(binary, payload):
    assert absolute.read_bytes() == b"caf\xc3\xa9\r\nnext\rlast\n"
    assert (root / "invalid.txt").read_bytes() == b"\xff"
    expect_error(TypeError, logics.read_bytes, 0)

    assert binary.write_bytes(data=payload) == len(payload)
    assert binary.read_bytes() == payload
    assert binary.write_bytes(bytearray(b"shorter")) == 7
    assert binary.read_bytes() == b"shorter"
    assert binary.write_bytes(b"") == 0
    assert binary.read_bytes() == b""

    assert binary.write_bytes(BytesPayload(b"stored")) == 6
    absent = root / "absent.dat"
    for invalid in ("text", [65], 8, ConversionOnly()):
        expect_error(TypeError, binary.write_bytes, invalid)
        expect_error(TypeError, absent.write_bytes, invalid)
        expect_error(TypeError, nul.write_bytes, invalid)
        assert binary.read_bytes() == b"stored"
    assert not absent.is_file()

    error = expect_error(FileNotFoundError, absent.read_bytes)
    assert error.errno == errno.ENOENT and error.filename == str(absent)
    child = absent / "child"
    error = expect_error(FileNotFoundError, child.write_bytes, b"x")
    assert error.errno == errno.ENOENT and error.filename == str(child)
    assert expect_error(IsADirectoryError, root.read_bytes).errno == errno.EISDIR
    assert expect_error(IsADirectoryError, root.write_bytes, b"x").errno == errno.EISDIR
    expect_error(ValueError, nul.read_bytes)
    expect_error(ValueError, nul.write_bytes, b"x")

    # Writing through a dangling symlink creates its target.
    assert dangling.write_bytes(b"linked") == 6
    assert (root / "missing").read_bytes() == b"linked"
    assert dangling.is_file() and not dangling.is_file(follow_symlinks=False)

    mutable = bytearray(b"before")
    redirect = Redirect(str(absent))
    redirect.mutable = mutable
    redirect.destination = str(binary)
    expect_error(TypeError, redirect.write_bytes, "text")
    assert mutable == bytearray(b"before")
    assert redirect.write_bytes(mutable) == 6
    assert mutable == bytearray(b"Aefore")
    assert redirect.read_bytes() == b"before"
    assert not absent.is_file()


def check_binary_cleanup(binary, payload):
    # Exercise ownership with real descriptors and injected raw failures.
    original_file_io = io.FileIO
    TestRaw.file_io = original_file_io
    TestRaw.streams = []
    io.FileIO = TestRaw
    try:
        TestRaw.failure = ""
        assert binary.write_bytes(b"short writes") == 12
        assert TestRaw.streams[-1].closed
        with original_file_io(str(binary), "rb") as raw:
            assert raw.readall() == b"short writes"

        for case in (
            ("read", binary.read_bytes, ()),
            ("construct", binary.write_bytes, (b"x",)),
            ("transfer", binary.write_bytes, (payload,)),
            ("flush", binary.write_bytes, (b"queued",)),
        ):
            TestRaw.failure = case[0]
            count = len(TestRaw.streams)
            error = expect_error(InjectedFailure, case[1], *case[2])
            assert str(error) == case[0]
            assert len(TestRaw.streams) == count + 1 and TestRaw.streams[-1].closed
    finally:
        io.FileIO = original_file_io


binary = root / "binary.dat"
payload = b"\x00\xff\r\n"
while len(payload) <= 2 * io.DEFAULT_BUFFER_SIZE:
    payload += payload
check_binary_paths(binary, payload)
check_binary_cleanup(binary, payload)


def check_text_paths(path):
    text = TextPayload("café\U0001d11e\r\n\n")
    prefix = b"caf\xc3\xa9\xf0\x9d\x84\x9e"
    for case in (
        (None, b"\r\n\n"),
        ("", b"\r\n\n"),
        ("\n", b"\r\n\n"),
        ("\r", b"\r\r\r"),
        ("\r\n", b"\r\r\n\r\n"),
    ):
        assert path.write_text(data=text, encoding="utf-8", errors="strict", newline=case[0]) == 8
        assert path.read_bytes() == prefix + case[1]

    large = "é\n"
    while len(large) <= io.DEFAULT_BUFFER_SIZE:
        large += large
    assert path.write_text(large) == len(large)
    assert path.read_bytes() == large.encode("utf-8")

    assert path.write_text("a", "utf-8", "strict", None) == 1
    assert path.read_bytes() == b"a"
    assert path.write_text("") == 0
    assert path.read_bytes() == b""

    absent = root / "absent-text" / "child"
    fresh = root / "absent-text"
    path.write_bytes(b"original")
    for invalid in (b"text", None, ConversionOnly()):
        expect_error(TypeError, path.write_text, invalid, newline="\x00")
        expect_error(TypeError, fresh.write_text, invalid)
    expect_error(TypeError, path.write_text)
    expect_error(TypeError, path.write_text, "text", data="duplicate")
    expect_error(TypeError, path.write_text, "text", mode="w")
    for option in ("encoding", "errors", "newline"):
        for destination in (path, absent):
            expect_error(TypeError, destination.write_text, "text", **{option: 1})
            expect_error(ValueError, destination.write_text, "text", **{option: "\x00"})
    assert path.read_bytes() == b"original"
    assert not fresh.is_file()

    for case in (
        (LookupError, {"encoding": "unknown-codec"}),
        (LookupError, {"errors": "replace"}),
        (ValueError, {"newline": "invalid"}),
        # Either invalid option can be reported once the file is open.
        (Exception, {"encoding": "unknown-codec", "newline": "invalid"}),
    ):
        expected = case[0]
        options = case[1]
        path.write_bytes(b"original")
        error = expect_error(expected, path.write_text, "text", **options)
        assert isinstance(error, (LookupError, ValueError))
        assert path.read_bytes() == b""
        expect_error(FileNotFoundError, absent.write_text, "text", **options)

    path.write_bytes(b"original")
    expect_error(UnicodeEncodeError, path.write_text, "\ud800")
    assert path.read_bytes() == b""
    expect_error(IsADirectoryError, root.write_text, "text")
    expect_error(ValueError, nul.write_text, "text")


def check_text_cleanup(path):
    original_file_io = io.FileIO
    original_writer = io.BufferedWriter
    original_wrapper = io.TextIOWrapper
    original_flush = original_writer.flush
    original_close = original_wrapper.close
    raw_streams = []
    writers = []

    def record_raw(name, mode):
        raw = original_file_io(name, mode)
        raw_streams.append(raw)
        return raw

    def fail_writer(raw):
        raise InjectedFailure("buffer construction")

    def record_writer(writer, encoding, errors, newline):
        writers.append(writer)
        return original_wrapper(writer, encoding, errors, newline)

    def fail_flush(writer):
        raise InjectedFailure("flush")

    def fail_close(text):
        original_close(text)
        raise InjectedFailure("close")

    io.FileIO = record_raw
    try:
        io.BufferedWriter = fail_writer
        error = expect_error(InjectedFailure, path.write_text, "text")
        assert str(error) == "buffer construction" and raw_streams[-1].closed
        io.BufferedWriter = original_writer
        io.TextIOWrapper = record_writer

        expect_error(ValueError, path.write_text, "text", newline="invalid")
        assert writers[-1].closed and raw_streams[-1].closed
        expect_error(UnicodeEncodeError, path.write_text, "\ud800")
        assert writers[-1].closed and raw_streams[-1].closed

        original_writer.flush = fail_flush
        error = expect_error(InjectedFailure, path.write_text, "queued")
        assert str(error) == "flush" and writers[-1].closed and raw_streams[-1].closed
        original_writer.flush = original_flush

        original_wrapper.close = fail_close
        error = expect_error(InjectedFailure, path.write_text, "queued")
        assert str(error) == "close" and writers[-1].closed and raw_streams[-1].closed
    finally:
        io.FileIO = original_file_io
        io.BufferedWriter = original_writer
        io.TextIOWrapper = original_wrapper
        original_writer.flush = original_flush
        original_wrapper.close = original_close
    assert path.read_bytes() == b"queued"


text_path = root / "written.txt"
check_text_paths(text_path)
check_text_cleanup(text_path)

if has_fd_dir:
    assert sorted(os.listdir(fd_dir)) == before
