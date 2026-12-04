"""
`aletheia._strict_zone_b`: Shared fail-closed Zone-B OS-descriptor file IO and
strict exact JSON validation helpers for CS-27..CS-29 & EXP-Q46b modules.

Stdlib-only, zero bare asserts, safe under `-I -B`, `-I -O -B`, and `-I -B -W error`.
"""
from __future__ import annotations

import errno
import json
import os
from pathlib import Path
import re
import stat
import unicodedata
from typing import Any, Type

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
        st_f = os.fstat(nxt_fd)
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
) -> bytes | Path:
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
                for sub_item in reversed(sub_dirs):
                    stack.append(sub_item)
                sub_dirs.clear()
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


def _is_hidden_or_mark(ch: str) -> bool:
    cp = ord(ch)
    if cp in _ALLOWED_CONTROL_CPS:
        return False
    if (
        cp in _BIDI_CPS
        or cp in _INVISIBLE_FILLER_CPS
        or _is_tag_or_vs_cp(cp)
    ):
        return True
    cat = unicodedata.category(ch)
    return cat == "Cc" or cat in _HIDDEN_OR_MARK_CATS


def _prepare_guard_nfd(text: str) -> str:
    pre_punct = text.translate(_CONFUSABLE_PUNCT_MAP)
    nfkc = unicodedata.normalize("NFKC", pre_punct)
    mapped = nfkc.translate(_GUARD_TEXT_TRANS)
    return unicodedata.normalize("NFD", mapped)


def normalize_guard_text(text: str) -> str:
    """Canonical NFKC + homoglyph + apostrophe/dash + NFD scrubber stripping Cc/Cf/Mn/Mc/Me/Cs/Co/Cn & fillers."""
    nfd = _prepare_guard_nfd(text)
    stripped = "".join(ch for ch in nfd if not _is_hidden_or_mark(ch))
    return _BACKTICK_APOS_RE.sub("'", stripped)


def normalize_guard_text_views(text: str) -> tuple[str, ...]:
    """Return deduplicated normalized guard text views symmetric across ALL invisible/control evasion classes.

    Disjoint hidden/control classes:
      - `0` (`cc_opaque`): disallowed `Cc` controls (NUL/C0/DEL/C1 excl. TAB/LF/CR) + `Cs`/`Co`/`Cn`
      - `1` (`blank_filler`): invisible `Lo`/`So`/blank fillers (`U+3164`, `U+115F`, `U+1160`, `U+FFA0`, `U+2800`, `U+180E`, `U+17B4`, `U+17B5`)
      - `2` (`cf_bidi_tag`): `Cf`, BiDi overrides/isolates, Tags, Variation Selectors, and `U+034F`/`U+FEFF`/`U+00AD`
      - `3` (`mark`): combining marks (`Mn`/`Mc`/`Me` excl. `U+034F` already in class `2`)

    Emits:
      - View 0 (`stripped`): strips all hidden/control/filler/mark chars to `""` (fast single-pass path on clean text).
      - Full symmetric class powerset (`2^k - 1`, `<= 15` views) over all classes present in `text`, defeating
        EVERY cross-class inter-word + intra-word combination (including `Cf`-inter + `Cc`/`Lo`-intra,
        `Cc`-inter + `Lo`-intra, `Mn`-inter + `Cc`/`Cf`/`Lo`-intra, and all-invisible-to-space).
      - Intra-class distinct-codepoint symmetry when `>= 2` distinct hidden codepoints appear (e.g. `U+200B`-inter
        + `U+200C`-intra both in `Cf`), bounded cleanly in O(N) time.
    """
    nfd = _prepare_guard_nfd(text)
    segments: list[str | tuple[int, int]] = []
    vis_buf: list[str] = []
    strip_parts: list[str] = []
    present_classes: set[int] = set()
    distinct_cps: list[int] = []
    seen_cps: set[int] = set()

    for ch in nfd:
        cp = ord(ch)
        if cp in _ALLOWED_CONTROL_CPS:
            vis_buf.append(ch)
            strip_parts.append(ch)
            continue
        cat = unicodedata.category(ch)
        if cat == "Cc" or cat in _OPAQUE_BAD_CATS:
            cls = 0
        elif cp in _BLANK_FILLER_CPS:
            cls = 1
        elif (cp in _BIDI_CPS) or _is_tag_or_vs_cp(cp) or (cp in _INVISIBLE_FILLER_CPS) or (cat == "Cf"):
            cls = 2
        elif cat in _COMBINING_CATS:
            cls = 3
        else:
            vis_buf.append(ch)
            strip_parts.append(ch)
            continue
        if vis_buf:
            segments.append("".join(vis_buf))
            vis_buf.clear()
        segments.append((cls, cp))
        present_classes.add(cls)
        if cp not in seen_cps:
            seen_cps.add(cp)
            distinct_cps.append(cp)

    v_strip = _BACKTICK_APOS_RE.sub("'", "".join(strip_parts))
    if not present_classes:
        return (v_strip,)
    if vis_buf:
        segments.append("".join(vis_buf))

    views: list[str] = [v_strip]
    seen_views: set[str] = {v_strip}

    def _emit_view(space_classes: frozenset[int], space_cps: frozenset[int] = frozenset()) -> None:
        raw_v = "".join(
            seg
            if type(seg) is str
            else (" " if (seg[0] in space_classes or seg[1] in space_cps) else "")
            for seg in segments
        )
        norm_v = _BACKTICK_APOS_RE.sub("'", raw_v)
        if norm_v not in seen_views:
            seen_views.add(norm_v)
            views.append(norm_v)

    # Full symmetric powerset over all present hidden/control classes (<= 15 non-empty subsets).
    cls_list = sorted(present_classes)
    n_cls = len(cls_list)
    for mask in range(1, 1 << n_cls):
        sc = frozenset(cls_list[bit] for bit in range(n_cls) if (mask & (1 << bit)))
        _emit_view(sc)

    # Intra-class distinct-codepoint symmetry (e.g. U+200B inter-word + U+200C intra-word both in Cf).
    n_cps = len(distinct_cps)
    if 2 <= n_cps <= 4:
        for mask in range(1, (1 << n_cps) - 1):
            scp = frozenset(distinct_cps[bit] for bit in range(n_cps) if (mask & (1 << bit)))
            _emit_view(frozenset(), scp)
    elif n_cps > 4:
        all_cps = frozenset(distinct_cps)
        for cp in distinct_cps[:8]:
            _emit_view(frozenset(), frozenset({cp}))
            _emit_view(frozenset(), all_cps - {cp})

    return tuple(views)


