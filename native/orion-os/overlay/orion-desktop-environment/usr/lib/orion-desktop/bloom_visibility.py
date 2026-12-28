"""Bloom-only visibility policy, checked before painting either Bloom surface.
Never writes or deletes desktop launchers, Wine prefixes or menu preferences.
"""
import os,re,shlex,configparser
from pathlib import Path
from functools import lru_cache
import windows_menu
import app_folders

SYSTEM_IDS={
 'minios-installer.desktop','minios-image-builder.desktop','minios-configurator.desktop',
 'orion-os-installer.desktop','orion-image-builder.desktop','orion-configurator.desktop',
 'orion-build-release.desktop','orion-release-builder.desktop','orion-about.desktop',
 'orion-info.desktop','orion-system-info.desktop','orion-system-information.desktop',
 'orion-os-info.desktop','orion-os-about.desktop','orion-release-info.desktop',
 'orion-kernel-info.desktop','orion-distribution-info.desktop','xfce4-about.desktop',
 'minios-about.desktop','minios-info.desktop','minios-system-info.desktop',
 'minios-system-information.desktop','minios-release-info.desktop',
 'orion-release-notes.desktop','minios-release-notes.desktop','release-notes.desktop',
 'orion-releasenotes.desktop','minios-releasenotes.desktop','debian-release-notes.desktop',
}
SYSTEM_NAMES={windows_menu.norm(n) for n in (
 'Orion OS Installer','MiniOS Installer','Orion Image Builder','MiniOS Image Builder',
 'MiniOS Configurator','Orion Configurator','Orion OS Configurator','Orion Build Release',
 'Orion Release Builder','Installazione di Orion OS','Orion OS 22',
 'Informazioni su OrionOS','Informazioni su Orion OS','Informazioni su MiniOS',
 'Informazioni su Xfce','About OrionOS','About Orion OS','About MiniOS','About Xfce',
 'Orion About','Orion Info','Orion System Info','Orion System Information','Orion OS Info',
 'Orion Release Info','Orion Kernel Info','Orion Distribution Info','MiniOS System Info',
 'Informazioni di sistema Orion','Informazioni di sistema OrionOS','Informazioni di sistema Orion OS',
 'Informazioni sul sistema Orion OS','Informazioni sulla distribuzione Orion OS',
 'Informazioni sul kernel Orion OS','Release Notes','Release Note','Note di rilascio',
 'Note della versione','OrionOS Release Notes','Orion OS Release Notes','MiniOS Release Notes',
 'Debian Release Notes','Note di rilascio OrionOS','Note di rilascio MiniOS',
)}
SYSTEM_EXEC=re.compile(r'(?i)(?:^|[\s/"\'])(?:orion-(?:about|info|system-info(?:rmation)?|os-info|os-about|release-info|release-notes|kernel-info|distribution-info|os-installer|image-builder|configurator|build-release|release-builder)|minios-(?:about|info|system-info(?:rmation)?|release-info|release-notes|installer|image-builder|configurator)|xfce4-about)(?=$|[\s"\'])')
WINE_IDS={'wine.desktop','winecfg.desktop','wine-winecfg.desktop','wine-uninstaller.desktop','wine-browsedrive.desktop','wine-regedit.desktop','wine-notepad.desktop','wine-wineboot.desktop','wine-winetricks.desktop','wine-winemine.desktop','wine-programs-wine-winecfg.desktop','wine-programs-wine-uninstall-wine-software.desktop','wine-programs-wine-browse-c-drive.desktop'}
WINE_NAMES={windows_menu.norm(n) for n in ('Wine','Wine Windows Program Loader','Wine Windows Application Loader','Caricatore di programmi Windows Wine','Configure Wine','Wine Configuration','Configurazione di Wine','Configura Wine','Winecfg','Browse C: Drive','Browse C Drive','Esplora unità C:','Uninstall Wine Software','Disinstalla software Wine','Wine Uninstaller','Wine Regedit','Wine Notepad','Wine File Manager','Wine Boot','Wine Explorer','Wine Help','Wine Release Notes')}
WINE_AUX=re.compile(r'(?i)(?:^|[\s_.-])(?:release[\s_.-]*notes?|readme|uninstall(?:er)?|disinstall(?:a|azione)|setup|installer|maintenance|crash[\s_.-]*reporter)(?:$|[\s_.-])')
WINE_CMD=re.compile(r'(?i)(?:^|[\s/\\"\'])(?:winecfg|wineboot|wineserver|regedit|uninstaller|winefile)(?:\.exe)?(?=$|[\s"\'])')

def hidden(ident,entry,state):
    ident=str(ident).casefold()
    # ORION_SNAPSHOT_BLOOM_V1
    import release_access
    if not release_access.allowed(ident):return True
    if any(str(entry.get(k,'')).strip().casefold()=='true' for k in ('Hidden','NoDisplay','X-Orion-WindowsComponent')):return True
    names=[str(v) for k,v in entry.items() if k=='Name' or k.startswith('Name[')] or [str(entry.get('name',''))]
    command=str(entry.get('Exec',entry.get('exec','')))
    if ident in SYSTEM_IDS or SYSTEM_EXEC.search(command) or any(windows_menu.norm(n) in SYSTEM_NAMES for n in names):return True
    if ident in WINE_IDS or any(windows_menu.norm(n) in WINE_NAMES for n in names):return True
    if any(app_folders.blocked(ident,n) for n in names):return True
    if windows_menu.is_hidden(ident,entry,state):return True
    if windows_menu.windows_entry(ident,entry):
        if WINE_CMD.search(command):return True
        if any(WINE_AUX.search(n) for n in names):return True
    return False

def roots():
    return list(dict.fromkeys([Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')/'applications',*[Path(p)/'applications' for p in (os.environ.get('XDG_DATA_DIRS') or '/usr/local/share:/usr/share').split(':') if p and Path(p).is_absolute()]]))

@lru_cache(maxsize=4096)
def _read(path,inode,size,mtime,ctime):
    c=configparser.ConfigParser(interpolation=None,strict=False);c.optionxform=str
    try:
        c.read(path,encoding='utf-8-sig');return dict(c['Desktop Entry'])
    except (OSError,ValueError,KeyError,configparser.Error):return {}

def read(path):
    try:
        st=path.stat();return _read(str(path),st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
    except OSError:return {}

def visible_apps(apps,synthetic=()):
    """Revalidate even a stale asynchronous scan, before creating any hit target.
    Earlier XDG roots shadow later ones, including hidden user overrides.
    Only the original three synthetic branded applications may lack a launcher.
    """
    state=windows_menu.read_state();index={}
    for root in roots():
        for path in sorted(root.rglob('*.desktop')) if root.is_dir() else ():
            index.setdefault(str(path.relative_to(root)).replace('/','-'),path)
    synthetic=set(synthetic)
    def keep(app):
        if 'folder' in app:
            children=[v for a in app['folder'] if (v:=keep(a)) is not None]
            return dict(app,folder=children) if children else None
        ident=app.get('id','');path=index.get(ident)
        if path is None and app.get('file'):
            candidate=Path(app['file'])
            if candidate.is_file():path=candidate
        if hidden(ident,app,state):return None
        if path is not None:
            e=read(path)
            if not e or e.get('Type')!='Application' or not e.get('Exec') or hidden(ident,e,state):return None
            if windows_menu.windows_entry(ident,e):
                from neutron_remove import stale_entry
                if stale_entry(path):return None
        elif ident not in synthetic:return None
        return app
    return [v for a in apps if (v:=keep(a)) is not None]
