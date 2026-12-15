#!/usr/bin/env python3
"""compare_bytecode.py - compile reconstructed source and compare each function's bytecode with the original.

Usage:
  python compare_bytecode.py all          # every loader + runkit module
  python compare_bytecode.py loader:<name>
  python compare_bytecode.py runkit:<name>

Comparison ignores line numbers and jump offsets (jump targets are normalized to instruction indices) and
the synthetic class-body constants (__firstlineno__, __static_attributes__, __classdictcell__, __classcell__).
It compares opcode sequences, names, constants, and call/keyword arguments.
"""
import dis
import marshal
import os
import sys
import types
import warnings

warnings.filterwarnings('ignore')
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'source')
PYC_ROOT = r"C:\Users\mt\AppData\Local\Temp\rea-extracted-d0b05fb7-ae14-4eb0-9ef4-5bbeccc1535b\PYZ.pyz\rkloader"
RK_CODE = os.path.join(ROOT, '_analysis', 'realbuild', 'latest_extracted', 'code')
IGNORE_CONSTS = {'__firstlineno__', '__static_attributes__', '__classdictcell__', '__classcell__'}
SKIP_OPS = {'CACHE', 'RESUME', 'EXTENDED_ARG', 'NOP'}


def load_co(path, is_pyc):
    data = open(path, 'rb').read()
    if is_pyc:
        data = data[16:]
    return marshal.loads(data)


def walk(co, out, prefix=''):
    if co.co_name.startswith('<') and co.co_name not in ('<lambda>', '<listcomp>', '<setcomp>', '<dictcomp>', '<genexpr>', '<module>'):
        return
    key = co.co_qualname
    out.setdefault(key, []).append(co)
    for c in co.co_consts:
        if isinstance(c, types.CodeType):
            walk(c, out, key)


def norm_const(v):
    if isinstance(v, types.CodeType):
        return '<code %s>' % v.co_name
    if isinstance(v, tuple):
        return tuple(norm_const(x) for x in v)
    if isinstance(v, frozenset):
        return ('frozenset', tuple(sorted(map(str, v))))
    return v


def normalize(co):
    ins = list(dis.get_instructions(co, show_caches=False))
    # map offsets to indices in the filtered instruction list
    filtered = [i for i in ins if i.opname not in SKIP_OPS]
    idx = {i.offset: n for n, i in enumerate(filtered)}
    out = []
    pending_map = None
    for n, i in enumerate(filtered):
        op = i.opname
        val = i.argval
        if op in ('LOAD_CONST', 'RETURN_CONST'):
            if isinstance(val, str) and val in IGNORE_CONSTS:
                # skip the constant and the following STORE_NAME/STORE_ATTR of the same synthetic field
                pending_map = val
                continue
            val = norm_const(val)
        if pending_map is not None:
            # the instruction after LOAD_CONST synthetic field is the *name* in the argval, not the value
            pending_map = None
        if op in ('JUMP_FORWARD', 'JUMP_BACKWARD', 'JUMP_BACKWARD_NO_INTERRUPT', 'POP_JUMP_IF_FALSE',
                  'POP_JUMP_IF_TRUE', 'POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE', 'FOR_ITER', 'SEND',
                  'JUMP_ABSOLUTE', 'JUMP_IF_FALSE_OR_POP', 'JUMP_IF_TRUE_OR_POP'):
            if isinstance(val, int) and val in idx:
                val = ('target', idx[val])
        if op == 'KW_NAMES':
            val = norm_const(val)
        if op.startswith('LOAD_') or op.startswith('STORE_') or op.startswith('DELETE_'):
            # argument names/constants already covered; numeric small ints normalized via argval
            pass
        out.append((op, val))
    # drop synthetic class-body stores: NAME -> STORE_NAME where NAME in IGNORE_CONSTS
    cleaned = []
    skip_next = False
    for op, val in out:
        if skip_next and op == 'STORE_NAME':
            skip_next = False
            continue
        skip_next = False
        if op == 'LOAD_CONST' and isinstance(val, str) and val in IGNORE_CONSTS:
            skip_next = True
            continue
        if op == 'LOAD_NAME' and isinstance(val, str) and val in IGNORE_CONSTS:
            skip_next = True
            continue
        cleaned.append((op, val))
    return cleaned, list(co.co_varnames), list(co.co_names)


def compare_co(orig, new):
    o_ops, o_vars, o_names = normalize(orig)
    n_ops, n_vars, n_names = normalize(new)
    diffs = []
    if len(o_ops) != len(n_ops):
        diffs.append(f'len {len(o_ops)} != {len(n_ops)}')
    for k, (a, b) in enumerate(zip(o_ops, n_ops)):
        if a != b:
            diffs.append(f'@{k}: {a} != {b}')
            break
    # compare argument/default counts (names may be renamed only if clearly different)
    if (orig.co_argcount, orig.co_kwonlyargcount, orig.co_posonlyargcount) != (new.co_argcount, new.co_kwonlyargcount, new.co_posonlyargcount):
        diffs.append(f'args {orig.co_argcount}/{orig.co_kwonlyargcount}/{orig.co_posonlyargcount} != {new.co_argcount}/{new.co_kwonlyargcount}/{new.co_posonlyargcount}')
    return not diffs, diffs[:3]


def check(name):
    if name.startswith('loader:'):
        rel = name.split(':', 1)[1]
        pyc = os.path.join(PYC_ROOT, rel + '.pyc')
        src = os.path.join(SRC, 'rkloader', rel + '.py')
        is_pyc = True
    else:
        nm = name.split(':', 1)[1]
        pyc = os.path.join(RK_CODE, nm)
        src = os.path.join(SRC, 'runkit', nm + '.py')
        is_pyc = False
    if not os.path.exists(src):
        return f'{name}: MISSING {src}'
    try:
        orig = load_co(pyc, is_pyc)
        tree = compile(open(src, encoding='utf-8').read(), src, 'exec')
    except Exception as e:
        return f'{name}: COMPILE FAIL {e}'
    om, nm_ = {}, {}
    walk(orig, om)
    walk(tree, nm_)
    matched = 0
    total = 0
    problems = []
    for key, olist in om.items():
        nlist = nm_.get(key, [])
        for a, b in zip(olist, nlist):
            total += 1
            ok, diffs = compare_co(a, b)
            if ok:
                matched += 1
            else:
                problems.append(f'{key}: ' + '; '.join(diffs))
        if len(olist) != len(nlist):
            problems.append(f'{key}: count {len(olist)} != {len(nlist)}')
    return (f'{name}: {matched}/{total} functions match' + ('' if not problems else '\n    ' + '\n    '.join(problems[:8])))


def all_names():
    names = []
    for dp, dn, fn in os.walk(PYC_ROOT):
        for f in sorted(fn):
            if f.endswith('.pyc'):
                rel = os.path.relpath(os.path.join(dp, f), PYC_ROOT)[:-4]
                names.append('loader:' + rel)
    for f in sorted(os.listdir(RK_CODE)):
        if os.path.isfile(os.path.join(RK_CODE, f)):
            names.append('runkit:' + f)
    return names


if __name__ == '__main__':
    args = sys.argv[1:]
    if not args or args[0] == 'all':
        targets = all_names()
    elif args[0] in ('loader', 'runkit'):
        targets = [n for n in all_names() if n.startswith(args[0] + ':')]
    else:
        targets = args
    for t in targets:
        print(check(t))
