#!/usr/bin/env python3
"""Exhaustive structural inventory, not semantic or native-speaker certification."""
import argparse
import ast
import hashlib
import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
STATIC=ROOT/'kidontrack/static'
ANDROID=ROOT/'mobile/android/app/src/main/res'
IOS=ROOT/'mobile/ios/Shared'
PLACEHOLDER=re.compile(r'\{[^{}]+\}|%(?:\d+\$)?[sdif@]')
CONTROL=re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\u202a-\u202e\u2066-\u2069]')
KNOWN_BAD=re.compile(r'brazzers|pornhub|xvideos|inexperienced|fuck|pornograph|გამოგზავნილია:|Հիմնական հոդված՝',re.I)
REPEATED=re.compile(r'([^\W\d_]{2,})(?:[\s,.;]+\1){2,}',re.I)
APPLE_ENTRY=re.compile(r'("(?:\\.|[^"\\])*")\s*=\s*("(?:\\.|[^"\\])*");')

def unique_pairs(items):
    result={}
    for key,value in items:
        if key in result:raise ValueError(f'Duplicate key: {key}')
        result[key]=value
    return result

def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'),object_pairs_hook=unique_pairs)

def android(code):
    path=ANDROID/('values' if code=='en' else 'values-'+code)/'strings.xml'
    return unique_pairs((node.attrib['name'],''.join(node.itertext()).replace("\\'","'").replace('\\"','"'))
        for node in ET.parse(path).getroot() if node.tag=='string' and node.attrib.get('translatable')!='false')

def ios(code):
    path=IOS/f'{code}.lproj/Localizable.strings'
    pairs=[]
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip() or line.lstrip().startswith('//'):continue
        match=APPLE_ENTRY.fullmatch(line.strip())
        if not match:raise ValueError(f'Unsupported strings syntax: {code}')
        pairs.append(tuple(json.loads(x) for x in match.groups()))
    return unique_pairs(pairs)

def catalog(code,models):
    return {key:model['labels'][code] for key,model in models.items()}

def scan(reference,actual,code,group):
    errors=[];suspect=[]
    if reference.keys()!=actual.keys():
        errors.append({'kind':'key_mismatch','missing':sorted(reference.keys()-actual.keys()),
                       'extra':sorted(actual.keys()-reference.keys())})
    same=0
    for key,value in actual.items():
        if key not in reference:continue
        if not isinstance(value,str) or not value.strip():
            errors.append({'key':key,'kind':'empty_or_nonstring'});continue
        if value==reference[key]:same+=1
        if CONTROL.search(value) or KNOWN_BAD.search(value):
            errors.append({'key':key,'kind':'known_unsafe_content'})
        if sorted(PLACEHOLDER.findall(value))!=sorted(PLACEHOLDER.findall(reference[key])):
            errors.append({'key':key,'kind':'placeholder_mismatch'})
        if REPEATED.search(value):suspect.append({'key':key,'kind':'repetition'})
    return {'entries':len(actual),'equal_to_english':same,'different_from_english':len(actual)-same,
            'errors':errors,'review_flags':suspect,'group':group,'locale':code}

def weather_locales():
    # Parse only data literals, never execute JavaScript.
    text=(STATIC/'weather.js').read_text(encoding='utf-8')
    match=re.search(r'const WEATHER_TEXT=\{(.*?)\};',text,re.S)
    keys_match=re.search(r'const WT_KEYS=(\[.*?\]);',text,re.S)
    if not match or not keys_match:raise ValueError('Missing weather locale definitions')
    keys=ast.literal_eval(keys_match.group(1))
    unique_pairs((k,True) for k in keys)
    rows=unique_pairs((code,ast.literal_eval(values)) for code,values in
        re.findall(r'^([a-z]{2}):(\[.*\]),?$',match.group(1),re.M))
    for code,values in rows.items():
        if len(values)!=len(keys):raise ValueError(f'Weather key count: {code}')
    return {code:dict(zip(keys,values)) for code,values in rows.items()}

