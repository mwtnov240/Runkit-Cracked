#!/usr/bin/env python3
"""smoke_from_source.py - run the reconstructed loader from source against an extracted PyInstaller bundle.

Usage:
  python smoke_from_source.py <bundle_dir> [loader args...]

<bundle_dir> is the REA/PyInstaller extraction root that contains `PYZ.pyz/` and the PySide6 `.pyd`/DLLs.
PySide6 binary modules live both in the bundle root and inside `PYZ.pyz` (Python modules are .pyc there), so this
helper adds the bundle dirs at the end of sys.path and sets the Qt plugin platform to offscreen.

Example:
  python smoke_from_source.py C:\\Temp\\rea-extracted-... --smoke C:\\Temp\\out.json
"""
import os
import sys


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    bundle = os.path.abspath(sys.argv[1])
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    sys.path.insert(0, os.path.join(here, 'source'))
    # append so the system cryptography (which is installed and complete) wins over the bundle's partial copy
    sys.path.append(bundle)
    sys.path.append(os.path.join(bundle, 'PYZ.pyz'))
    for d in (bundle, os.path.join(bundle, 'PySide6'), os.path.join(bundle, 'shiboken6')):
        if os.path.isdir(d):
            os.add_dll_directory(d)
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    os.environ.setdefault('QT_QPA_FONTDIR', 'C:/Windows/Fonts')
    sys.argv = ['rkloader', *sys.argv[2:]]
    import rkloader.__main__ as entry
    entry.main()


if __name__ == '__main__':
    main()
