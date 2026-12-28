"""Resolve active plug-ins independently of untrusted session records."""
import json
import os
import re

try:
    import tomllib
except ImportError:  # Python 3.10 can still use the host's explicit inventory.
    tomllib = None


def active_plugins(home, agent):
    """Return market/plugin -> selected version (None requires a unique version)."""
    selected = {}
    if agent not in ('codex', 'claude'):
        return selected
    try:
        if agent == 'codex':
            config = home / '.codex/config.toml'
            entries = tomllib.loads(config.read_text(encoding='utf8')).get('plugins', {}) if tomllib and config.exists() else {}
            enabled = {k: v.get('enabled') for k, v in entries.items() if isinstance(v, dict)}
        else:
            settings = home / '.claude/settings.json'
            enabled = json.loads(settings.read_text(encoding='utf8')).get('enabledPlugins', {})
        for key, value in enabled.items():
            plugin, sep, market = key.partition('@')
            if sep and value is True:
                selected[market, plugin] = None
        if agent == 'codex':
            for spec in os.environ.get('RETRO_ACTIVE_PLUGINS', '').split(','):
                if spec.count('/') == 2:
                    market, plugin, version = spec.split('/')
                    if enabled.get(plugin + '@' + market) is not False:
                        selected[market, plugin] = version
    except (OSError, ValueError, AttributeError, RecursionError):
        return {}
    return selected


def plugin_skills(home, agent, safe):
    cache = home / ('.' + agent) / 'plugins/cache'
    names = set()
    for (market, plugin), version in active_plugins(home, agent).items():
        if not all(safe(x) and ':' not in x for x in (market, plugin)):
            continue
        try:
            base = cache / market / plugin
            if any(p.is_symlink() for p in (cache, cache / market, base)):
                continue
            if version is None:
                versions = [d.name for d in base.iterdir() if d.is_dir() and not d.is_symlink()
                            and (d / 'skills').is_dir()]
                if len(versions) != 1:
                    continue
                version, = versions
            if not re.fullmatch(r'[a-zA-Z0-9][\w.+-]{0,100}', version):
                continue
            root = base / version / 'skills'
            if root.parent.is_symlink() or root.is_symlink():
                continue
            for path in root.rglob('SKILL.md'):
                slug = path.parent.name
                if (safe(slug) and ':' not in slug and path.is_file() and not path.is_symlink()
                        and path.resolve().is_relative_to(root.resolve())):
                    names.add(plugin + ':' + slug)
        except (OSError, RuntimeError):
            continue
    return names


def resolver(local, plugins):
    """Bare labels need exactly one possible owner, qualified labels an exact match."""
    choices = {}
    for name in local | plugins:
        choices.setdefault(name.split(':')[-1].lower(), set()).add(name)
    qualified = {name.lower(): name for name in plugins}
    def resolve(raw):
        if ':' in raw:
            if raw.lower() in qualified:
                return qualified[raw.lower()]
            # Preserve historical local-only slug matching without exposing a prefix.
            matches = choices.get(raw.split(':')[-1].lower(), set())
            return next(iter(matches)) if len(matches) == 1 and matches <= local else None
        matches = choices.get(raw.lower(), set())
        return next(iter(matches)) if len(matches) == 1 else None
    return resolve