PRIMARY={'en','fr','nl','de'}
INLINE_TABLES={
    'routine':('app.js','ROUTINE_LABELS'),
    'locale_recovery':('app.js','LOCALE_RECOVERY_NOTICE'),
    'offline_child':('offline-window.js','OFFLINE_WINDOW_NOTICE'),
    'offline_parent':('offline-parent.js','LABELS'),
    'admin_connection':('admin-connection.js','NOTICE'),
}


def literal_string_map(node):
    """Parse only object literals with string leaves; reject duplicates/code."""
    if not isinstance(node,ast.Dict):
        raise ValueError('Expected literal object')
    pairs=[]
    for key,value in zip(node.keys,node.values):
        if isinstance(key,ast.Name):
            name=key.id
        elif isinstance(key,ast.Constant) and isinstance(key.value,str):
            name=key.value
        else:
            raise ValueError('Expected literal key')
        if isinstance(value,ast.Dict):
            item=literal_string_map(value)
        elif isinstance(value,ast.Constant) and isinstance(value.value,str):
            item=value.value
        else:
            raise ValueError('Expected literal string or object')
        pairs.append((name,item))
    return unique_pairs(pairs)


def inline_locales():
    result={}
    for group,(file,symbol) in INLINE_TABLES.items():
        source=(STATIC/file).read_text(encoding='utf-8')
        match=re.search(r'\bconst\s+'+re.escape(symbol)+r'\s*=\s*(\{.*?\n[ \t]*\});',source,re.S)
        if not match:
            raise ValueError('Missing inline locale table: '+group)
        rows=literal_string_map(ast.parse(match.group(1),mode='eval').body)
        if rows.keys()!=PRIMARY:
            raise ValueError('Unexpected primary language coverage: '+group)
        rows={code:({'notice':value} if isinstance(value,str) else value) for code,value in rows.items()}
        if any(not isinstance(value,str) for row in rows.values() for value in row.values()):
            raise ValueError('Nested inline locale value: '+group)
        result[group]=rows
    return result


def report():
    registry=read_json(STATIC/'locales/manifest.json')['languages']
    data=read_json(STATIC/'catalog.json')
    models={f'category/{k}':v for k,v in data['categories'].items()}
    for group in ('tasks','courses'):
        models.update({group+'/'+x['key']:x for x in data[group]})
    inline=inline_locales()
    inline['weather']=weather_locales()
    native=read_json(ROOT/'windows/Shared/native-text.json')
    if any(row.keys()!=PRIMARY for row in native.values()):raise ValueError('Windows native primary locales')
    inline['windows_native']={code:{key:row[code] for key,row in native.items()} for code in PRIMARY}
    en={'web':read_json(STATIC/'locales/en.json'),'catalog':catalog('en',models),'android':android('en'),'ios':ios('en'),
        **{group:rows['en'] for group,rows in inline.items()}}
    results=[]
    for row in registry:
        code=row['code']
        actual={'web':read_json(STATIC/f'locales/{code}.json'),'catalog':catalog(code,models),
                'android':android(code),'ios':ios(code),
                **{group:rows.get(code,rows['en']) for group,rows in inline.items()}}
        groups={key:scan(en[key],value,code,key) for key,value in actual.items()}
        for group,rows in inline.items():
            groups[group]['explicit_english_fallback']=code not in rows
        results.append({'code':code,'status':row['status'],'groups':groups})
    return {'method':'All shipped keys, duplicate keys, nonempty values, placeholders, controls and known contamination; not semantic certification.',
            'source_sha256':hashlib.sha256(json.dumps(en,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
            'locales':results,'totals':{'languages':len(results),'entries':sum(g['entries'] for row in results for g in row['groups'].values()),
              'errors':sum(len(g['errors']) for row in results for g in row['groups'].values()),
              'review_flags':sum(len(g['review_flags']) for row in results for g in row['groups'].values())}}

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    result=report()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Localization audit:',result['totals'])
    raise SystemExit(1 if result['totals']['errors'] else 0)
