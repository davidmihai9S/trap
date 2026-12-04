# -*- mode: python ; coding: utf-8 -*-
# Build:  py -3.12 -m PyInstaller trap_legofan_family.spec
# Output: dist/trap_legofan_family/trap_legofan_family.exe  (ship the whole folder)
from PyInstaller.utils.hooks import collect_submodules, collect_data_files

hiddenimports = ['pypresence'] + collect_submodules('metered_realtime') + collect_submodules('aiortc')
datas = collect_data_files('aiortc')

a = Analysis(
    ['trap_legofan_family.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter.test', 'unittest', 'pydoc'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='trap_legofan_family',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='trap_legofan_family',
)
