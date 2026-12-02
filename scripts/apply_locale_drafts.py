#!/usr/bin/env python3
"""Validate and install locally generated language bundles, never family data."""
import argparse,json,xml.etree.ElementTree as ET
from pathlib import Path
from generate_locale_drafts import ROOT,STATIC,LANGUAGES,BASE,source,digest,read,dump,validate_value

def android_file(lang,values):
    root=ET.Element('resources')
    for key,text in values.items():
        element=ET.SubElement(root,'string',{'name':key})
        element.text=text.replace('\\','\\\\').replace("'","\\'").replace('"','\\"').replace('\n','\\n')
        if '%' in text:element.set('formatted','false')
    ET.indent(root,space='    ')
    path=ROOT/f'mobile/android/app/src/main/res/values-{lang}/strings.xml'
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(ET.tostring(root,encoding='unicode')+'\n',encoding='utf-8')

def ios_file(lang,values):
    path=ROOT/f'mobile/ios/Shared/{lang}.lproj/Localizable.strings'
    path.parent.mkdir(parents=True,exist_ok=True)
    quote=lambda s:json.dumps(s,ensure_ascii=False)
    path.write_text(''.join(f'{quote(k)} = {quote(v)};\n' for k,v in values.items()),encoding='utf-8')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('directory',type=Path)
    parser.add_argument('--require-all',action='store_true')
    parser.add_argument('--replace-existing-drafts',action='store_true',help='Explicitly replace shipped resources only after separate linguistic review')
    args=parser.parse_args()
    src=source();expected=digest(src)
    bundles={}
    for path in sorted(args.directory.glob('*.json')):
        b=read(path);lang=b['locale']
        if lang not in LANGUAGES or lang in BASE or lang in bundles:raise ValueError(f'Unexpected locale {lang}')
        if b['source_sha256']!=expected:raise ValueError(f'Stale source {lang}')
        if b['values'].keys()!=src.keys():raise ValueError(f'Incorrect resource groups {lang}')
        for group,entries in src.items():
            if b['values'][group].keys()!=entries.keys():raise ValueError(f'Incorrect keys {lang}/{group}')
            for key,original in entries.items():
                if not validate_value(original,b['values'][group][key]):raise ValueError(f'Invalid value {lang}/{group}/{key}')
        bundles[lang]=b
    if args.require_all and set(bundles)!=set(LANGUAGES)-BASE:raise ValueError('Some target locales are missing')
    catalog=read(STATIC/'catalog.json')
    registry=read(STATIC/'locales/manifest.json')
    known={x['code']:x for x in registry['languages']}
    if set(bundles)&set(known) and not args.replace_existing_drafts:
        raise ValueError('Refusing to overwrite installed locale resources without explicit review')
    report=read(ROOT/'docs/LOCALIZATION-REVIEW.json') if (ROOT/'docs/LOCALIZATION-REVIEW.json').exists() else {}
    for lang,b in bundles.items():
        values=b['values']
        dump(STATIC/f'locales/{lang}.json',values['ui'])
        for key,row in catalog['categories'].items():row['labels'][lang]=values['catalog']['category/'+key]
        for group in ('tasks','courses'):
            for row in catalog[group]:row['labels'][lang]=values['catalog'][group+'/'+row['key']]
        android_file(lang,values['android']);ios_file(lang,values['ios'])
        known[lang]={'code':lang,'name':LANGUAGES[lang],'status':'machine-draft'}
        report[lang]={'source_sha256':expected,'model':b['model'],'revision':b['revision'],'issues':b['issues']}
    dump(STATIC/'catalog.json',catalog)
    dump(STATIC/'locales/manifest.json',{'languages':list(known.values())})
    dump(ROOT/'docs/LOCALIZATION-REVIEW.json',report)
    root=ET.Element('locale-config',{'xmlns:android':'http://schemas.android.com/apk/res/android'})
    for lang in known:ET.SubElement(root,'locale',{'android:name':lang})
    ET.indent(root,space='    ')
    (ROOT/'mobile/android/app/src/main/res/xml/locales.xml').write_text(ET.tostring(root,encoding='unicode')+'\n',encoding='utf-8')
    print(f'Applied {len(bundles)} machine-draft locales; total {len(known)}. Human review required.')

if __name__=='__main__':main()
