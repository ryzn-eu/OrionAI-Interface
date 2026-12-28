#!/usr/bin/python3
"""Build a self-contained OEX for the amd64 Horizon client from the five official OEX files."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

FILES = {'orion-ai':'OrionAI_0.2.2_amd64.oex',
         'orion-desktop-environment':'OrionDesktop_1.0.57_all.oex',
         'filehub-pro':'FileHub-Pro_1.0.14_all.oex',
         'orion-doc':'OrionDocSuite_1.0.6_all.oex',
         'orion-shell':'OrionShell_1.3.4_all.oex'}


def build(release, staging):
    tree = staging / 'suite'
    shutil.copytree(Path(__file__).parent / 'suite', tree, ignore=shutil.ignore_patterns('__pycache__'))
    dest = tree / 'usr/lib/orion-suite-ota'
    rows = []
    for key, file in FILES.items():
        archive = dest / (key + '.deb')
        shutil.copyfile(release / file, archive)
        name, version, arch = [sp.check_output(['dpkg-deb','-f',archive,k],text=True).strip()
                               for k in ('Package','Version','Architecture')]
        if name != key or file.split('_')[1:] != [version,arch+'.oex']:
            raise ValueError(f'Identità non valida: {file}')
        with archive.open('rb') as stream:
            sha = hashlib.file_digest(stream, 'sha256').hexdigest()
        rows.append(dict(package=name, version=version, arch=arch, sha256=sha, size=archive.stat().st_size,
                         install_if_missing=key=='orion-ai', show_in_bloom=key=='orion-ai'))
    (dest/'index.json').write_text(json.dumps(rows, indent=2)+'\n')
    files = sorted(p for p in (tree / 'usr').rglob('*') if p.is_file())
    control = tree/'DEBIAN/control'
    size = sum((p.stat().st_size+1023)//1024 for p in files)
    control.write_text(control.read_text().replace('Section:',f'Installed-Size: {size}\nSection:'))
    with (tree/'DEBIAN/md5sums').open('w') as sums:
        for p in files:
            with p.open('rb') as stream:
                checksum = hashlib.file_digest(stream, 'md5').hexdigest()
            print(checksum, ' '+str(p.relative_to(tree)), file=sums)
    epoch = int(os.environ.get('SOURCE_DATE_EPOCH', '1798476830'))
    for p in [tree,*tree.rglob('*')]:
        p.chmod(0o755 if p.is_dir() or p in [tree/'DEBIAN/postinst',tree/'DEBIAN/postrm'] else 0o644)
        os.utime(p,(epoch,epoch))
    target=release/'OrionSuite-OTA_0.2.2_amd64.oex'
    sp.run(['dpkg-deb','--root-owner-group','-Znone','-b',tree,target],check=True,
           env=dict(os.environ,SOURCE_DATE_EPOCH=str(epoch)))
    target.chmod(0o644)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('release', type=Path)
    with tempfile.TemporaryDirectory() as work:
        build(parser.parse_args().release.resolve(), Path(work))
