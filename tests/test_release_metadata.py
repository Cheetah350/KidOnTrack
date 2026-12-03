from pathlib import Path
from kidontrack import __version__

ROOT=Path(__file__).resolve().parents[1]

def test_rc1_release_metadata():
    assert __version__=='0.9.0-rc1'
    assert 'image: kidontrack:0.9.0-rc1' in (ROOT/'docker-compose.yml').read_text()
    assert 'versionCode 901; versionName \'0.9.0-rc1\'' in (ROOT/'mobile/android/app/build.gradle').read_text()
    assert "CURRENT_PROJECT_VERSION: '901'" in (ROOT/'mobile/ios/project.yml').read_text()
    assert "MARKETING_VERSION: '0.9.0'" in (ROOT/'mobile/ios/project.yml').read_text()
    index=(ROOT/'kidontrack/static/index.html').read_text()
    worker=(ROOT/'kidontrack/static/sw.js').read_text()
    assert 'v0.9RC1' in index
    # Cache generation is now content-addressed, not the human release label.
    assert "const CACHE='kidontrack-shell-'+BUNDLE_ID;" in worker
    from kidontrack.web_bundle import bundle
    manifest, served_worker = bundle()
    assert len(manifest['bundle_id']) == 64
    assert served_worker == 'const BUNDLE_ID="'+manifest['bundle_id']+'";\n'+worker
    assert '090dev' not in index and '090dev' not in worker
    assert 'v0.9RC1' in (ROOT/'kidontrack/static/app.js').read_text()
