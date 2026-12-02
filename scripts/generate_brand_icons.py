"""Generate launcher assets from the owner-approved square artwork (build-time only)."""
import argparse
import hashlib
import io
import json
from pathlib import Path
from PIL import Image, ImageOps

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'docs/branding/kidontrack-app-icon.jpg'
def outputs():
    with Image.open(SOURCE) as src:
        src=src.convert('RGB')
        assert src.width==src.height and src.width>=512
        files={}
        def put(path,size,maskable=False):
            if maskable:
                # The full artwork stays in the central safe region, with a matching
                # solid background; normal icons retain the selected square design.
                im=Image.new('RGB',(size,size),'#b6eafb')
                edge=round(size*.70)
                im.paste(src.resize((edge,edge),Image.Resampling.LANCZOS),((size-edge)//2,)*2)
            else: im=src.resize((size,size),Image.Resampling.LANCZOS)
            buf=io.BytesIO();im.save(buf,format='PNG',optimize=True)
            files[path]=buf.getvalue()
        put('kidontrack/static/icon-192.png',192)
        put('kidontrack/static/icon-512.png',512)
        put('kidontrack/static/icon-maskable-512.png',512,True)
        put('kidontrack/static/apple-touch-icon.png',180)
        put('mobile/android/app/src/main/res/drawable-nodpi/kot_launcher.png',512)
        put('mobile/ios/App/Assets.xcassets/AppIcon.appiconset/AppIcon.png',1024)
        return files

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--check',action='store_true');args=p.parse_args()
    for path,data in outputs().items():
        target=ROOT/path
        if args.check:
            with Image.open(target) as actual,Image.open(io.BytesIO(data)) as expected:
                assert actual.size==expected.size and actual.mode=='RGB'
                assert actual.tobytes()==expected.tobytes(),path
        else:
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(data)
        print(path,hashlib.sha256(target.read_bytes()).hexdigest())
