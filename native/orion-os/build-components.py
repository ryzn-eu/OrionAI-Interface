#!/usr/bin/python3
"""Build original Orion OS 22 packages with the assistant overlay, without root."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import stat
import subprocess as sp
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
FILES = runpy.run_path(str(HERE/'build-suite.py'))['FILES']
CORE_SHA256 = '202ba55a637d4d0ac064510c90f4dfa5c03990bb87404982ef3278c721b7ae03'
EPOCH = int(os.environ.get('SOURCE_DATE_EPOCH', '1798476830'))
IGNORE = shutil.ignore_patterns('__pycache__', '*.py[co]', '*~', '.DS_Store')


def digest(path, kind='sha256'):
    with path.open('rb') as f:
        return hashlib.file_digest(f, kind).hexdigest()


def assets(cache, arches):
    """Only use reviewed dependencies, including the compiler classpath."""
    files = {}
    for entry in json.loads((HERE/'assets.lock.json').read_text()):
        name = entry['name']
        if name.endswith('.whl') and not any(cpu in name for cpu in arches.values()):
            continue
        path = cache/name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=cache) as folder:
                part = Path(folder)/'archive'
                sp.run(['curl', '--proto', '=https', '--proto-redir', '=https',
                        '--fail', '--location', '--retry', '2', '--output', part,
                        entry['url']], check=True)
                if digest(part) != entry['sha256']:
                    raise ValueError(f'Impronta inattesa per {name}')
                part.replace(path)
        if digest(path) != entry['sha256']:
            raise ValueError(f'File da verificare nella cache: {name}')
        files[name] = path
    return files


def classic(files, work):
    jars = [str(p) for key,p in files.items() if key.endswith('.jar')]
    runtime = [files['maven/kotlin-stdlib-2.0.21.jar'],files['maven/json-20250517.jar']]
    out = work/'desktop.jar'
    sp.run(['java', '-cp', os.pathsep.join(jars), 'org.jetbrains.kotlin.cli.jvm.K2JVMCompiler',
            '-no-stdlib', '-no-reflect', '-jvm-target', '1.8', '-cp',
            os.pathsep.join(map(str,runtime)), 'shared/Orion.kt', 'desktop/src/main/kotlin/Desktop.kt',
            '-d', out], cwd=HERE.parent, check=True)
    return [out, *runtime]


def unpack_core(core, base):
    if digest(core) != CORE_SHA256:
        raise ValueError("È richiesta l'immagine core.squashfs di Orion OS 22 del 20/12/2026")
    apps = [k for k in FILES if k != 'orion-ai']
    sp.run(['unsquashfs', '-no-progress', '-d', base, core,
            *(f'var/lib/dpkg/info/{pkg}.*' for pkg in apps)], check=True)
    owned = {}
    for pkg in apps:
        index = base/f'var/lib/dpkg/info/{pkg}.list'
        paths = {p.lstrip('/') for p in index.read_text().splitlines() if p != '/.'}
        if not paths or any('..' in Path(p).parts or not p.startswith(('usr','etc')) for p in paths):
            raise ValueError(f'Percorsi inattesi in {pkg}')
        parents = {str(d) for p in paths for d in Path(p).parents}
        owned[pkg] = sorted(paths - parents)
    sp.run(['unsquashfs', '-no-progress', '-no-wildcards', '-f', '-d', base, core,
            *(p for paths in owned.values() for p in paths)], check=True)
    return owned


def original(tree, base, pkg, paths):
    for name in paths:
        path = base/name
        if not (path.is_file() or path.is_symlink()):
            raise ValueError(f'Componente mancante: {path}')
        dest = tree/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest, follow_symlinks=False)
    admin = tree/'DEBIAN'
    admin.mkdir()
    for suffix in ('preinst','postinst','prerm','postrm','conffiles','triggers'):
        script = base/f'var/lib/dpkg/info/{pkg}.{suffix}'
        if script.is_file():
            shutil.copy2(script,admin/suffix)


def assistant(tree, cpu, files, jars):
    lib = tree/'usr/lib/orion-ai'
    for jar in jars:
        shutil.copyfile(jar, tree/'usr/share/orion'/jar.name)
    for name, path in files.items():
        if name.endswith('.zip'):
            with zipfile.ZipFile(path) as z:
                z.extractall(lib)
        elif name.endswith('.whl') and cpu in name:
            with zipfile.ZipFile(path) as z:
                if name.startswith('vosk-'):
                    (lib/'libvosk.so').write_bytes(z.read('vosk/libvosk.so'))
                elif name.startswith('onnxruntime-'):
                    z.extractall(lib, [x for x in z.namelist() if x.startswith('onnxruntime/')])
        elif name in ('model_quantized.onnx','im_nicola.bin'):
            shutil.copyfile(path,lib/name)
    for name in ('libvosk.so','model_quantized.onnx','im_nicola.bin','onnxruntime/LICENSE',
                 'onnxruntime/ThirdPartyNotices.txt','vosk-model-small-en-us-0.15/am/final.mdl',
                 'vosk-model-small-it-0.22/am/final.mdl'):
        if not (lib/name).is_file():
            raise ValueError(f'Dipendenza vocale mancante: {name}')


def package(tree, target, arch):
    admin = tree/'DEBIAN'
    paths = sorted(p for p in tree.rglob('*') if admin not in p.parents and p != admin)
    regular = [p for p in paths if not p.is_symlink() and p.is_file()]
    size = len(paths)-len(regular) + sum((p.stat().st_size+1023)//1024 for p in regular)
    control = admin/'control'
    data = re.sub('^Installed-Size: .*$', f'Installed-Size: {size}',control.read_text(),flags=re.M)
    control.write_text(re.sub('^Architecture: .*$', f'Architecture: {arch}', data,flags=re.M))
    with (admin/'md5sums').open('w') as md5:
        for p in regular:
            print(digest(p,'md5'), ' '+str(p.relative_to(tree)),file=md5)
    for p in [tree,*tree.rglob('*')]:
        if not p.is_symlink():
            executable = p.is_dir() or p.stat().st_mode & stat.S_IXUSR
            p.chmod(0o755 if executable else 0o644)
        os.utime(p,(EPOCH,EPOCH),follow_symlinks=False)
    sp.run(['dpkg-deb', '--root-owner-group', '-Zxz', '-z6', '--threads-max=2',
            '--build',tree,target],env=dict(os.environ,SOURCE_DATE_EPOCH=str(EPOCH)),check=True)
    target.chmod(0o644)
    print(digest(target), target.name, flush=True)


def build(args, work):
    out = args.release.resolve()
    out.mkdir(exist_ok=True,parents=True)
    if not args.only_ai:
        base = work/'original'
        for pkg,paths in unpack_core(args.core.resolve(),base).items():
            tree = work/pkg
            original(tree,base,pkg,paths)
            shutil.copytree(HERE/'overlay'/pkg,tree,dirs_exist_ok=True,ignore=IGNORE)
            package(tree,out/FILES[pkg],'all')
    if not args.only_apps:
        arches = {'amd64':'x86_64'}
        if args.arm64:
            arches['arm64'] = 'aarch64'
        files = assets(args.cache.resolve(), arches)
        jars = classic(files, work)
        for arch,cpu in arches.items():
            with tempfile.TemporaryDirectory(dir=work) as staging:
                tree = Path(staging)/'orion-ai'
                shutil.copytree(HERE/'overlay/orion-ai', tree, ignore=IGNORE)
                assistant(tree,cpu,files,jars)
                package(tree,out/FILES['orion-ai'].replace('amd64',arch),arch)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('release',type=Path)
    parser.add_argument('--core',type=Path,help='Orion OS 22, orion/core.squashfs')
    parser.add_argument('--cache',type=Path,default=Path.home()/'.cache/orion-oex')
    parser.add_argument('--arm64',action='store_true',help='Also build the separate ARM64 assistant')
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument('--only-ai',action='store_true')
    scope.add_argument('--only-apps',action='store_true')
    opts = parser.parse_args()
    if not opts.only_ai and not opts.core:
        parser.error('--core is required unless --only-ai is used')
    with tempfile.TemporaryDirectory() as working:
        build(opts,Path(working))
