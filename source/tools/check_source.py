#!/usr/bin/env python3
"""check_source.py - compile and API-compare reconstructed source against the original bytecode.

Usage: python check_source.py [--json] [loader|runkit]
Compares:
  * loader modules: extracted loader .pyc tree
  * runkit modules: _analysis/realbuild/latest_extracted/code/<name>
Reports syntax status, line count, placeholder count, and missing top-level defs/classes or class methods.
"""
import ast
import json
import marshal
import os
import sys
import types
import py_compile
import warnings

warnings.filterwarnings('ignore')
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'source')
PYC_ROOT = r"C:\Users\mt\AppData\Local\Temp\rea-extracted-d0b05fb7-ae14-4eb0-9ef4-5bbeccc1535b\PYZ.pyz\rkloader"
RK_CODE = os.path.join(ROOT, '_analysis', 'realbuild', 'latest_extracted', 'code')
PLACEHOLDER_MARKS = ('pychd: unrecovered body', 'Unrecovered', '= ...', '# TODO: reconstruct')


def load_co(path, is_pyc):
    data = open(path, 'rb').read()
    if is_pyc:
        data = data[16:]
    return marshal.loads(data)


def orig_api(co):
    """Top-level code names and (for class bodies) their method names."""
    out = {}
    for c in co.co_consts:
        if not isinstance(c, types.CodeType):
            continue
        name = c.co_name
        if name.startswith('<'):
            continue
        nested = sorted(k.co_name for k in c.co_consts
                        if isinstance(k, types.CodeType) and not k.co_name.startswith('<'))
        is_class = bool(nested) and '__qualname__' in c.co_names
        out[name] = (nested, is_class)
    return out


def src_api(path):
    src = open(path, encoding='utf-8').read()
    tree = ast.parse(src)
    out = {}
    is_cls = {}
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out[n.name] = set()
            is_cls[n.name] = False
        elif isinstance(n, ast.ClassDef):
            out[n.name] = {m.name for m in n.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))}
            is_cls[n.name] = True
    return out, is_cls, src


def analyze(path, co):
    res = {'path': os.path.relpath(path, ROOT)}
    try:
        py_compile.compile(path, doraise=True)
        res['syntax'] = 'ok'
    except Exception as e:
        res['syntax'] = 'FAIL: ' + str(e)[:120]
        return res
    try:
        api, is_cls, src = src_api(path)
    except Exception as e:
        res['api'] = 'unparsed: ' + str(e)[:80]
        return res
    res['lines'] = src.count('\n') + 1
    res['placeholders'] = sum(src.count(m) for m in PLACEHOLDER_MARKS)
    res['notes'] = src.count('# NOTE:')
    o = orig_api(co)
    missing = sorted(k for k in o if k not in api)
    missing_methods = []
    for k, (nested, is_class) in o.items():
        if is_class and k in api and is_cls.get(k):
            mm = sorted(x for x in nested if x not in api[k])
            if mm:
                missing_methods.append(f'{k}.{mm[0]}' + (f'+{len(mm)-1}' if len(mm) > 1 else ''))
    res['missing_top'] = missing
    res['missing_methods'] = missing_methods
    return res


def main():
    rows = []
    want = [a for a in sys.argv[1:] if a in ('loader', 'runkit')]
    if not want or 'loader' in want:
        for dp, dn, fn in os.walk(PYC_ROOT):
            for f in sorted(fn):
                if not f.endswith('.pyc'):
                    continue
                rel = os.path.relpath(os.path.join(dp, f), PYC_ROOT)[:-4]
                if rel.startswith('kit' + os.sep):
                    spell = os.path.join('rkloader', 'kit', os.path.basename(rel) + '.py')
                else:
                    spell = os.path.join('rkloader', rel + '.py')
                p = os.path.join(SRC, spell)
                if not os.path.exists(p):
                    rows.append({'module': 'loader:' + rel, 'path': spell, 'syntax': 'MISSING'})
                    continue
                co = load_co(os.path.join(dp, f), True)
                r = analyze(p, co)
                r['module'] = 'loader:' + rel
                rows.append(r)
    if not want or 'runkit' in want:
        for f in sorted(os.listdir(RK_CODE)):
            p = os.path.join(RK_CODE, f)
            if not os.path.isfile(p):
                continue
            sp = os.path.join(SRC, 'runkit', f + '.py')
            if not os.path.exists(sp):
                rows.append({'module': 'runkit:' + f, 'path': 'source/runkit/' + f + '.py', 'syntax': 'MISSING'})
                continue
            co = load_co(p, False)
            r = analyze(sp, co)
            r['module'] = 'runkit:' + f
            rows.append(r)
    if '--json' in sys.argv:
        print(json.dumps(rows, indent=2))
        return
    if '--markdown' in sys.argv:
        print('| Module | Syntax | Lines | Placeholders | Notes | Missing vs original |')
        print('|---|---|---:|---:|---:|---|')
        for r in rows:
            miss = ', '.join(r.get('missing_top', []) + r.get('missing_methods', [])) or ''
            print(f"| `{r['module']}` | {r.get('syntax','?')} | {r.get('lines',0)} | {r.get('placeholders',0)} | "
                  f"{r.get('notes',0)} | {miss} |")
        return
    for r in rows:
        flags = []
        if r.get('placeholders'):
            flags.append('PH=%d' % r['placeholders'])
        if r.get('notes'):
            flags.append('NOTE=%d' % r['notes'])
        if r.get('missing_top'):
            flags.append('MISS=' + ','.join(r['missing_top'][:4]))
        if r.get('missing_methods'):
            flags.append('MISSM=' + ','.join(r['missing_methods'][:4]))
        print(f"{r['module']:34} {r.get('syntax','?'):8} {r.get('lines',0):5} {' '.join(flags)}")


if __name__ == '__main__':
    main()
