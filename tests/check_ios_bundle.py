"""Validate built iOS app and WidgetKit bundle metadata before installation."""
import plistlib
import subprocess
import sys
from pathlib import Path


def validate(path, identifier, kind):
    with (path / 'Info.plist').open('rb') as f:
        info = plistlib.load(f)
    for key in ('CFBundleName', 'CFBundleIdentifier', 'CFBundleExecutable',
                'CFBundlePackageType', 'CFBundleVersion', 'CFBundleShortVersionString'):
        value = info.get(key)
        assert isinstance(value, str) and value.strip() and '$(' not in value, (path, key, value)
    assert info['CFBundleIdentifier'] == identifier
    assert info['CFBundlePackageType'] == kind
    assert (path / info['CFBundleExecutable']).is_file()
    return info


def check_linkage(path, executable):
    """CI uses the classic executable layout, not the SwiftUI preview stub."""
    binary = path / executable
    linked = subprocess.run(['otool', '-L', str(binary)], check=True,
                            capture_output=True, text=True, timeout=30).stdout
    commands = subprocess.run(['otool', '-l', str(binary)], check=True,
                              capture_output=True, text=True, timeout=30).stdout
    print(linked, flush=True)
    lines = commands.splitlines()
    for i, line in enumerate(lines):
        if line.strip() == 'cmd LC_LOAD_DYLIB':
            assert '/usr/lib/swift/libswiftWebKit.dylib ' not in lines[i+2], 'Required WebKit overlay unavailable on iOS 18.5'
        if line.strip() == 'cmd LC_RPATH':
            print('\n'.join(lines[i:i+4]), flush=True)
    assert not list(path.glob('*.debug.dylib')), 'Unexpected debug library in CI bundle'
    assert not (path / '__preview.dylib').exists(), 'Unexpected preview library in CI bundle'
    assert '.debug.dylib' not in linked, 'Executable depends on a debug library'
    assert '__preview.dylib' not in linked, 'Executable depends on a preview library'


if __name__ == '__main__':
    app = Path(sys.argv[1])
    main = validate(app, 'org.kidontrack.app', 'APPL')
    assert isinstance(main.get('UILaunchScreen'), dict) or main.get('UILaunchStoryboardName'), 'Missing launch screen metadata'
    assert main.get('NSBonjourServices')==['_kidontrack._tcp']
    assert main.get('NSLocalNetworkUsageDescription')
    widget = validate(app / 'PlugIns' / 'KidOnTrackWidget.appex', 'org.kidontrack.app.widget', 'XPC!')
    assert widget['NSExtension']['NSExtensionPointIdentifier'] == 'com.apple.widgetkit-extension'
    for key in ('CFBundleVersion', 'CFBundleShortVersionString'):
        assert main[key] == widget[key], key
    check_linkage(app, main['CFBundleExecutable'])
    check_linkage(app / 'PlugIns' / 'KidOnTrackWidget.appex', widget['CFBundleExecutable'])
    print('iOS bundle metadata, executable and linkage checks passed')
