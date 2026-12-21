"""Fast loader for `hygiene_core` (keeps hooks < 30 ms under `python3 -I -B`).

`-B` forbids writing `__pycache__`, so the 40 KB core would be re-compiled on every
hook call (~14 ms). Instead its code object is marshalled into the per-user state
dir (`~/.cache/aletheia-hygiene/.core-<tag>-o<opt>-<mtime_ns>-<size>.marshal`,
0700, O_NOFOLLOW, owner-checked) and re-used until the source changes. The plugin
tree itself stays bytecode-free.
"""

from __future__ import annotations

import marshal
import os
import sys
import types


def load() -> types.ModuleType:
    cached = sys.modules.get("hygiene_core")
    if cached is not None:
        return cached
    here = os.path.dirname(os.path.abspath(__file__))
    src = os.path.join(here, "hygiene_core.py")
    st = os.stat(src)
    root = os.environ.get("ALETHEIA_HYGIENE_STATE_DIR", "").strip() or os.path.join(os.path.expanduser("~"), ".cache", "aletheia-hygiene")
    name = f".core-{sys.implementation.cache_tag}-o{sys.flags.optimize}-{st.st_mtime_ns}-{st.st_size}.marshal"
    cache = os.path.join(root, name)
    code = None
    try:
        fd = os.open(cache, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            cst = os.fstat(fd)
            if cst.st_uid == os.getuid() and not (cst.st_mode & 0o022):
                chunks = []
                while True:
                    chunk = os.read(fd, 1 << 20)
                    if not chunk:
                        break
                    chunks.append(chunk)
                code = marshal.loads(b"".join(chunks))
        finally:
            os.close(fd)
    except (OSError, ValueError, EOFError, TypeError):
        code = None
    if not isinstance(code, types.CodeType):
        with open(src, "rb") as handle:
            code = compile(handle.read(), src, "exec", dont_inherit=True)
        try:
            os.makedirs(root, mode=0o700, exist_ok=True)
            if not os.path.islink(root):
                tmp = f"{cache}.{os.getpid()}.tmp"
                wfd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
                try:
                    os.write(wfd, marshal.dumps(code))
                finally:
                    os.close(wfd)
                os.replace(tmp, cache)
        except OSError:
            pass
    module = types.ModuleType("hygiene_core")
    module.__file__ = src
    sys.modules["hygiene_core"] = module
    try:
        exec(code, module.__dict__)
    except BaseException:
        sys.modules.pop("hygiene_core", None)
        raise
    return module
