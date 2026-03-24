# -*- mode: python ; coding: utf-8 -*-

import os

block_cipher = None
project_dir = os.path.dirname(os.path.abspath(SPEC))

a = Analysis(
    [os.path.join(project_dir, 'run_app.py')],
    pathex=[project_dir],
    binaries=[],
    datas=[
        (os.path.join(project_dir, 'timecalc', 'templates'), 'timecalc/templates'),
    ],
    hiddenimports=[
        'timecalc',
        'timecalc.config',
        'timecalc.db',
        'timecalc.daemon',
        'timecalc.tracker',
        'timecalc.applescript',
        'timecalc.idle',
        'timecalc.alerts',
        'timecalc.models',
        'timecalc.reporter',
        'timecalc.html_report',
        'timecalc.live_server',
        'timecalc.categories',
        'timecalc.goals',
        'timecalc.projects',
        'timecalc.pomodoro',
        'timecalc.focus',
        'timecalc.streaks',
        'timecalc.insights',
        'timecalc.export',
        'timecalc.email_report',
        'timecalc.productivity',
        'timecalc.compare',
        'timecalc.calendar_integration',
        'jinja2',
        'click',
        'rich',
        'webview',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'PyQt5', 'PyQt6', 'PySide2', 'PySide6',
        'tkinter', '_tkinter',
        'matplotlib', 'numpy', 'pandas', 'scipy',
        'IPython', 'jupyter', 'notebook', 'nbformat',
        'sphinx', 'docutils', 'babel',
        'PIL', 'black', 'yapf', 'zmq',
        'jedi', 'parso',
    ],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='SoThatsWhereMyTimeWent',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    target_arch=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='SoThatsWhereMyTimeWent',
)

app = BUNDLE(
    coll,
    name='SoThatsWhereMyTimeWent.app',
    bundle_identifier='com.sothatswheremytimewent.app',
    info_plist={
        'CFBundleName': 'SoThatsWhereMyTimeWent',
        'CFBundleDisplayName': 'SoThatsWhereMyTimeWent',
        'CFBundleVersion': '0.1.0',
        'CFBundleShortVersionString': '0.1.0',
        'NSAppleEventsUsageDescription':
            'This app needs AppleScript access to detect the active application and browser tab.',
        'NSAccessibilityUsageDescription':
            'This app monitors which application is in the foreground to track your screen time.',
        'NSHighResolutionCapable': True,
    },
)
