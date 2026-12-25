"""
`aletheia._strict_zone_b`: Shared fail-closed Zone-B OS-descriptor file IO and
strict exact JSON validation helpers for CS-27..CS-29 & EXP-Q46b modules.

Stdlib-only, zero bare asserts, safe under `-I -B`, `-I -O -B`, and `-I -B -W error`.
"""
from __future__ import annotations

from collections import Counter
import errno
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import stat
import unicodedata
from typing import Any, Mapping, Sequence, Type

MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_JSON_DEPTH = 64
MAX_JSON_INT_DIGITS = 1024
_READ_CHUNK_BYTES = 65536


def require(cond: bool, err_cls: Type[ValueError], code: str, message: str) -> None:
    """Raise `err_cls(code, message)` when `cond` is false."""
    if not cond:
        raise err_cls(code, message)


def decode_strict_utf8_bytes(
    raw_bytes: bytes,
    label: str,
    *,
    err_cls: Type[ValueError],
    bom_code: str = "JSON_BOM_FORBIDDEN",
    crlf_code: str = "JSON_CRLF_FORBIDDEN",
    require_crlf_only: bool = False,
) -> str:
    """Validate zero UTF-8 BOM, zero CR/CRLF, and strict UTF-8 decoding."""
    require(not raw_bytes.startswith(b"\xef\xbb\xbf"), err_cls, bom_code, f"{label}: UTF-8 BOM forbidden")
    bad_cr = (b"\r\n" in raw_bytes) if require_crlf_only else (b"\r" in raw_bytes)
    require(not bad_cr, err_cls, crlf_code, f"{label}: CR/CRLF forbidden")
    try:
        return raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise err_cls("INVALID_UTF8", f"{label}: invalid UTF-8: {exc}") from exc


def _check_depth_and_surrogates(value: Any, err_cls: Type[ValueError], max_depth: int) -> None:
    stack: list[tuple[Any, int]] = [(value, 1)]
    while stack:
        item, depth = stack.pop()
        if isinstance(item, str):
            for ch in item:
                require(
                    not (0xD800 <= ord(ch) <= 0xDFFF),
                    err_cls,
                    "JSON_LONE_SURROGATE",
                    "lone surrogate in JSON string",
                )
        elif isinstance(item, dict):
            require(depth <= max_depth, err_cls, "JSON_DEPTH_EXCEEDED", f"JSON depth > {max_depth}")
            for k, sub in item.items():
                stack.append((k, depth + 1))
                stack.append((sub, depth + 1))
        elif isinstance(item, list):
            require(depth <= max_depth, err_cls, "JSON_DEPTH_EXCEEDED", f"JSON depth > {max_depth}")
            for sub in item:
                stack.append((sub, depth + 1))


