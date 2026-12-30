"""Literal path hints only. Never expand shell expressions, open files or execute JS."""

import posixpath
import re
import shlex

# A literal shell payload or a direct JS filesystem read. Do not scan arbitrary JS strings.
START = re.compile(
    r"""(?P<kind>\b(?:cmd|command|CommandLine)["']?\s*:|\b(?:readFile(?:Sync)?|eval\(load\(["'][\w.-]*["']\)\))\s*\()\s*(?P<q>["'`])"""
)
READ = {"cat", "less", "head", "tail", "sed", "more", "bat", "rg", "grep", "awk"}
BRACE = re.compile(r"\{([\w.-]+(?:,[\w.-]+){1,31})\}")


def literals(text):
    """Skip escaped quotes; never resolve interpolation or evaluate the expression."""
    offset = 0
    while m := START.search(text, offset):
        i = m.end()
        while i < len(text) and text[i] != m["q"]:
            i += 2 if text[i] == "\\" else 1
        if i >= len(text):
            break
        yield (
            m["kind"].startswith("readFile"),
            text[m.end() : i].replace("\\" + m["q"], m["q"]),
        )
        offset = i + 1


def shell_paths(cmd, cwd):
    # Avoid treating content written by a here document as a series of commands.
    cmd = cmd.split("<<", 1)[0]
    # shlex treats a comment as extending to newline. Keep its boundary.
    cmd = re.sub(r"(?m)^\s*#[^\n]*$", "", cmd)
    lex = shlex.shlex(cmd.replace("\n", " ; "), posix=True, punctuation_chars=";&|<>")
    lex.whitespace_split = True
    words = []
    try:
        for token in lex:
            if token and token[0] in ";&|":
                if words:
                    cwd = yield from statement(words, cwd)
                    words = []
            else:
                words.append(token)
        if words:
            yield from statement(words, cwd)
    except ValueError:
        return


def statement(words, cwd):
    op = posixpath.basename(words[0])
    if op == "cd":
        dest = words[-1]
        return (
            posixpath.normpath(posixpath.join(cwd, dest))
            if len(words) > 1 and dest != "-"
            else ""
        )
    if op == "sed" and any(
        re.match(r"^(?:-[A-Za-z]*i|--in-place)", arg) for arg in words[1:]
    ):
        return cwd
    if op not in READ:
        return cwd
    pattern = op in {"rg", "grep", "sed", "awk"}
    skip = False
    for arg in words[1:]:
        if skip:
            skip = False
            continue
        if arg.startswith(">"):
            skip = True
            continue
        if arg.startswith("-") or arg == "<":
            continue
        if pattern:
            pattern = False
            continue
        if not arg.endswith("SKILL.md"):
            continue
        path = posixpath.normpath(posixpath.join(cwd, arg))
        brace = BRACE.search(path)
        if brace:
            for name in brace[1].split(","):
                yield path[: brace.start()] + name + path[brace.end() :]
        else:
            yield path
    return cwd


def command_reads(name, cmd, cwd):
    if "SKILL.md" not in cmd:
        return
    cwd = cwd if isinstance(cwd, str) else ""
    if name in ("exec", "functions.exec", "js"):
        for direct, source in literals(cmd):
            if direct:
                yield source
            else:
                yield from shell_paths(source, cwd)
    else:
        yield from shell_paths(cmd, cwd)
