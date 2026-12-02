"""Validate built iOS app and WidgetKit bundle metadata before installation."""
import plistlib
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
    print('iOS bundle metadata and executable checks passed')
