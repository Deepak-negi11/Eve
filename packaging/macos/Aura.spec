# PyInstaller spec for /Applications/Aura.app. Build with packaging/macos/build_app.sh.
# -*- mode: python ; coding: utf-8 -*-

import os
from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, '..', '..'))
VERSION = '1.1.0'
BUNDLE_ID = 'local.aura.app'  # Also the launchd label in core/macos_agent.py.
ICON = os.path.join(ROOT, 'build', 'Aura.icns')

hidden = (
    collect_submodules('uvicorn')
    + collect_submodules('core')
    + collect_submodules('api')
    + collect_submodules('services')
    + ['webview.platforms.cocoa', 'pynput.keyboard._darwin', 'pynput.mouse._darwin']
)

a = Analysis(
    [os.path.join(ROOT, 'main.py')],
    pathex=[ROOT],
    datas=[
        (os.path.join(ROOT, 'web'), 'web'),
        (os.path.join(ROOT, 'overlay_config.json'), '.'),
    ],
    hiddenimports=hidden,
    excludes=['tkinter', 'webview.platforms.qt', 'webview.platforms.gtk',
              'webview.platforms.winforms', 'webview.platforms.edgechromium',
              'webview.platforms.cef', 'webview.platforms.mshtml', 'webview.platforms.android'],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Aura',
    console=False,
    target_arch='arm64',
    codesign_identity=None,
)

coll = COLLECT(exe, a.binaries, a.datas, name='Aura')

app = BUNDLE(
    coll,
    name='Aura.app',
    icon=ICON if os.path.exists(ICON) else None,
    bundle_identifier=BUNDLE_ID,
    version=VERSION,
    info_plist={
        'CFBundleName': 'Aura',
        'CFBundleDisplayName': 'Aura',
        'CFBundleShortVersionString': VERSION,
        'CFBundleVersion': VERSION,
        'LSApplicationCategoryType': 'public.app-category.productivity',
        'LSMinimumSystemVersion': '13.0',
        # Menu bar app: no Dock icon or Command-Tab entry; it never steals focus.
        'LSUIElement': True,
        # Do not let App Nap slow hotkey responses while Aura is in the background.
        'NSAppSleepDisabled': True,
        'NSHighResolutionCapable': True,
        'NSSupportsAutomaticTermination': False,
        'NSSupportsSuddenTermination': False,
    },
)
