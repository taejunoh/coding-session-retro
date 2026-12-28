"""Recognize common verification attempts without evaluating recorded code."""
import re
import shlex

# Only inspect literal commands in Codex's JavaScript tool wrapper.
_LITERAL = re.compile(
    r"""\bexec_command\s*\(\s*\{\s*["']?cmd["']?\s*:\s*(?P<q>[`"'])"""
    r"""(?P<body>(?:\\.|(?!(?P=q))[^\\])*)(?P=q)""", re.S)
_GRADLE = re.compile(r'test(?:[A-Z]\w*UnitTest|UnitTest)?|connected(?:[A-Z]\w*)?AndroidTest|check')


def _matches(words):
    i = 0
    while i < len(words) and (words[i] in ('env', 'xcrun') or re.match(r'\w+=', words[i])):
        i += 1
    if i == len(words):
        return False
    exe, args = words[i].rsplit('/', 1)[-1], words[i + 1:]
    if exe == 'pytest':
        return True
    if re.fullmatch(r'python(?:\d+(?:\.\d+)?)?', exe):
        for index, arg in enumerate(args):
            if arg == '-m':
                return index + 1 < len(args) and args[index + 1] in ('unittest', 'pytest')
            if not arg.startswith('-') or arg in ('-c', '--'):
                return False
    if exe == 'xcodebuild':
        return any(arg in ('test', 'test-without-building') and
                   (not j or args[j-1] not in ('-scheme', '-target', '-configuration', '-workspace', '-project'))
                   for j, arg in enumerate(args))
    if exe in ('gradlew', 'gradle'):
        return any(_GRADLE.fullmatch(arg.split(':')[-1]) and
                   (not j or args[j-1] not in ('-x', '--exclude-task', '--tests'))
                   for j, arg in enumerate(args))
    if exe == 'git':
        return args[:1] == ['diff'] and '--check' in args
    if exe == 'npx':
        return args[:2] == ['playwright', 'test']
    if exe == 'node':
        return args[:1] == ['--test']
    if exe == 'npm' and args[:2] == ['run', 'test']:
        return True
    return exe in ('npm', 'cargo', 'go', 'flutter', 'swift') and args[:1] == ['test']


def _shell(cmd):
    # Stop at heredocs so source files and pasted examples do not become commands.
    lexer = shlex.shlex(cmd.replace('\\\n', ''), posix=True, punctuation_chars=';&|\n<')
    lexer.whitespace = ' \t\r'
    lexer.whitespace_split = True
    words = []
    try:
        for word in lexer:
            if word.startswith('<<'):
                return _matches(words)
            if re.fullmatch(r'[;&|\n]+', word):
                if _matches(words):
                    return True
                words = []
            else:
                words.append(word)
    except ValueError:  # Incomplete quoted command
        return False
    return _matches(words)


def has_check(cmd: str) -> bool:
    """Count at most one signal per tool call, regardless of exit status."""
    cmd = cmd[:65536]  # Bound parsing work for large script and file payloads.
    if not any(key in cmd for key in ('test', 'check', 'gradle')):
        return False
    if 'exec_command' in cmd:
        return any(_shell(m['body']) for m in _LITERAL.finditer(cmd))
    return _shell(cmd)
