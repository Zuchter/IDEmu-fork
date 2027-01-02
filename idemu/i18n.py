"""Translates what IDEmu writes outside the web page: the terminal, the notes in the console tab and logs/boot-diag.txt.

The sources keep their messages in Portuguese. The page translates them in the browser (web/i18n.js) and this module does the same in Python, with the same
tables, so each message is translated in one place. The language is the one chosen in the interface (settings.json, `ui_language`; English by default).

Stands alone (no imports from the package) because sshshell.py runs as a script.
"""
import json
import os
import re
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS = os.path.join(os.path.dirname(HERE), 'settings.json')
WEB = os.path.join(HERE, 'web')
LANGS = ('en', 'pt', 'es', 'fr', 'de', 'it', 'tr', 'ru', 'zh', 'ja')

_lock = threading.Lock()
_cache = {}


def language():
    try:
        with open(SETTINGS, encoding='utf-8') as f: lang = json.load(f).get('ui_language')
    except (OSError, ValueError, AttributeError): lang = None
    return lang if lang in LANGS else 'en'


def _js_strings(line):
    """The quoted strings of a table line: ['pt', 'en'],"""
    out = []
    for q, s in re.findall(r"""(['"])((?:\\.|(?!\1).)*)\1""", line):
        out.append(re.sub(r'\\(.)', lambda m: {'n': '\n', 't': '\t'}.get(m.group(1), m.group(1)), s))
    return out


def _base_table(src, name):
    body = src.split('/* I18N-%s-BEGIN */' % name, 1)[1].split('/* I18N-%s-END */' % name, 1)[0]
    return [p for p in (_js_strings(l) for l in body.splitlines() if l.strip().startswith('[')) if len(p) == 2]


def _rule(src, dst):
    parts = re.split(r'(%[st])', src)
    return re.compile(''.join(r'([\s\S]+?)' if i % 2 else re.escape(p) for i, p in enumerate(parts))), parts[1::2], dst


class _Table:
    """Whole strings first, then the rules (%s = copied as it is, %t = translated too), in file order, as in i18n.js."""
    def __init__(self, pairs, rules):
        self.map = {}
        for a, b in pairs: self.map.setdefault(a, b)
        self.rules = [_rule(a, b) for a, b in rules]

    def get(self, s, inner):
        core = s.strip()
        if not any(c.isalpha() for c in core): return s
        out = self.map.get(core)
        if out is None:
            out = core
            for rx, kinds, dst in self.rules:
                m = rx.fullmatch(core)
                if m:
                    vals = iter([inner(v) if k == '%t' else v for v, k in zip(m.groups(), kinds)])
                    out = re.sub(r'%[st]', lambda _: next(vals), dst)
                    break
        return s.replace(core, out, 1)


def _tables(lang):
    """The steps to `lang`: the page's base table and, for the languages in web/lang, the one that starts from English."""
    with _lock:
        if lang not in _cache:
            with open(os.path.join(WEB, 'i18n.js'), encoding='utf-8') as f: src = f.read()
            d, r = _base_table(src, 'DICT'), _base_table(src, 'RULES')
            steps = [_Table([p[::-1] for p in d], [p[::-1] for p in r]) if lang == 'pt' else _Table(d, r)]
            if lang not in ('en', 'pt'):
                pairs, rules = [], []
                with open(os.path.join(WEB, 'lang', lang + '.js'), encoding='utf-8') as f:
                    for l in f:
                        l = l.strip().rstrip(',')
                        if l.startswith('"'): pairs += json.loads('{%s}' % l).items()
                        elif l.startswith('['): rules.append(json.loads(l))
                steps.append(_Table(pairs, rules))
            _cache[lang] = steps
        return _cache[lang]


def tr(s, lang=None):
    """`s` in the interface language. Text without a translation comes back unchanged, and so does everything if the tables can't be read."""
    s = str(s)
    try: steps = _tables(lang or language())
    except (OSError, ValueError, IndexError): return s
    def step(i, v):
        return steps[i].get(v, lambda x: full(x) if i else step(0, x)) if v else v
    def full(v):
        for i in range(len(steps)): v = step(i, v)
        return v
    return full(s)


def say(*parts, **kw):
    """print() in the interface language; each part is translated by itself."""
    print(*[tr(p) for p in parts], **kw)
