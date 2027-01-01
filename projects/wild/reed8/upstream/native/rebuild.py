#!/usr/bin/env python3
"""Build upstream runtc without installing packages and run the DS1307 checks."""
# SPDX-License-Identifier: GPL-2.0-or-later
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent


def inputs(cache, fetch):
    for line in (HERE / 'sources.txt').read_text().splitlines():
        sha, name, url = line.split()
        path = cache / name
        if not path.exists() and fetch:
            path.parent.mkdir(parents=True, exist_ok=True)
            data = subprocess.check_output(['curl', '-fsSL', '--retry', '2', url])
            if hashlib.sha256(data).hexdigest() != sha:
                raise ValueError(f'Unexpected download for {url}')
            path.write_bytes(data)
        if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            raise ValueError(f'Mismatched input: {path}')
        yield path


def extract(package, root):
    # Only copy regular files. Never run a package installation script.
    with subprocess.Popen(['dpkg-deb', '--fsys-tarfile', package],
                          stdout=subprocess.PIPE) as proc:
        with tarfile.open(mode='r|', fileobj=proc.stdout) as archive:
            for entry in archive:
                name = Path(entry.name)
                if not entry.isfile() or name.is_absolute() or '..' in name.parts:
                    continue
                if name.suffix != '.h' and name.name not in (
                        'tcc', 'crt1.o', 'crti.o', 'crtn.o', 'libtcc1.a'):
                    continue
                if name.is_relative_to('usr/include/linux') and name.name not in (
                        'falloc.h', 'limits.h', 'errno.h', 'types.h', 'posix_types.h',
                        'stat.h', 'stddef.h', 'const.h', 'param.h', 'time_types.h'):
                    continue
                dest = root / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(archive.extractfile(entry).read())
        proc.stdout.read()
        if proc.wait():
            raise RuntimeError(f'Could not unpack {package}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', required=True, type=Path, help='Local inputs directory')
    parser.add_argument('--fetch', action='store_true', help='Fetch missing inputs over HTTPS')
    parser.add_argument('--appdir', type=Path, help='Extracted sigrok-cli AppImage. Omit to only verify inputs.')
    args = parser.parse_args()
    cache = args.cache.resolve()
    files = list(inputs(cache, args.fetch))
    print(f'Verified {len(files)} build and test inputs.', flush=True)
    if not args.appdir:
        return
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        for path in files:
            if path.suffix == '.deb':
                extract(path, root)
            elif path.is_relative_to(cache / 'include'):
                dest = root / path.relative_to(cache)
                dest.parent.mkdir(parents=True, exist_ok=True)
                # runtc uses no version macros. The template suffices here.
                if dest.name == 'version.h.in':
                    dest = dest.with_suffix('')
                dest.write_bytes(path.read_bytes())
        (root / 'include/config.h').write_text(
            '#define DECODERS_DIR NULL\n#define HAVE_SRD_SESSION_SEND_EOF 1\n')
        cc = root / 'usr/bin/tcc'
        if not os.access(cc, os.X_OK):
            cc.chmod(0o755)
        multi = root / 'usr/lib/x86_64-linux-gnu'
        inc = root / 'usr/include'
        dirs = [multi / 'tcc/include', root / 'include', inc / 'python3.8',
                inc / 'glib-2.0', multi / 'glib-2.0/include', inc / 'x86_64-linux-gnu', inc]
        suite = cache / 'sigrok-test'
        subprocess.run([cc, f'-B{multi}/tcc', '-nostdinc', *[f'-I{d}' for d in dirs],
                        '-c', suite / 'decoder/runtc.c', '-o', root / 'runtc.o'], check=True)
        libs = args.appdir.resolve() / 'usr/lib'
        binary = root / 'runtc'
        subprocess.run(['ld', '-o', binary, '--dynamic-linker', '/lib64/ld-linux-x86-64.so.2',
                        '-rpath-link', libs, multi / 'crt1.o', multi / 'crti.o', root / 'runtc.o',
                        libs / 'libsigrok.so.4', libs / 'libsigrokdecode.so.4',
                        libs / 'libpython3.8.so.1.0', libs / 'libglib-2.0.so.0',
                        '/lib/x86_64-linux-gnu/libc.so.6', multi / 'tcc/libtcc1.a',
                        multi / 'crtn.o'], check=True)
        print('runtc SHA-256', hashlib.sha256(binary.read_bytes()).hexdigest(), flush=True)
        subprocess.run([sys.executable, '-IBS', HERE / 'verify_pdtest.py',
                        '--appdir', args.appdir, '--sigrok-test', suite, '--runtc', binary],
                       check=True)


if __name__ == '__main__':
    main()
