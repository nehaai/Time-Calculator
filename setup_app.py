"""py2app build script for SoThatsWhereMyTimeWent."""

from setuptools import setup

APP = ["timecalc/app.py"]

OPTIONS = {
    "argv_emulation": False,
    "packages": ["timecalc", "jinja2", "click", "rich", "webview"],
    "resources": ["timecalc/templates"],
    "plist": {
        "CFBundleName": "SoThatsWhereMyTimeWent",
        "CFBundleDisplayName": "SoThatsWhereMyTimeWent",
        "CFBundleIdentifier": "com.sothatswheremytimewent.app",
        "CFBundleVersion": "0.1.0",
        "CFBundleShortVersionString": "0.1.0",
        "NSAppleEventsUsageDescription":
            "This app needs AppleScript access to detect the active application and browser tab.",
        "NSAccessibilityUsageDescription":
            "This app monitors which application is in the foreground to track your screen time.",
    },
}

setup(
    name="SoThatsWhereMyTimeWent",
    app=APP,
    data_files=[],
    options={"py2app": OPTIONS},
    setup_requires=["py2app"],
    install_requires=[],
)