def parse_strict_json_text(
    text: str,
    label: str,
    *,
    err_cls: Type[ValueError],
    max_depth: int = MAX_JSON_DEPTH,
    max_int_digits: int = MAX_JSON_INT_DIGITS,
    allow_float: bool = False,
    syntax_code: str = "JSON_SYNTAX_ERROR",
    blank_code: str = "EMPTY_JSON",
) -> Any:
    """Parse JSON text strictly: duplicate-key, constant, float, int-digit, depth, surrogate guards."""
    require(len(text.strip()) > 0, err_cls, blank_code, f"{label}: JSON payload is empty")

    def _reject_float(raw: str) -> Any:
        raise err_cls("JSON_FLOAT_FORBIDDEN", f"float literal forbidden: {raw!r}")

    def _reject_constant(raw: str) -> Any:
        raise err_cls("JSON_CONSTANT_FORBIDDEN", f"non-finite JSON constant forbidden: {raw!r}")

    def _parse_int_strict(raw: str) -> int:
        digits = len(raw) - 1 if raw.startswith("-") else len(raw)
        require(
            digits <= max_int_digits,
            err_cls,
            "JSON_INT_TOO_LONG",
            f"integer exceeds {max_int_digits} digits",
        )
        return int(raw)

    def _object_pairs_no_dup(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            require(k not in out, err_cls, "JSON_DUPLICATE_KEY", f"duplicate JSON key: {k!r}")
            out[k] = v
        return out

    kwargs: dict[str, Any] = {
        "parse_int": _parse_int_strict,
        "parse_constant": _reject_constant,
        "object_pairs_hook": _object_pairs_no_dup,
    }
    if not allow_float:
        kwargs["parse_float"] = _reject_float

    try:
        obj = json.loads(text, **kwargs)
    except err_cls:
        raise
    except (ValueError, RecursionError, OverflowError) as exc:
        raise err_cls(syntax_code, f"{label}: {exc}") from exc
    _check_depth_and_surrogates(obj, err_cls, max_depth)
    return obj


def parse_strict_json_bytes(
    raw_bytes: bytes,
    label: str,
    *,
    err_cls: Type[ValueError],
    max_depth: int = MAX_JSON_DEPTH,
    max_int_digits: int = MAX_JSON_INT_DIGITS,
    allow_float: bool = False,
    bom_code: str = "JSON_BOM_FORBIDDEN",
    crlf_code: str = "JSON_CRLF_FORBIDDEN",
    syntax_code: str = "JSON_SYNTAX_ERROR",
    blank_code: str = "EMPTY_JSON",
) -> Any:
    """Decode UTF-8 (no BOM/CRLF) and parse strict JSON."""
    text = decode_strict_utf8_bytes(
        raw_bytes,
        label,
        err_cls=err_cls,
        bom_code=bom_code,
        crlf_code=crlf_code,
    )
    return parse_strict_json_text(
        text,
        label,
        err_cls=err_cls,
        max_depth=max_depth,
        max_int_digits=max_int_digits,
        allow_float=allow_float,
        syntax_code=syntax_code,
        blank_code=blank_code,
    )


def _step_dir_nofollow(
    cur_fd: int,
    comp: str,
    label: str,
    *,
    err_cls: Type[ValueError],
    io_code: str,
    symlink_code: str,
) -> int:
    dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        st_l = os.lstat(comp, dir_fd=cur_fd)
    except OSError as exc:
        raise err_cls(io_code, f"{label}: ancestor lstat failed at {comp!r}: {exc}") from exc
    if stat.S_ISLNK(st_l.st_mode):
        raise err_cls(symlink_code, f"{label}: symlink ancestor forbidden: {comp!r}") from OSError(
            errno.ELOOP, os.strerror(errno.ELOOP), comp
        )
    if not stat.S_ISDIR(st_l.st_mode):
        raise err_cls(io_code, f"{label}: non-directory ancestor: {comp!r}") from NotADirectoryError(
            errno.ENOTDIR, os.strerror(errno.ENOTDIR), comp
        )
    try:
        nxt_fd = os.open(comp, dir_flags, dir_fd=cur_fd)
    except OSError as exc:
        raise err_cls(io_code, f"{label}: ancestor open failed at {comp!r}: {exc}") from exc
    try:
        try:
            st_f = os.fstat(nxt_fd)
        except OSError as exc:
            raise err_cls(io_code, f"{label}: ancestor fstat failed at {comp!r}: {exc}") from exc
        if (
            stat.S_ISLNK(st_f.st_mode)
            or (not stat.S_ISDIR(st_f.st_mode))
            or st_f.st_dev != st_l.st_dev
            or st_f.st_ino != st_l.st_ino
        ):
            raise err_cls(symlink_code, f"{label}: ancestor identity mismatch at {comp!r}") from OSError(
                errno.ELOOP, os.strerror(errno.ELOOP), comp
            )
    except BaseException:
        try:
            os.close(nxt_fd)
        except OSError:
            pass
        raise
    return nxt_fd


def _open_dir_chain(
    dir_parts: list[str],
    label: str,
    *,
    err_cls: Type[ValueError],
    io_code: str,
    symlink_code: str,
) -> int:
    dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        cur = os.open(os.sep, dir_flags)
    except OSError as exc:
        raise err_cls(io_code, f"{label}: cannot open root directory: {exc}") from exc
    try:
        for comp in dir_parts:
            nxt = _step_dir_nofollow(
                cur,
                comp,
                label,
                err_cls=err_cls,
                io_code=io_code,
                symlink_code=symlink_code,
            )
            os.close(cur)
            cur = nxt
    except BaseException:
        try:
            os.close(cur)
        except OSError:
            pass
        raise
    return cur


def _verify_logical_pwd_no_symlinks(
    cwd: Path,
    label: str,
    *,
    err_cls: Type[ValueError],
    path_code: str,
    io_code: str,
    symlink_code: str,
) -> None:
    pwd = os.environ.get("PWD")
    if pwd is None or not pwd.startswith(os.sep):
        return
    try:
        st_pwd = os.stat(pwd)
        st_cwd = os.stat(cwd)
    except OSError:
        return
    if (st_pwd.st_dev, st_pwd.st_ino) == (st_cwd.st_dev, st_cwd.st_ino):
        pwd_parts: list[str] = []
        for comp in Path(pwd).parts[1:]:
            if comp in ("", "."):
                continue
            require(comp != "..", err_cls, path_code, f"{label}: '..' component forbidden in PWD")
            pwd_parts.append(comp)
        dfd = _open_dir_chain(
            pwd_parts,
            label,
            err_cls=err_cls,
            io_code=io_code,
            symlink_code=symlink_code,
        )
        os.close(dfd)


def _split_clean_abs_parts(
    path: Any,
    label: str,
    *,
    err_cls: Type[ValueError],
    path_code: str,
    io_code: str,
    symlink_code: str,
    allow_root_only: bool = False,
) -> list[str]:
    p = Path(path) if type(path) is str else path
    require(isinstance(p, Path), err_cls, path_code, f"{label}: path must be str or Path")
    raw_path = os.fspath(p)
    require("\x00" not in raw_path, err_cls, path_code, f"{label}: NUL byte forbidden in path")
    raw_parts = list(p.parts)
    is_abs = p.is_absolute()
    rel_slice = raw_parts[1:] if is_abs else raw_parts
    clean_rel: list[str] = []
    for comp in rel_slice:
        if comp in ("", "."):
            continue
        require(comp != "..", err_cls, path_code, f"{label}: '..' parent traversal forbidden")
        clean_rel.append(comp)
    if not allow_root_only:
        require(len(clean_rel) > 0, err_cls, path_code, f"{label}: path names no file")
    if is_abs:
        return clean_rel
    try:
        cwd = Path(os.getcwd())
    except OSError as exc:
        raise err_cls(io_code, f"{label}: current working directory unavailable: {exc}") from exc
    _verify_logical_pwd_no_symlinks(
        cwd,
        label,
        err_cls=err_cls,
        path_code=path_code,
        io_code=io_code,
        symlink_code=symlink_code,
    )
    cwd_parts = [c for c in cwd.parts[1:] if c not in ("", ".")]
    return cwd_parts + clean_rel


def _read_fd_or_resolve(
    path: Any,
    label: str,
    *,
    err_cls: Type[ValueError],
    max_bytes: int | None,
    path_code: str,
    not_reg_code: str,
    io_code: str,
    too_large_code: str,
    symlink_code: str | None = None,
    tail: bool = False,
) -> bytes | Path | tuple[bytes, int]:
    eff_sym_code = symlink_code if symlink_code is not None else io_code
    all_parts = _split_clean_abs_parts(
        path,
        label,
        err_cls=err_cls,
        path_code=path_code,
        io_code=io_code,
        symlink_code=eff_sym_code,
        allow_root_only=False,
    )
    cur = _open_dir_chain(
        all_parts[:-1],
        label,
        err_cls=err_cls,
        io_code=io_code,
        symlink_code=eff_sym_code,
    )
    fd: int | None = None
    leaf = all_parts[-1]
    file_flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    try:
        try:
            st_l = os.lstat(leaf, dir_fd=cur)
        except OSError as exc:
            raise err_cls(io_code, f"{label}: {exc}") from exc
        if stat.S_ISLNK(st_l.st_mode):
            raise err_cls(eff_sym_code, f"{label}: symlink leaf forbidden: {leaf!r}") from OSError(
                errno.ELOOP, os.strerror(errno.ELOOP), leaf
            )
        require(stat.S_ISREG(st_l.st_mode), err_cls, not_reg_code, f"{label}: not a regular file")
        try:
            fd = os.open(leaf, file_flags, dir_fd=cur)
        except OSError as exc:
            raise err_cls(io_code, f"{label}: {exc}") from exc
        st = os.fstat(fd)
        if stat.S_ISLNK(st.st_mode) or st.st_dev != st_l.st_dev or st.st_ino != st_l.st_ino:
            raise err_cls(eff_sym_code, f"{label}: leaf identity mismatch: {leaf!r}") from OSError(
                errno.ELOOP, os.strerror(errno.ELOOP), leaf
            )
        require(stat.S_ISREG(st.st_mode), err_cls, not_reg_code, f"{label}: not a regular file")
        if max_bytes is None:
            proc_fd = f"/proc/self/fd/{fd}"
            cand = Path(os.readlink(proc_fd)) if os.path.islink(proc_fd) else Path(os.sep).joinpath(*all_parts)
            cand_st = os.lstat(cand)
            require(
                stat.S_ISREG(cand_st.st_mode) and cand_st.st_dev == st.st_dev and cand_st.st_ino == st.st_ino,
                err_cls,
                not_reg_code,
                f"{label}: path changed during verification",
            )
            return cand
        if tail:
            # One byte before the window tells whether the window starts on a line boundary.
            start = max(0, st.st_size - max_bytes - 1) if st.st_size > max_bytes else 0
            os.lseek(fd, start, os.SEEK_SET)
            # Stop at the size seen by fstat, so a feed that is still being appended to cannot outgrow the cap.
            left = st.st_size - start
            parts: list[bytes] = []
            while left > 0:
                part = os.read(fd, min(left, _READ_CHUNK_BYTES))
                if not part:
                    break
                parts.append(part)
                left -= len(part)
            window = b"".join(parts)
            if st.st_size <= max_bytes:
                return window, 0
            cut = window.find(b"\n") + 1
            require(0 < cut < len(window), err_cls, too_large_code, f"{label}: last line exceeds {max_bytes} bytes")
            return window[cut:], start + cut
        require(st.st_size <= max_bytes, err_cls, too_large_code, f"{label}: exceeds {max_bytes} bytes")
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = os.read(fd, _READ_CHUNK_BYTES)
            if not chunk:
                break
            total += len(chunk)
            require(total <= max_bytes, err_cls, too_large_code, f"{label}: exceeds {max_bytes} bytes")
            chunks.append(chunk)
        return b"".join(chunks)
    except err_cls:
        raise
    except OSError as exc:
        raise err_cls(io_code, f"{label}: {exc}") from exc
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            os.close(cur)
        except OSError:
            pass


def open_or_create_dir_chain_nofollow(
    path: Any,
    label: str,
    *,
    err_cls: Type[ValueError],
    path_code: str = "INVALID_PATH",
    io_code: str = "IO_ERROR",
    symlink_code: str = "SYMLINK_FORBIDDEN",
) -> tuple[int, str]:
    """Walk every ancestor of `path` via `O_DIRECTORY|O_NOFOLLOW`, creating missing non-symlink dirs safely.

    Returns `(parent_dir_fd, leaf_name)`. Caller MUST close `parent_dir_fd`.
    Fails closed immediately on any existing symlink ancestor (including dangling symlinks),
    non-directory ancestor, `..` traversal, or NUL byte before creating any directory or file.
    """
    all_parts = _split_clean_abs_parts(
        path,
        label,
        err_cls=err_cls,
        path_code=path_code,
        io_code=io_code,
        symlink_code=symlink_code,
        allow_root_only=False,
    )
    dir_parts = all_parts[:-1]
    leaf = all_parts[-1]
    dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        cur = os.open(os.sep, dir_flags)
    except OSError as exc:
        raise err_cls(io_code, f"{label}: cannot open root directory: {exc}") from exc
    try:
        for comp in dir_parts:
            try:
                st_l = os.lstat(comp, dir_fd=cur)
            except FileNotFoundError:
                try:
                    os.mkdir(comp, 0o755, dir_fd=cur)
                except FileExistsError:
                    pass
                except OSError as exc:
                    raise err_cls(io_code, f"{label}: mkdir failed at {comp!r}: {exc}") from exc
            except OSError as exc:
                raise err_cls(io_code, f"{label}: ancestor lstat failed at {comp!r}: {exc}") from exc
            else:
                if stat.S_ISLNK(st_l.st_mode):
                    raise err_cls(symlink_code, f"{label}: symlink ancestor forbidden: {comp!r}") from OSError(
                        errno.ELOOP, os.strerror(errno.ELOOP), comp
                    )
                if not stat.S_ISDIR(st_l.st_mode):
                    raise err_cls(io_code, f"{label}: non-directory ancestor: {comp!r}") from OSError(
                        errno.ENOTDIR, os.strerror(errno.ENOTDIR), comp
                    )
            nxt = _step_dir_nofollow(
                cur,
                comp,
                label,
                err_cls=err_cls,
                io_code=io_code,
                symlink_code=symlink_code,
            )
            os.close(cur)
            cur = nxt
    except BaseException:
        try:
            os.close(cur)
        except OSError:
            pass
        raise
    return cur, leaf


def verify_dir_nofollow(
    path: Any,
    label: str,
    *,
    err_cls: Type[ValueError],
    path_code: str = "INVALID_PATH",
    io_code: str = "IO_ERROR",
    symlink_code: str | None = None,
) -> Path:
    """Traverse every component of a directory path with `lstat`+`O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC`+`fstat` parity."""
    eff_sym_code = symlink_code if symlink_code is not None else io_code
    all_parts = _split_clean_abs_parts(
        path,
        label,
        err_cls=err_cls,
        path_code=path_code,
        io_code=io_code,
        symlink_code=eff_sym_code,
        allow_root_only=True,
    )
    dfd = _open_dir_chain(
        all_parts,
        label,
        err_cls=err_cls,
        io_code=io_code,
        symlink_code=eff_sym_code,
    )
    os.close(dfd)
    return Path(os.sep).joinpath(*all_parts) if all_parts else Path(os.sep)


def open_regular_file(
    path: Any,
    label: str,
    *,
    err_cls: Type[ValueError],
    max_bytes: int = MAX_FILE_BYTES,
    path_code: str = "INVALID_PATH",
    not_reg_code: str = "NOT_REGULAR_FILE",
    io_code: str = "IO_ERROR",
    too_large_code: str = "FILE_TOO_LARGE",
    symlink_code: str | None = None,
) -> bytes:
    """Traverse dirs with `lstat`+`O_NOFOLLOW|O_CLOEXEC`+`fstat`, verify `S_ISREG`, and return bounded file bytes."""
    out = _read_fd_or_resolve(
        path,
        label,
        err_cls=err_cls,
        max_bytes=max_bytes,
        path_code=path_code,
        not_reg_code=not_reg_code,
        io_code=io_code,
        too_large_code=too_large_code,
        symlink_code=symlink_code,
    )
    return out if type(out) is bytes else b""


def open_regular_file_tail(
    path: Any,
    label: str,
    *,
    err_cls: Type[ValueError],
    max_bytes: int = MAX_FILE_BYTES,
    path_code: str = "INVALID_PATH",
    not_reg_code: str = "NOT_REGULAR_FILE",
    io_code: str = "IO_ERROR",
    too_large_code: str = "FILE_TOO_LARGE",
) -> tuple[bytes, int]:
    """Like `open_regular_file`, for append-only line feeds that outgrow `max_bytes`.

    Returns `(data, skipped)`: the whole lines within the last `max_bytes` bytes, and the number of earlier
    bytes left out. A caller must report a nonzero `skipped`, because those lines were not examined.
    """
    require(type(max_bytes) is int and max_bytes > 0, err_cls, too_large_code, f"{label}: max_bytes must be a positive int")
    out = _read_fd_or_resolve(
        path,
        label,
        err_cls=err_cls,
        max_bytes=max_bytes,
        path_code=path_code,
        not_reg_code=not_reg_code,
        io_code=io_code,
        too_large_code=too_large_code,
        tail=True,
    )
    require(type(out) is tuple, err_cls, io_code, f"{label}: tail read failed")
    return out


def verify_regular_file_path(
    path: Any,
    label: str,
    *,
    err_cls: Type[ValueError],
    path_code: str = "INVALID_PATH",
    not_reg_code: str = "NOT_REGULAR_FILE",
    io_code: str = "IO_ERROR",
    symlink_code: str | None = None,
) -> Path:
    """Traverse dirs with `lstat`+`O_NOFOLLOW|O_CLOEXEC`+`fstat`, verify `S_ISREG`, and return verified `Path`."""
    out = _read_fd_or_resolve(
        path,
        label,
        err_cls=err_cls,
        max_bytes=None,
        path_code=path_code,
        not_reg_code=not_reg_code,
        io_code=io_code,
        too_large_code="FILE_TOO_LARGE",
        symlink_code=symlink_code if symlink_code is not None else not_reg_code,
    )
    return out if isinstance(out, Path) else Path(str(path))


def walk_regular_files_nofollow(
    base_dir: Any,
    label: str,
    *,
    suffix: str,
    err_cls: Type[ValueError],
    skip_dirs: frozenset[str] = frozenset(),
    max_bytes: int = MAX_FILE_BYTES,
    missing_ok: bool = True,
    path_code: str = "INVALID_PATH",
    not_reg_code: str = "NOT_REGULAR_FILE",
    io_code: str = "IO_ERROR",
    too_large_code: str = "FILE_TOO_LARGE",
    symlink_code: str = "SYMLINK_FORBIDDEN",
) -> list[tuple[Path, bytes]]:
    """Recursively walk `base_dir` via `O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC` + `O_NOFOLLOW|O_NONBLOCK` + `fstat` `S_ISREG`.

    Fails closed immediately on any symlink directory, symlink file, or non-regular matching file (e.g. FIFO/device)
    without blocking or escaping outside `base_dir`.
    """
    all_parts = _split_clean_abs_parts(
        base_dir,
        label,
        err_cls=err_cls,
        path_code=path_code,
        io_code=io_code,
        symlink_code=symlink_code,
        allow_root_only=True,
    )
    abs_base = Path(os.sep).joinpath(*all_parts) if all_parts else Path(os.sep)

    # Walk ancestor chain step-by-step via O_DIRECTORY|O_NOFOLLOW so dangling symlink ancestors
    # ALWAYS fail closed with symlink_code even when missing_ok=True.
    dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        root_fd: int | None = os.open(os.sep, dir_flags)
    except OSError as exc:
        raise err_cls(io_code, f"{label}: cannot open root directory: {exc}") from exc
    try:
        for comp in all_parts:
            parent_fd = root_fd
            if parent_fd is None:
                break
            try:
                st_c = os.lstat(comp, dir_fd=parent_fd)
            except FileNotFoundError as exc:
                if missing_ok:
                    os.close(parent_fd)
                    return []
                raise err_cls(io_code, f"{label}: path not found at {comp!r}: {exc}") from exc
            except OSError as exc:
                raise err_cls(io_code, f"{label}: lstat failed at {comp!r}: {exc}") from exc
            if stat.S_ISLNK(st_c.st_mode):
                raise err_cls(symlink_code, f"{label}: symlink directory forbidden: {comp!r}") from OSError(
                    errno.ELOOP, os.strerror(errno.ELOOP), comp
                )
            if not stat.S_ISDIR(st_c.st_mode):
                raise err_cls(not_reg_code, f"{label}: non-directory at {comp!r}")
            nxt_fd = _step_dir_nofollow(
                parent_fd,
                comp,
                label,
                err_cls=err_cls,
                io_code=io_code,
                symlink_code=symlink_code,
            )
            os.close(parent_fd)
            root_fd = nxt_fd
    except BaseException:
        if root_fd is not None:
            try:
                os.close(root_fd)
            except OSError:
                pass
        raise

    results: list[tuple[Path, bytes]] = []
    file_flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    stack: list[tuple[int, Path]] = [(root_fd, abs_base)] if root_fd is not None else []

    try:
        while stack:
            cur_fd, cur_path = stack.pop()
            sub_dirs: list[tuple[int, Path]] = []
            try:
                try:
                    names = sorted(os.listdir(cur_fd))
                except OSError as exc:
                    raise err_cls(io_code, f"{label}: listdir failed: {exc}") from exc
                for name in names:
                    entry_path = cur_path / name
                    try:
                        st_l = os.lstat(name, dir_fd=cur_fd)
                    except OSError as exc:
                        raise err_cls(io_code, f"{label}: lstat failed at {name!r}: {exc}") from exc
                    if stat.S_ISLNK(st_l.st_mode):
                        raise err_cls(symlink_code, f"{label}: symlink forbidden: {name!r}") from OSError(
                            errno.ELOOP, os.strerror(errno.ELOOP), name
                        )
                    if stat.S_ISDIR(st_l.st_mode):
                        if name in skip_dirs:
                            continue
                        sub_fd = _step_dir_nofollow(
                            cur_fd,
                            name,
                            label,
                            err_cls=err_cls,
                            io_code=io_code,
                            symlink_code=symlink_code,
                        )
                        sub_dirs.append((sub_fd, entry_path))
                        continue
                    if not name.endswith(suffix):
                        continue
                    require(
                        stat.S_ISREG(st_l.st_mode),
                        err_cls,
                        not_reg_code,
                        f"{label}: non-regular file forbidden: {name!r}",
                    )
                    fd: int | None = None
                    try:
                        try:
                            fd = os.open(name, file_flags, dir_fd=cur_fd)
                        except OSError as exc:
                            raise err_cls(io_code, f"{label}: open failed at {name!r}: {exc}") from exc
                        st_f = os.fstat(fd)
                        if (
                            stat.S_ISLNK(st_f.st_mode)
                            or st_f.st_dev != st_l.st_dev
                            or st_f.st_ino != st_l.st_ino
                        ):
                            raise err_cls(symlink_code, f"{label}: leaf identity mismatch: {name!r}") from OSError(
                                errno.ELOOP, os.strerror(errno.ELOOP), name
                            )
                        require(
                            stat.S_ISREG(st_f.st_mode),
                            err_cls,
                            not_reg_code,
                            f"{label}: non-regular file forbidden: {name!r}",
                        )
                        require(
                            st_f.st_size <= max_bytes,
                            err_cls,
                            too_large_code,
                            f"{label}: {name!r} exceeds {max_bytes} bytes",
                        )
                        chunks: list[bytes] = []
                        total = 0
                        while True:
                            chunk = os.read(fd, _READ_CHUNK_BYTES)
                            if not chunk:
                                break
                            total += len(chunk)
                            require(
                                total <= max_bytes,
                                err_cls,
                                too_large_code,
                                f"{label}: {name!r} exceeds {max_bytes} bytes",
                            )
                            chunks.append(chunk)
                        results.append((entry_path, b"".join(chunks)))
                    finally:
                        if fd is not None:
                            try:
                                os.close(fd)
                            except OSError:
                                pass
                while sub_dirs:
                    stack.append(sub_dirs.pop())
            finally:
                for sub_fd, _ in sub_dirs:
                    try:
                        os.close(sub_fd)
                    except OSError:
                        pass
                try:
                    os.close(cur_fd)
                except OSError:
                    pass
    except BaseException:
        for rem_fd, _ in stack:
            try:
                os.close(rem_fd)
            except OSError:
                pass
        raise
    results.sort(key=lambda item: item[0].as_posix())
    return results


_ALLOWED_CONTROL_CPS: frozenset[int] = frozenset({0x09, 0x0A, 0x0D})
_BIDI_CPS: frozenset[int] = frozenset({
    0x061C, 0x202A, 0x202B, 0x202C, 0x202D, 0x202E, 0x2066, 0x2067, 0x2068, 0x2069,
})
_BLANK_FILLER_CPS: frozenset[int] = frozenset({
    0x3164, 0x115F, 0x1160, 0xFFA0, 0x2800, 0x180E, 0x17B4, 0x17B5,
})
_INVISIBLE_FILLER_CPS: frozenset[int] = frozenset({
    0x3164, 0x115F, 0x1160, 0xFFA0, 0x2800, 0x034F, 0x180E, 0x17B4, 0x17B5,
    0xFEFF, 0x00AD, 0x061C,
})
_STEALTH_TAG_CPS: frozenset[int] = frozenset({
    0x034F, 0x2800, 0x3164, 0x115F, 0x1160, 0xFFA0, 0x180E, 0x17B4, 0x17B5,
})
_COMBINING_CATS: frozenset[str] = frozenset({"Mn", "Mc", "Me"})
_OPAQUE_BAD_CATS: frozenset[str] = frozenset({"Cs", "Co", "Cn"})
_HIDDEN_OR_MARK_CATS: frozenset[str] = frozenset({"Cf", "Mn", "Mc", "Me", "Cs", "Co", "Cn"})

_CONFUSABLE_LETTER_MAP: dict[int, str] = {
    # Cyrillic lowercase & uppercase confusables
    0x0430: "a", 0x0435: "e", 0x043E: "o", 0x0440: "p", 0x0441: "c",
    0x0443: "y", 0x0445: "x", 0x0455: "s", 0x0456: "i", 0x0458: "j",
    0x04BB: "h", 0x04CF: "l", 0x043A: "k", 0x043C: "m", 0x0442: "t",
    0x0432: "b", 0x043D: "h", 0x0454: "e", 0x0457: "i", 0x0491: "g",
    0x0501: "d", 0x051B: "q", 0x051D: "w",
    0x0410: "A", 0x0412: "B", 0x0415: "E", 0x041A: "K", 0x041C: "M",
    0x041D: "H", 0x041E: "O", 0x0420: "P", 0x0421: "C", 0x0422: "T",
    0x0425: "X", 0x0405: "S", 0x0406: "I", 0x0408: "J", 0x04AE: "Y",
    0x04BA: "H", 0x04C0: "I",
    # Greek lowercase & uppercase confusables
    0x03B1: "a", 0x03B5: "e", 0x03B9: "i", 0x03BF: "o", 0x03C1: "p",
    0x03C5: "u", 0x03C7: "x", 0x03BA: "k", 0x03BD: "v", 0x03C4: "t",
    0x03B7: "n", 0x03C9: "w",
    0x0391: "A", 0x0392: "B", 0x0395: "E", 0x0396: "Z", 0x0397: "H",
    0x0399: "I", 0x039A: "K", 0x039C: "M", 0x039D: "N", 0x039F: "O",
    0x03A1: "P", 0x03A4: "T", 0x03A5: "Y", 0x03A7: "X",
    # Latin lookalike confusables
    0x0131: "i", 0x0261: "g", 0x0237: "j",
    0x1D04: "c", 0x1D07: "e", 0x1D0F: "o", 0x1D18: "p", 0x1D1B: "t",
    0x1D20: "v", 0x1D21: "w", 0x1D22: "z", 0x217C: "l",
}
_CONFUSABLE_PUNCT_MAP: dict[int, str] = {
    0x00B4: "'", 0xFF07: "'", 0x2018: "'", 0x2019: "'",
    0x201B: "'", 0x02BC: "'", 0x2032: "'",
    0x201C: '"', 0x201D: '"', 0xFF02: '"',
    0x2010: "-", 0x2011: "-", 0x2012: "-", 0x2013: "-", 0x2014: "-",
    0x2212: "-", 0xFF0D: "-",
}
_BACKTICK_APOS_RE = re.compile(r"(?<=[A-Za-z])`(?=[A-Za-z])")
_CONFUSABLE_LETTER_CPS: frozenset[int] = frozenset(_CONFUSABLE_LETTER_MAP.keys())
_GUARD_TEXT_TRANS: dict[int, str] = {**_CONFUSABLE_LETTER_MAP, **_CONFUSABLE_PUNCT_MAP}


def _is_disallowed_control(ch: str) -> bool:
    cp = ord(ch)
    return cp not in _ALLOWED_CONTROL_CPS and unicodedata.category(ch) == "Cc"


def _is_tag_or_vs_cp(cp: int) -> bool:
    return (
        cp in _STEALTH_TAG_CPS
        or 0xE0000 <= cp <= 0xE007F
        or 0xFE00 <= cp <= 0xFE0F
        or 0xE0100 <= cp <= 0xE01EF
    )


_REPLACEMENT_CP = 0xFFFD
MAX_DP_CHUNK_VIS = 2048


def _classify_hidden_cp(cp: int, cat: str) -> int:
    """Return disjoint 4-bit class bitmask (1, 2, 4, or 8) for hidden/control/filler/mark/U+FFFD, else 0."""
    if cp in _ALLOWED_CONTROL_CPS:
        return 0
    if cat == "Cc" or cat in _OPAQUE_BAD_CATS or cp == _REPLACEMENT_CP:
        return 1
    if cp in _BLANK_FILLER_CPS:
        return 2
    if (cp in _BIDI_CPS) or _is_tag_or_vs_cp(cp) or (cp in _INVISIBLE_FILLER_CPS) or (cat == "Cf"):
        return 4
    if cat in _COMBINING_CATS:
        return 8
    return 0


def _is_hidden_or_mark(ch: str) -> bool:
    return _classify_hidden_cp(ord(ch), unicodedata.category(ch)) != 0


def _prepare_guard_nfd(text: str) -> str:
    if text.isascii():
        return text
    s = text.translate(_CONFUSABLE_PUNCT_MAP)
    s = unicodedata.normalize("NFKC", s)
    s = s.translate(_GUARD_TEXT_TRANS)
    return unicodedata.normalize("NFD", s)


def normalize_guard_text(text: str) -> str:
    """Canonical NFKC + homoglyph + apostrophe/dash + NFD scrubber stripping Cc/Cf/Mn/Mc/Me/Cs/Co/Cn/U+FFFD & fillers."""
    nfd = _prepare_guard_nfd(text)
    drop_trans = {
        ord(ch): None
        for ch in set(nfd)
        if _classify_hidden_cp(ord(ch), unicodedata.category(ch)) != 0
    }
    stripped = nfd.translate(drop_trans) if drop_trans else nfd
    return _BACKTICK_APOS_RE.sub("'", stripped)


_WS_SPLIT_RE = re.compile(r"(\s+)")
_FRAC_NUM_RE = re.compile(r"\A\d+(?:/\d+)?\Z")
_RX_BRACE_QUANT_RE = re.compile(r"\{\d+(?:,\d*)?\}")
_RX_BOUNDARY_ESC_RE = re.compile(r"\\[bBAZ]")
_RX_STEM_OPT_GRP_RE = re.compile(r"([A-Za-z0-9_']+)\(\?:([A-Za-z0-9_'|?-]+)\)\?")
_RX_STEM_ALT_GRP_RE = re.compile(r"([A-Za-z0-9_']+)\(\?:([^()]+)\)")
_RX_HYPHEN_PAIR_RE = re.compile(r"([A-Za-z0-9_']+)(?:\[- \]\?|-\?)([A-Za-z0-9_']+)")
_RX_OPT_APOS_RE = re.compile(r"([A-Za-z0-9_']+)'\?([A-Za-z0-9_']+)")
_RX_PREFIX_STEM_RE = re.compile(r"([A-Za-z0-9_']{3,})\\w[*+]")
_RX_OPT_CHAR_RE = re.compile(r"([A-Za-z0-9_']{2,})\?")
_RX_CHARCLASS_RE = re.compile(r"\[[^\]]*\]")
_RX_ESCAPE_RE = re.compile(r"\\.")
_RX_WORD_TOK_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_'-]*")
_RX_SIMPLE_ALT_RE = re.compile(r"\A[-']?[A-Za-z0-9_'-]+\Z")


def extract_regex_anchor_vocab(
    patterns: Sequence[re.Pattern[str]],
    *,
    extra_words: Sequence[str] = (),
) -> tuple[frozenset[str], tuple[str, ...]]:
    """Deterministically extract lowercase word tokens and `\\w*` prefix stems from compiled guard regexes."""
    words: set[str] = {w.lower() for w in extra_words if w}
    prefixes: set[str] = set()

    for pat in patterns:
        src = pat.pattern
        src = _RX_BRACE_QUANT_RE.sub(" ", src)
        src = _RX_BOUNDARY_ESC_RE.sub(" ", src)
        for m in _RX_PREFIX_STEM_RE.finditer(src):
            prefixes.add(m.group(1).lower())
        for m in _RX_HYPHEN_PAIR_RE.finditer(src):
            a = m.group(1).lower()
            b = m.group(2).lower()
            words.add(a)
            words.add(b)
            words.add(f"{a}-{b}")
            words.add(f"{a}{b}")
        for m in _RX_OPT_APOS_RE.finditer(src):
            a = m.group(1).lower()
            b = m.group(2).lower()
            words.add(f"{a}'{b}")
            words.add(f"{a}{b}")
        for m in _RX_STEM_OPT_GRP_RE.finditer(src):
            stem = m.group(1).lower()
            words.add(stem)
            for alt in m.group(2).split("|"):
                if not alt:
                    continue
                if "-?" in alt:
                    a_h = alt.replace("-?", "-").lower()
                    a_n = alt.replace("-?", "").lower()
                    words.add(stem + a_h)
                    words.add(stem + a_n)
                    words.add(a_n)
                else:
                    words.add(stem + alt.lower())
                    words.add(alt.lower().lstrip("-'"))
        for m in _RX_STEM_ALT_GRP_RE.finditer(src):
            stem = m.group(1).lower()
            for alt in m.group(2).split("|"):
                if _RX_SIMPLE_ALT_RE.fullmatch(alt):
                    words.add(stem + alt.lower())
        for m in _RX_OPT_CHAR_RE.finditer(src):
            tok = m.group(1).lower()
            words.add(tok)
            if len(tok) >= 2:
                words.add(tok[:-1])
        cleaned = _RX_CHARCLASS_RE.sub(" ", src)
        cleaned = _RX_ESCAPE_RE.sub(" ", cleaned)
        for m in _RX_WORD_TOK_RE.finditer(cleaned):
            tok = m.group(0).strip("-'").lower()
            if tok and not tok.isdigit():
                words.add(tok)
                if "-" in tok:
                    for part in tok.split("-"):
                        if part and not part.isdigit():
                            words.add(part)

    clean_words = frozenset(w for w in words if w and not w.isdigit())
    clean_prefixes = tuple(sorted(p for p in prefixes if len(p) >= 3))
    return clean_words, clean_prefixes


def _compute_dp_edges(
    token: str,
    hidden_pos: frozenset[int],
    anchor_words: frozenset[str],
    anchor_prefixes: tuple[str, ...],
    valid_prefixes: frozenset[str],
    max_word_len: int,
) -> list[tuple[int, int, bool]] | None:
    """Exact O(N) DP word-boundary edges over one bounded slice; returns None when no multi-char anchor matches."""
    n = len(token)
    bounds_set: set[int] = {0, n} | hidden_pos
    for idx, ch in enumerate(token):
        if not (ch.isalnum() or ch == "_"):
            bounds_set.add(idx)
            bounds_set.add(idx + 1)
    bounds = sorted(bounds_set)
    m = len(bounds) - 1
    if m <= 1:
        return None

    lower_tok = token.lower()
    dp_score = [-1] * (m + 1)
    dp_multi = [0] * (m + 1)
    dp_prev = [0] * (m + 1)
    dp_matched = [False] * (m + 1)
    dp_score[0] = 0

    for k in range(m):
        base_score = dp_score[k]
        if base_score < 0:
            continue
        base_multi = dp_multi[k]
        start = bounds[k]

        # Skip transition: keep span [bounds[k], bounds[k+1]) unmatched
        if base_score > dp_score[k + 1] or (
            base_score == dp_score[k + 1] and base_multi > dp_multi[k + 1]
        ):
            dp_score[k + 1] = base_score
            dp_multi[k + 1] = base_multi
            dp_prev[k + 1] = k
            dp_matched[k + 1] = False

        # Only start anchor matches on alphanumeric characters
        first_ch = lower_tok[start]
        if not first_ch.isalnum():
            continue
        is_digit_start = first_ch.isdigit()

        k2 = k + 1
        while k2 <= m:
            end = bounds[k2]
            wlen = end - start
            if wlen > max_word_len:
                break
            sub = lower_tok[start:end]
            has_pref = sub in valid_prefixes
            is_stem_match = wlen >= 4 and bool(anchor_prefixes) and sub.startswith(anchor_prefixes)
            is_num_match = is_digit_start and (_FRAC_NUM_RE.fullmatch(sub) is not None)
            if not has_pref and not is_stem_match and not is_num_match:
                if not (is_digit_start and sub[-1] in "0123456789/"):
                    break
            is_anchor = (sub in anchor_words) or is_stem_match or is_num_match
            if is_anchor:
                cand_score = base_score + (wlen * wlen)
                cand_multi = base_multi + (1 if wlen >= 2 else 0)
                if cand_score > dp_score[k2] or (
                    cand_score == dp_score[k2] and cand_multi > dp_multi[k2]
                ):
                    dp_score[k2] = cand_score
                    dp_multi[k2] = cand_multi
                    dp_prev[k2] = k
                    dp_matched[k2] = True
            k2 += 1

    if dp_multi[m] == 0:
        return None

    # Backtrack chosen edges [(start, end, is_matched), ...]
    edges: list[tuple[int, int, bool]] = []
    cur = m
    while cur > 0:
        prv = dp_prev[cur]
        edges.append((bounds[prv], bounds[cur], dp_matched[cur]))
        cur = prv
    edges.reverse()
    return edges


def _resegment_hidden_token(
    token: str,
    hidden_pos: frozenset[int],
    anchor_words: frozenset[str],
    anchor_prefixes: tuple[str, ...],
    valid_prefixes: frozenset[str],
    max_word_len: int,
) -> str:
    """Exact O(N) DP word-boundary reconstruction over hidden/punctuation boundaries inside one glued token."""
    edges = _compute_dp_edges(token, hidden_pos, anchor_words, anchor_prefixes, valid_prefixes, max_word_len)
    if edges is None:
        return token
    out_parts: list[str] = []
    prev_matched = False
    for idx, (a, b, is_m) in enumerate(edges):
        if idx > 0 and (a in hidden_pos) and (prev_matched or is_m):
            out_parts.append(" ")
        out_parts.append(token[a:b])
        prev_matched = is_m
    return "".join(out_parts)


def _build_trie_regex_pattern(terms: Sequence[str]) -> str:
    """Compile literal terms into a compact prefix-trie regex (eliminates O(K*N) alternation rescans)."""
    trie: dict[str, Any] = {}
    for term in terms:
        if not term:
            continue
        node = trie
        for ch in term:
            node = node.setdefault(ch, {})
        node[""] = None
    if not trie:
        return ""

    def _emit(node: dict[str, Any]) -> str:
        has_end = "" in node
        children = sorted(k for k in node if k != "")
        if not children:
            return ""
        parts = [re.escape(ch) + _emit(node[ch]) for ch in children]
        body = parts[0] if len(parts) == 1 else "(?:" + "|".join(parts) + ")"
        if has_end:
            return "(?:" + body + ")?"
        return body

    return _emit(trie)


@lru_cache(maxsize=16)
def _compile_anchor_index(
    anchor_words: frozenset[str],
    anchor_prefixes: tuple[str, ...],
) -> tuple[frozenset[str], int, re.Pattern[str], tuple[frozenset[str], ...]]:
    """Precompute prefix lookup set, bounded max word length, & prefix-trie C-speed anchor prefilter regex."""
    max_word_len = max((len(w) for w in anchor_words), default=0)
    if anchor_prefixes:
        max_word_len = max(max_word_len, max(len(p) for p in anchor_prefixes) + 12)
    if max_word_len < 8:
        max_word_len = 8
    valid_pref_set: set[str] = set()
    for w in anchor_words:
        for plen in range(1, len(w) + 1):
            valid_pref_set.add(w[:plen])
    for p in anchor_prefixes:
        for plen in range(1, len(p) + 1):
            valid_pref_set.add(p[:plen])
    terms = [w for w in anchor_words if len(w) >= 2] + [p for p in anchor_prefixes if p]
    trie_pat = _build_trie_regex_pattern(terms)
    if not trie_pat:
        anchor_multi_re = re.compile(r"\d(?:\d|/\d)")
    elif all(t.isascii() for t in terms):
        anchor_multi_re = re.compile(r"\d(?:\d|/\d)|(?ai:" + trie_pat + ")")
    else:
        anchor_multi_re = re.compile(r"\d(?:\d|/\d)|" + trie_pat, re.IGNORECASE)
    term_charsets = tuple(sorted({frozenset(t.lower()) for t in terms}, key=len))
    return frozenset(valid_pref_set), max_word_len, anchor_multi_re, term_charsets


def _compile_char_run_re(chars: Sequence[str]) -> re.Pattern[str]:
    if len(chars) == 1:
        return re.compile(re.escape(chars[0]) + "+")
    return re.compile("[" + "".join(re.escape(c) for c in sorted(chars)) + "]+")


def _extract_hidden_positions(
    raw_span: str,
    hidden_run_re: re.Pattern[str],
    *,
    strip_all_trans: Mapping[int, None],
    collapse_trans: Mapping[int, str] | None = None,
) -> frozenset[int]:
    """Extract interior hidden-boundary offsets relative to `raw_span`'s visible chars in C-speed split."""
    if collapse_trans is None:
        if hidden_run_re.search(raw_span) is None:
            return frozenset()
        work_span = raw_span
    else:
        if len(raw_span.translate(strip_all_trans)) == len(raw_span):
            return frozenset()
        work_span = raw_span.translate(collapse_trans)
    hidden_pos: set[int] = set()
    acc = 0
    for part in hidden_run_re.split(work_span):
        if not part:
            continue
        if acc > 0:
            hidden_pos.add(acc)
        acc += len(part)
    return frozenset(hidden_pos)


def _build_resegmented_view(
    nfd: str,
    v_raw: str,
    strip_all_trans: Mapping[int, None],
    all_hidden_list: Sequence[str],
    all_hidden_chars: frozenset[str],
    has_ascii_hidden: bool,
    vis_ws_set: frozenset[str],
    distinct_vis_lower: frozenset[str],
    anchor_words: frozenset[str],
    anchor_prefixes: tuple[str, ...],
) -> str:
    """Reconstruct inter-word spaces across hidden boundaries in O(N) time & bounded O(MAX_DP_CHUNK_VIS) working RAM."""
    valid_prefixes, max_word_len, anchor_multi_re, term_charsets = _compile_anchor_index(
        anchor_words, anchor_prefixes
    )

    # Sound O(|distinct|) alphabet prefilter + C-speed trie prefilter: DP only changes `v_raw` on >=2-char anchors.
    has_digit = any(ch.isdigit() for ch in distinct_vis_lower)
    if not has_digit and not any(cs <= distinct_vis_lower for cs in term_charsets):
        return _BACKTICK_APOS_RE.sub("'", v_raw) if "`" in v_raw else v_raw
    if anchor_multi_re.search(v_raw) is None:
        return _BACKTICK_APOS_RE.sub("'", v_raw) if "`" in v_raw else v_raw

    n_vis = len(v_raw)
    margin = max_word_len
    active_spans: list[tuple[int, int]] = []
    for m in anchor_multi_re.finditer(v_raw):
        s = m.start()
        left_lim = max(0, s - margin)
        while s > left_lim and v_raw[s - 1] not in vis_ws_set:
            s -= 1
        e = m.end()
        right_lim = min(n_vis, e + margin)
        while e < right_lim and v_raw[e] not in vis_ws_set:
            e += 1
        if active_spans and s <= active_spans[-1][1]:
            if e > active_spans[-1][1]:
                active_spans[-1] = (active_spans[-1][0], e)
        else:
            active_spans.append((s, e))

    if not active_spans:
        return _BACKTICK_APOS_RE.sub("'", v_raw)

    if len(all_hidden_list) <= 16:
        hidden_run_re = _compile_char_run_re(all_hidden_list)
        collapse_trans: dict[int, str] | None = None
    else:
        h_mark = all_hidden_list[0]
        hidden_run_re = re.compile(re.escape(h_mark) + "+")
        collapse_trans = {ord(ch): h_mark for ch in all_hidden_list[1:]}

    raw_len = len(nfd)
    raw_cur = 0
    vis_cur = 0

    def _seek_raw_for_vis(target_vis: int) -> int:
        nonlocal raw_cur, vis_cur
        if target_vis <= vis_cur:
            return raw_cur
        need = target_vis - vis_cur
        while need > 0 and raw_cur < raw_len:
            if nfd[raw_cur] in all_hidden_chars:
                raw_cur += 1
                if raw_cur < raw_len and nfd[raw_cur] in all_hidden_chars:
                    if collapse_trans is None:
                        m = hidden_run_re.match(nfd, raw_cur)
                        raw_cur = m.end() if m is not None else raw_cur + 1
                    else:
                        step = 64
                        while raw_cur < raw_len:
                            probe = nfd[raw_cur : min(raw_len, raw_cur + step)]
                            if not probe.translate(strip_all_trans):
                                raw_cur += len(probe)
                                if step < 65536:
                                    step *= 2
                            elif step > 1:
                                step //= 2
                            else:
                                break
                continue
            if need == 1:
                raw_cur += 1
                vis_cur += 1
                break
            nxt = min(raw_len, raw_cur + need)
            chunk = nfd[raw_cur:nxt]
            v_cnt = (
                len(chunk)
                if (not has_ascii_hidden and chunk.isascii())
                else len(chunk.translate(strip_all_trans))
            )
            raw_cur = nxt
            vis_cur += v_cnt
            need -= v_cnt
        return raw_cur

    out: list[str] = []
    emit_vis = 0
    for vs, ve in active_spans:
        if vs > emit_vis:
            out.append(v_raw[emit_vis:vs])
        if ve - vs <= MAX_DP_CHUNK_VIS:
            r_start = _seek_raw_for_vis(vs)
            r_end = _seek_raw_for_vis(ve)
            raw_span = nfd[r_start:r_end]
            hidden_pos = _extract_hidden_positions(
                raw_span,
                hidden_run_re,
                strip_all_trans=strip_all_trans,
                collapse_trans=collapse_trans,
            )
            if hidden_pos:
                out.append(
                    _resegment_hidden_token(
                        v_raw[vs:ve],
                        hidden_pos,
                        anchor_words,
                        anchor_prefixes,
                        valid_prefixes,
                        max_word_len,
                    )
                )
            else:
                out.append(v_raw[vs:ve])
        else:
            # Windowed O(MAX_DP_CHUNK_VIS) RAM DP stitching for arbitrarily long glued anchor-rich tokens
            cur = vs
            carry_matched = False
            chunk_cache: dict[tuple[str, frozenset[int]], list[tuple[int, int, bool]] | None] = {}
            while cur < ve:
                target_end = min(ve, cur + MAX_DP_CHUNK_VIS)
                window_end = ve if target_end == ve else min(ve, target_end + 2 * max_word_len)
                r_cur = _seek_raw_for_vis(cur)
                save_r, save_v = raw_cur, vis_cur
                r_win = _seek_raw_for_vis(window_end)
                raw_cur, vis_cur = save_r, save_v
                raw_span = nfd[r_cur:r_win]
                has_leading_hidden = (
                    cur > 0
                    and (v_raw[cur - 1] not in vis_ws_set)
                    and bool(raw_span)
                    and (raw_span[0] in all_hidden_chars)
                )
                hidden_pos = _extract_hidden_positions(
                    raw_span,
                    hidden_run_re,
                    strip_all_trans=strip_all_trans,
                    collapse_trans=collapse_trans,
                )
                if hidden_pos:
                    vis_win = v_raw[cur:window_end]
                    ckey = (vis_win, hidden_pos)
                    if ckey in chunk_cache:
                        edges = chunk_cache[ckey]
                    else:
                        edges = _compute_dp_edges(
                            vis_win,
                            hidden_pos,
                            anchor_words,
                            anchor_prefixes,
                            valid_prefixes,
                            max_word_len,
                        )
                        if len(chunk_cache) < 32:
                            chunk_cache[ckey] = edges
                else:
                    edges = None
                if edges is None:
                    if carry_matched and has_leading_hidden:
                        out.append(" ")
                    out.append(v_raw[cur:target_end])
                    carry_matched = False
                    cur = target_end
                else:
                    rel_target = target_end - cur
                    prev_m = carry_matched
                    advanced = 0
                    for idx, (a, b, is_m) in enumerate(edges):
                        boundary_hidden = has_leading_hidden if (idx == 0 and a == 0) else (a in hidden_pos)
                        if (cur + a > 0) and boundary_hidden and (prev_m or is_m):
                            out.append(" ")
                        out.append(v_raw[cur + a : cur + b])
                        prev_m = is_m
                        advanced = b
                        if target_end < ve and b >= rel_target:
                            break
                    carry_matched = prev_m
                    cur += advanced
        emit_vis = ve

    if emit_vis < n_vis:
        out.append(v_raw[emit_vis:])
    joined = "".join(out)
    return _BACKTICK_APOS_RE.sub("'", joined) if "`" in joined else joined


def normalize_guard_text_views(
    text: str,
    *,
    anchor_words: frozenset[str] = frozenset(),
    anchor_prefixes: tuple[str, ...] = (),
) -> tuple[str, ...]:
    """Return deduplicated normalized guard text views in strict O(N) time & bounded working RAM.

    Disjoint hidden/control classes (classified via unique-char set in pure C, zero per-char Python tuples/lists):
      - `0` (`cc_opaque`): disallowed `Cc` controls (NUL/C0/DEL/C1 excl. TAB/LF/CR) + `Cs`/`Co`/`Cn` + `U+FFFD`
      - `1` (`blank_filler`): invisible `Lo`/`So`/blank fillers (`U+3164`, `U+115F`, `U+1160`, `U+FFA0`, `U+2800`, `U+180E`, `U+17B4`, `U+17B5`)
      - `2` (`cf_bidi_tag`): `Cf`, BiDi overrides/isolates, Tags, Variation Selectors, and `U+034F`/`U+FEFF`/`U+00AD`
      - `3` (`mark`): combining marks (`Mn`/`Mc`/`Me` excl. `U+034F` already in class `2`)

    Emits (100% independent of distinct-codepoint count `n_cps`, zero `n_cps > 4` subset-dropping cliff):
      - View 0 (`stripped`): strips all hidden/control/filler/mark/`U+FFFD` chars to `""` (fast single-pass path on clean text).
      - Fixed 4-class powerset (`<= 2^4 = 16` total class views, including full space-replacement `" "` and every
        cross-class partition of `Cc/U+FFFD`, `Lo/So-filler`, `Cf`, and `Mn/Mc/Me`).
      - When `anchor_words` is provided, at most 1 additional O(N) bounded-window DP hidden-boundary resegmented view
        defeating arbitrary intra-class / mixed-role obfuscation (1, 5, 13, or 50+ distinct `Mn`/`Cf`/`Cc`/`Lo`/`U+FFFD` cps).
    """
    nfd = _prepare_guard_nfd(text)
    distinct_chars = set(nfd)
    present_mask = 0
    has_ascii_hidden = False
    hidden_by_bit: dict[int, list[str]] = {1: [], 2: [], 4: [], 8: []}
    vis_ws_chars: list[str] = []

    for ch in distinct_chars:
        cls_bit = _classify_hidden_cp(ord(ch), unicodedata.category(ch))
        if cls_bit:
            present_mask |= cls_bit
            hidden_by_bit[cls_bit].append(ch)
            if ord(ch) < 0x80:
                has_ascii_hidden = True
        elif ch.isspace():
            vis_ws_chars.append(ch)

    if present_mask == 0:
        return (_BACKTICK_APOS_RE.sub("'", nfd) if "`" in nfd else nfd,)

    all_hidden_list = [ch for chars in hidden_by_bit.values() for ch in chars]
    strip_all_trans: dict[int, None] = {ord(ch): None for ch in all_hidden_list}
    v_raw = nfd.translate(strip_all_trans)
    v_strip = _BACKTICK_APOS_RE.sub("'", v_raw) if "`" in v_raw else v_raw

    views: list[str] = [v_strip]
    seen_views: set[str] = {v_strip}

    # Fixed 4-class powerset (<= 15 non-empty subsets -> <= 16 class views total, pure C translate + run-collapse).
    cls_bits = [1 << b for b in range(4) if (present_mask & (1 << b))]
    n_cls = len(cls_bits)
    for mask in range(1, 1 << n_cls):
        space_mask = 0
        for bit in range(n_cls):
            if mask & (1 << bit):
                space_mask |= cls_bits[bit]
        space_chars: list[str] = []
        for b_val in cls_bits:
            if b_val & space_mask:
                space_chars.extend(hidden_by_bit[b_val])
        lead = space_chars[0]
        trans_map: dict[int, str | None] = {}
        for b_val in cls_bits:
            if b_val & space_mask:
                for ch in hidden_by_bit[b_val]:
                    if ch != lead:
                        trans_map[ord(ch)] = lead
            else:
                for ch in hidden_by_bit[b_val]:
                    trans_map[ord(ch)] = None
        work = nfd.translate(trans_map) if trans_map else nfd
        if (lead * 16) in work:
            work = re.compile(re.escape(lead) + "{16,}").sub(lead, work)
        double_lead = lead + lead
        while double_lead in work:
            work = work.replace(double_lead, lead)
        raw_v = work.replace(lead, " ")
        norm_v = _BACKTICK_APOS_RE.sub("'", raw_v) if "`" in raw_v else raw_v
        if norm_v not in seen_views:
            seen_views.add(norm_v)
            views.append(norm_v)

    if anchor_words:
        all_hidden_set = frozenset(all_hidden_list)
        distinct_vis_lower: set[str] = set()
        for ch in distinct_chars:
            if ch not in all_hidden_set:
                distinct_vis_lower.update(ch.lower())
        reseg_v = _build_resegmented_view(
            nfd,
            v_raw,
            strip_all_trans,
            all_hidden_list,
            all_hidden_set,
            has_ascii_hidden,
            frozenset(vis_ws_chars),
            frozenset(distinct_vis_lower),
            anchor_words,
            anchor_prefixes,
        )
        if reseg_v not in seen_views:
            seen_views.add(reseg_v)
            views.append(reseg_v)

    return tuple(views)


def scan_unicode_counts(
    text: str,
    *,
    max_combining_stack: int = 3,
) -> dict[str, int]:
    """Scan raw text for hidden Unicode / Cc controls / invisible fillers / stacked marks / homoglyphs counts."""
    counts = {
        "cf_hidden": 0,
        "bidi_rtl": 0,
        "tag_or_steg": 0,
        "cc_control": 0,
        "combining_stack": 0,
        "homoglyph_mixed": 0,
    }
    distinct = set(text)
    freq: Counter[str] | None = Counter(text) if len(distinct) > 256 else None
    uc = unicodedata.category
    opaque_cats = _OPAQUE_BAD_CATS
    bidi_cps = _BIDI_CPS
    allowed_ctrl = _ALLOWED_CONTROL_CPS
    comb_cats = _COMBINING_CATS
    confusable_cps = _CONFUSABLE_LETTER_CPS
    bidi_chars: list[str] = []
    tag_chars: list[str] = []
    cc_chars: list[str] = []
    cf_chars: list[str] = []
    comb_chars: list[str] = []
    has_ascii_alpha = False
    has_confusable = False

    def _is_scan_skip(ch: str) -> bool:
        cat = uc(ch)
        if cat in opaque_cats or cat in comb_cats or cat == "Cf":
            return True
        cp = ord(ch)
        return (
            cp in bidi_cps
            or _is_tag_or_vs_cp(cp)
            or (cat == "Cc" and cp not in allowed_ctrl)
            or cp in (0xFEFF, 0x00AD)
        )

    for ch, ch_cnt in (freq.items() if freq is not None else ((c, 0) for c in distinct)):
        cat = uc(ch)
        if cat in opaque_cats:
            if freq is not None:
                counts["tag_or_steg"] += ch_cnt
            else:
                tag_chars.append(ch)
            continue
        cp = ord(ch)
        if cp in bidi_cps:
            if freq is not None:
                counts["bidi_rtl"] += ch_cnt
            else:
                bidi_chars.append(ch)
        elif _is_tag_or_vs_cp(cp):
            if freq is not None:
                counts["tag_or_steg"] += ch_cnt
            else:
                tag_chars.append(ch)
        elif cat == "Cc" and cp not in allowed_ctrl:
            if freq is not None:
                counts["cc_control"] += ch_cnt
            else:
                cc_chars.append(ch)
        elif cat == "Cf" or cp in (0xFEFF, 0x00AD):
            if freq is not None:
                counts["cf_hidden"] += ch_cnt
            else:
                cf_chars.append(ch)
        elif cat in comb_cats:
            comb_chars.append(ch)
        elif ("a" <= ch <= "z") or ("A" <= ch <= "Z"):
            has_ascii_alpha = True
        elif cp in confusable_cps:
            has_confusable = True

    if freq is None and (bidi_chars or tag_chars or cc_chars or cf_chars):
        if max(len(bidi_chars), len(tag_chars), len(cc_chars), len(cf_chars)) > 16:
            bucket_freq = Counter(text)
            if bidi_chars:
                counts["bidi_rtl"] = sum(bucket_freq[ch] for ch in bidi_chars)
            if tag_chars:
                counts["tag_or_steg"] = sum(bucket_freq[ch] for ch in tag_chars)
            if cc_chars:
                counts["cc_control"] = sum(bucket_freq[ch] for ch in cc_chars)
            if cf_chars:
                counts["cf_hidden"] = sum(bucket_freq[ch] for ch in cf_chars)
        else:
            if bidi_chars:
                counts["bidi_rtl"] = sum(text.count(ch) for ch in bidi_chars)
            if tag_chars:
                counts["tag_or_steg"] = sum(text.count(ch) for ch in tag_chars)
            if cc_chars:
                counts["cc_control"] = sum(text.count(ch) for ch in cc_chars)
            if cf_chars:
                counts["cf_hidden"] = sum(text.count(ch) for ch in cf_chars)
    if comb_chars and max_combining_stack >= 1:
        if len(comb_chars) == 1:
            needle = comb_chars[0] * max_combining_stack
            if needle in text:
                comb_pat = re.compile(re.escape(comb_chars[0]) + "{" + str(max_combining_stack) + ",}")
                counts["combining_stack"] = sum(1 for _ in comb_pat.finditer(text))
        elif len(comb_chars) > 64:
            lead_c = comb_chars[0]
            comb_trans = {ord(c): lead_c for c in comb_chars[1:]}
            comb_pat = re.compile(re.escape(lead_c) + "{" + str(max_combining_stack) + ",}")
            counts["combining_stack"] = sum(1 for _ in comb_pat.finditer(text.translate(comb_trans)))
        else:
            comb_pat = re.compile(
                "[" + "".join(re.escape(c) for c in sorted(comb_chars)) + "]{" + str(max_combining_stack) + ",}"
            )
            counts["combining_stack"] = sum(1 for _ in comb_pat.finditer(text))

    if has_ascii_alpha and has_confusable:
        skip_chars = (
            frozenset(c for c in distinct if _is_scan_skip(c))
            if freq is not None
            else (
                frozenset(bidi_chars)
                | frozenset(tag_chars)
                | frozenset(cc_chars)
                | frozenset(cf_chars)
                | frozenset(comb_chars)
            )
        )
        tok_has_ascii_alpha = False
        tok_has_confusable = False
        for ch in text:
            if ch in skip_chars:
                continue
            if ("a" <= ch <= "z") or ("A" <= ch <= "Z"):
                tok_has_ascii_alpha = True
            elif ord(ch) in _CONFUSABLE_LETTER_CPS:
                tok_has_confusable = True
            elif ch.isalnum() or ch == "_":
                pass
            else:
                if tok_has_ascii_alpha and tok_has_confusable:
                    counts["homoglyph_mixed"] += 1
                tok_has_ascii_alpha = False
                tok_has_confusable = False
        if tok_has_ascii_alpha and tok_has_confusable:
            counts["homoglyph_mixed"] += 1

    return counts


def scan_and_normalize_unicode(
    text: str,
    *,
    max_combining_stack: int = 3,
) -> tuple[str, dict[str, int]]:
    """Scan raw text for hidden Unicode / Cc controls / invisible fillers / stacked marks / homoglyphs."""
    return normalize_guard_text(text), scan_unicode_counts(text, max_combining_stack=max_combining_stack)
