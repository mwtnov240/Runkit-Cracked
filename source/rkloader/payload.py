"""RUNKIT builds: the signed manifest, the encrypted file, and loading its code from memory.

A build file (.rkb) is  b'RKB1' + nonce(12) + AES-256-GCM(zip, aad=build id).  The zip holds
    meta.json        {"entry": "app", "modules": [...], "files": [...], "edition": ..., "version": ...}
    code/<module>    marshal'd code objects (compiled by tools/pack.py with this same Python)
    files/<path>     pictures, sounds, templates: written to the app folder (they are not secret)
The manifest is JSON signed with the owner's Ed25519 key; it pins the file's sha256 and size. The key to decrypt
comes from the server only after sign-in, so a copied build folder is useless on its own.
"""

import hashlib
import importlib.abc
import importlib.util
import io
import json
import marshal
import os
import sys
import zipfile
from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b'RKB1'
PY = f'{sys.version_info[0]}.{sys.version_info[1]}'


class BuildError(Exception):
    """Something about a build isn't right. str(e) is safe to show the player."""


def verify_manifest(raw, sig, pub_raw, kind=None):
    try:
        Ed25519PublicKey.from_public_bytes(pub_raw).verify(sig, raw)
        m = json.loads(raw.decode('utf-8'))
        if m.get('v') != 1 or (kind and m.get('kind') != kind):
            raise BuildError('The server sent the wrong kind of build.')
        return m
    except (InvalidSignature, ValueError):
        raise BuildError("The build's signature is wrong, so it won't run. Try again later.")


def sha256_file(path, chunk=1048576):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            b = f.read(chunk)
            if not b:
                return h.hexdigest()
            h.update(b)


def encrypt(zip_bytes, key, build_id):
    nonce = os.urandom(12)
    return MAGIC + nonce + AESGCM(key).encrypt(nonce, zip_bytes, build_id.encode())


def decrypt(blob, key, build_id):
    if blob[:4] != MAGIC:
        raise BuildError('That build file is damaged.')
    try:
        return AESGCM(key).decrypt(blob[4:16], blob[16:], build_id.encode())
    except InvalidTag:
        raise BuildError('That build file is damaged or not yours.')


class Build:
    """A decrypted build, held in memory."""

    def __init__(self, zip_bytes):
        z = zipfile.ZipFile(io.BytesIO(zip_bytes))
        self.meta = json.loads(z.read('meta.json'))
        if self.meta.get('py') != PY:
            raise BuildError(f"This build needs Python {self.meta.get('py')}; the loader has {PY}. Update the loader.")
        self.code = {name: z.read('code/' + name) for name in self.meta['modules']}
        self.files = {rel: z.read('files/' + rel) for rel in self.meta.get('files', [])}

    def extract(self, app_dir):
        """Write the build's files into the app folder. RUNKIT keeps its own settings and state files there too, so
only files this build ships (or the last one shipped and this one doesn't) are touched."""
        os.makedirs(app_dir, exist_ok=True)
        listing = os.path.join(app_dir, '.shipped.json')
        try:
            old = set(json.load(open(listing, encoding='utf-8')))
        except Exception:
            old = set()
        for rel in old - set(self.files):
            p = _inside(app_dir, rel)
            if p and os.path.isfile(p):
                os.remove(p)
        for rel, data in self.files.items():
            p = _inside(app_dir, rel)
            if not p:
                raise BuildError('The build has a bad file name in it.')
            try:
                if os.path.getsize(p) == len(data) and open(p, 'rb').read() == data:
                    continue
            except OSError:
                pass
            os.makedirs(os.path.dirname(p), exist_ok=True)
            tmp = p + '.new'
            with open(tmp, 'wb') as f:
                f.write(data)
            os.replace(tmp, p)
        with open(listing, 'w', encoding='utf-8') as f:
            json.dump(sorted(self.files), f)


def _inside(root, rel):
    p = os.path.normpath(os.path.join(root, rel))
    if p.startswith(os.path.normpath(root) + os.sep):
        return p
    return None


class MemoryImporter(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Serves the build's modules from memory. __file__ points into the app folder so RUNKIT finds its pictures and
sounds next to it, as it does when run from source."""

    def __init__(self, code, app_dir):
        self.code = code
        self.app_dir = app_dir

    def find_spec(self, name, path=None, target=None):
        if name not in self.code:
            return None
        spec = importlib.util.spec_from_loader(name, self, origin=os.path.join(self.app_dir, name + '.py'))
        spec.has_location = True
        return spec

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        exec(marshal.loads(self.code[module.__name__]), module.__dict__)

    def install(self):
        if self not in sys.meta_path:
            sys.meta_path.insert(0, self)
        return self
