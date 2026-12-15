#!/usr/bin/env python3
"""clean_skeleton.py - remove pychd compiler-artifact class attributes from still-partial skeleton files.

pychd's rule pass renders CPython's synthetic class-body constants (`__firstlineno__`, `__static_attributes__`,
`__classdictcell__`, `__classcell__`) as class attributes. `__classcell__ = ...` in particular makes the class fail
to import (`TypeError: __classcell__ must be a nonlocal cell`), so partial modules keep declarations but drop those
synthetic lines.

Usage: python clean_skeleton.py [--apply]
Without --apply it only lists affected files/lines.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PAT = re.compile(r'^\s*__(classcell|classdictcell|static_attributes|firstlineno)__\s*=.*$')


def main():
    apply = '--apply' in sys.argv
    count = 0
    for sub in ('rkloader', 'runkit'):
        for dp, dn, fn in os.walk(os.path.join(ROOT, 'source', sub)):
            for f in fn:
                if not f.endswith('.py'):
                    continue
                p = os.path.join(dp, f)
                src = open(p, encoding='utf-8').read()
                lines = src.splitlines(keepends=True)
                keep = [ln for ln in lines if not PAT.match(ln)]
                if len(keep) != len(lines):
                    count += len(lines) - len(keep)
                    print(('CLEAN ' if apply else 'would clean ') + os.path.relpath(p, ROOT) + f' ({len(lines)-len(keep)} lines)')
                    if apply:
                        open(p, 'w', encoding='utf-8', newline='').write(''.join(keep))
    print('removed lines:', count if apply else 0, '(dry run)' if not apply else '')


if __name__ == '__main__':
    main()
