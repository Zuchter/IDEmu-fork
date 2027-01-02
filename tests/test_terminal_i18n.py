"""idemu/i18n.py: what IDEmu prints follows the interface language and matches what the page shows."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tests'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import i18n_check  # noqa: E402
from idemu import __main__ as cli, i18n  # noqa: E402
from test_i18n import find_node  # noqa: E402

CASES = [
    'IDEmu: interface em',
    'iDrive 8: 30 s: HMI ligado ao renderizador, aguardando o primeiro quadro',
    'iDrive 8: 60 s: HMI iniciado, mas o renderizador não achou nenhum canal do guest; o dispositivo de toque não existia (idemuinput); memória do HMI parada há 90 s',
    'ssh: sshd ouvindo em 127.0.0.1:2222 (pid 7)', 'boot rápido falhou (RuntimeError: o QEMU terminou (1); veja logs/qemu.log); fazendo boot completo',
    'não consegui abrir a pasta: xdg-open não encontrado', 'Unknown signal: foo', 'Pronto', '  Parar ', 'F30 $1 \\1', '12:30', '', 'não existe tradução para isto',
]

NODE = r"""
const fs = require('fs'), vm = require('vm'), path = require('path');
const [web, langs, cases] = [process.argv[1], JSON.parse(process.argv[2]), JSON.parse(process.argv[3])], out = {};
const ctx = { window: {}, document: { documentElement: {} } }; ctx.IDE = ctx.window.IDE = {};
const files = ['i18n.js'].concat(langs.filter((l) => l !== 'en' && l !== 'pt').map((l) => path.join('lang', l + '.js')));
vm.createContext(ctx); for (const f of files) vm.runInContext(fs.readFileSync(path.join(web, f), 'utf8'), ctx);
for (const l of langs) { ctx.IDE.setLang(l); out[l] = cases.map((c) => ctx.IDE.t(c)); }
console.log(JSON.stringify(out));
"""


class TerminalTest(unittest.TestCase):
    def test_english(self):
        self.assertEqual([i18n.tr(c, 'en') for c in CASES[:5]], [
            'IDEmu: interface at',
            'iDrive 8: 30 s: HMI connected to the renderer, waiting for the first frame',
            'iDrive 8: 60 s: HMI started, but the renderer has not found any guest channel; the touch device did not exist (idemuinput); HMI memory unchanged for 90 s',
            'ssh: sshd listening on 127.0.0.1:2222 (pid 7)', 'fast boot failed (RuntimeError: QEMU exited (1); see logs/qemu.log); doing a full boot'])

    def test_portuguese_stays(self):
        for c in CASES[:5]: self.assertEqual(i18n.tr(c, 'pt'), c)

    @unittest.skipUnless(find_node(), 'node not found')
    def test_same_as_the_page(self):
        """Every table entry, in every language, gives the same text here and in web/i18n.js."""
        pairs, rules = i18n_check.load_tables()
        cases = CASES + [s for p in pairs for s in p] + [s.replace('%s', '7').replace('%t', 'Pronto') for r in rules for s in r]
        r = subprocess.run([find_node(), '-e', NODE, i18n.WEB, json.dumps(i18n.LANGS), json.dumps(cases)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8')
        self.assertEqual(r.returncode, 0, r.stderr)
        for lang, want in json.loads(r.stdout).items():
            for c, w in zip(cases, want): self.assertEqual(i18n.tr(c, lang), w, (lang, c))

    def test_language_setting(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(i18n, 'SETTINGS', os.path.join(tmp, 'settings.json')):
            self.assertEqual(i18n.language(), 'en')
            for text, want in (('{"ui_language": "pt"}', 'pt'), ('{"ui_language": "xx"}', 'en'), ('{', 'en'), ('[]', 'en')):
                with open(i18n.SETTINGS, 'w') as f: f.write(text)
                self.assertEqual(i18n.language(), want)

    def test_missing_tables_do_not_stop_idemu(self):
        with mock.patch.object(i18n, 'WEB', os.path.join(ROOT, 'missing')), mock.patch.dict(i18n._cache, clear=True):
            self.assertEqual(i18n.tr('Pronto', 'en'), 'Pronto')

    def test_usage(self):
        out = io.StringIO()
        with mock.patch.object(i18n, 'language', lambda: 'en'), contextlib.redirect_stdout(out): self.assertEqual(cli.main([]), 0)
        self.assertFalse([l for l in out.getvalue().splitlines() if i18n_check.looks_pt(l)], out.getvalue())


if __name__ == '__main__':
    unittest.main()