def scan_and_normalize_unicode(
    text: str,
    *,
    max_combining_stack: int = 3,
) -> tuple[str, dict[str, int]]:
    """Scan raw text for hidden Unicode / Cc controls / invisible fillers / stacked marks / homoglyphs."""
    counts = {
        "cf_hidden": 0,
        "bidi_rtl": 0,
        "tag_or_steg": 0,
        "cc_control": 0,
        "combining_stack": 0,
        "homoglyph_mixed": 0,
    }
    comb_run = 0
    tok_has_ascii_alpha = False
    tok_has_confusable = False

    def _flush_tok() -> None:
        nonlocal tok_has_ascii_alpha, tok_has_confusable
        if tok_has_ascii_alpha and tok_has_confusable:
            counts["homoglyph_mixed"] += 1
        tok_has_ascii_alpha = False
        tok_has_confusable = False

    for ch in text:
        cp = ord(ch)
        cat = unicodedata.category(ch)
        if cp in _BIDI_CPS:
            counts["bidi_rtl"] += 1
            comb_run = 0
            continue
        if _is_tag_or_vs_cp(cp) or cat in _OPAQUE_BAD_CATS:
            counts["tag_or_steg"] += 1
            comb_run = 0
            continue
        if cat == "Cc" and cp not in _ALLOWED_CONTROL_CPS:
            counts["cc_control"] += 1
            comb_run = 0
            continue
        if cat == "Cf" or cp in (0xFEFF, 0x00AD):
            counts["cf_hidden"] += 1
            comb_run = 0
            continue
        if cat in _COMBINING_CATS:
            comb_run += 1
            if comb_run == max_combining_stack:
                counts["combining_stack"] += 1
            continue
        comb_run = 0
        if ("a" <= ch <= "z") or ("A" <= ch <= "Z"):
            tok_has_ascii_alpha = True
        elif cp in _CONFUSABLE_LETTER_CPS:
            tok_has_confusable = True
        elif ch.isalnum() or ch == "_":
            pass
        else:
            _flush_tok()
    _flush_tok()
    return normalize_guard_text(text), counts
