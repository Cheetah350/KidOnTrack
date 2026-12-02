#!/usr/bin/env python3
"""Development-only local translation of static application resources.

No personal information, database, external inference service or runtime model.
Outputs draft resource bundles for independent linguistic review and commit.
"""
import argparse,collections,hashlib,json,os,re,tempfile,unicodedata
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
STATIC=ROOT/'kidontrack/static'
LANGUAGES=json.loads((ROOT/'scripts/european-locales.json').read_text())['names']
BASE={'fr','nl','en','de'}
M2M='facebook/m2m100_418M'
M2M_REV='1fa802356610a66e78d152c9f4a16206f88315e5'
MALTESE='Helsinki-NLP/opus-mt-en-mt'
MALTESE_REV='c0ce1ee'
PUSH={'push_reminder_text':'You have a KidOnTrack reminder.','push_snooze_10':'In 10 min'}
OAUTH={'oauth_connecting':'Connecting…','oauth_failed':'Connection failed. Retry from KidOnTrack.'}
# Placeholders/brands are never sent through the model as editable content.
PROTECTED=re.compile(r'(\{[^{}]+\}|%(?:\d+\$)?[sdif@]|KidOnTrack|OpenHolidays|Google Calendar|Outlook|HTTPS|HTTP|OAuth|ICS|CSV|OCR|PDF|XLSX|DOCX|SQLite|API|Home Assistant|QR|IANA|FWB|FR/NL/EN/DE)')
UNSUITABLE=re.compile(r'brazzers|pornhub|xvideos|inexperienced|fuck|pornograph|გამოგზავნილია:|Հիմնական հոդված՝',re.I)
BAD=re.compile(r'[<>\x00-\x08\x0b\x0c\x0e-\x1f\u202a-\u202e\u2066-\u2069]')

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def dump(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def source():
    ui=read(STATIC/'locales/en.json')
    ui.update(PUSH);ui.update(OAUTH)
    catalog=read(STATIC/'catalog.json')
    models={f'category/{k}':v['labels']['en'] for k,v in catalog['categories'].items()}
    for group in ('tasks','courses'):
        models.update({group+'/'+x['key']:x['labels']['en'] for x in catalog[group]})
    android={n.attrib['name']:n.text or '' for n in ET.parse(ROOT/'mobile/android/app/src/main/res/values/strings.xml').getroot() if n.attrib.get('translatable')!='false'}
    ios={}
    for line in (ROOT/'mobile/ios/Shared/en.lproj/Localizable.strings').read_text(encoding='utf-8').splitlines():
        if line.strip():
            m=re.fullmatch(r'"([^"]+)"\s*=\s*"([^"]*)";',line.strip())
            if not m:raise ValueError('Unsupported iOS resource syntax')
            ios[m[1]]=m[2]
    return {'ui':ui,'catalog':models,'android':android,'ios':ios}

def digest(source):
    return hashlib.sha256(json.dumps(source,ensure_ascii=False,sort_keys=True).encode()).hexdigest()

def validate_value(original,translated):
    return isinstance(translated,str) and bool(translated.strip()) and len(translated)<=max(300,len(original)*5) and not BAD.search(translated) and not UNSUITABLE.search(translated) and not re.search(r'(\b\w+\b)(?:\s+\1){3,}',translated,re.I) and collections.Counter(PROTECTED.findall(original))==collections.Counter(PROTECTED.findall(translated))

def load_engine(maltese=False):
    import ctranslate2
    from transformers import AutoTokenizer
    from huggingface_hub import snapshot_download
    from ctranslate2.converters import TransformersConverter
    model,revision=(MALTESE,MALTESE_REV) if maltese else (M2M,M2M_REV)
    patterns=['config.json','generation_config.json','tokenizer_config.json','special_tokens_map.json','vocab.json','*.spm','sentencepiece.bpe.model','model.safetensors']
    if maltese:patterns.append('pytorch_model.bin') # published Marian model; torch>=2.6 weights-only loader
    snapshot=snapshot_download(model,revision=revision,allow_patterns=patterns)
    target=Path(tempfile.mkdtemp(prefix='kot-mt-'))/'ct2'
    TransformersConverter(snapshot,trust_remote_code=False).convert(str(target),quantization='int8')
    tokenizer=AutoTokenizer.from_pretrained(snapshot,trust_remote_code=False)
    if not maltese:tokenizer.src_lang='en'
    engine=ctranslate2.Translator(str(target),device='cpu',compute_type='int8',intra_threads=min(4,os.cpu_count() or 1))
    return tokenizer,engine,model,Path(snapshot).name

def translate(engine,tokenizer,strings,lang):
    # Split protected tokens before translation, preserve whitespace around them.
    # This avoids changed placeholders, but low-context fragments require review.
    segments={};parts={}
    for s in strings:
        split=PROTECTED.split(s)
        parts[s]=split
        for i,v in enumerate(split):
            if i%2==0 and any(ch.isalpha() for ch in v):segments[v.strip()]=None
    keys=list(segments)
    for i in range(0,len(keys),64):
        batch=keys[i:i+64]
        ids=tokenizer(batch,add_special_tokens=True)['input_ids']
        tokens=[tokenizer.convert_ids_to_tokens(x) for x in ids]
        kwargs={'target_prefix':[[tokenizer.lang_code_to_token[lang]] for _ in batch]} if lang!='mt' else {}
        results=engine.translate_batch(tokens,beam_size=2,max_batch_size=64,max_decoding_length=128,**kwargs)
        for text,result in zip(batch,results):
            hyp=result.hypotheses[0]
            if lang!='mt' and hyp and hyp[0]==tokenizer.lang_code_to_token[lang]:hyp=hyp[1:]
            value=tokenizer.decode(tokenizer.convert_tokens_to_ids(hyp),skip_special_tokens=True).strip()
            segments[text]=value
    output={}
    for s,split in parts.items():
        translated=[]
        for i,v in enumerate(split):
            if i%2==1 or not any(ch.isalpha() for ch in v):
                translated.append(v);continue
            lead=v[:len(v)-len(v.lstrip())];tail=v[len(v.rstrip()):]
            translated.append(lead+segments[v.strip()]+tail)
        value=''.join(translated).strip()
        # Strings are used in legacy static HTML templates; use typographic quotes
        # and strip model-added control/markup characters by rejecting the entry.
        output[s]=unicodedata.normalize('NFC',value.replace('"','”'))
    return output

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--languages',required=True,nargs='+',choices=sorted(set(LANGUAGES)-BASE))
    parser.add_argument('--output',type=Path,default=Path('locale-drafts'))
    parser.add_argument('--log-bundles',action='store_true')
    args=parser.parse_args()
    src=source()
    strings=sorted({v for values in src.values() for v in values.values()})
    engines={}
    for lang in args.languages:
        maltese=lang=='mt'
        if maltese not in engines:engines[maltese]=load_engine(maltese)
        tokenizer,engine,model,revision=engines[maltese]
        translated=translate(engine,tokenizer,strings,lang)
        values={};issues=[]
        for group,entries in src.items():
            values[group]={}
            for k,original in entries.items():
                value=translated.get(original,'')
                if not validate_value(original,value):
                    issues.append({'group':group,'key':k,'reason':'invalid or missing translation'})
                    # Preserve functional placeholders and safe source instead of broken output.
                    value=original
                elif value==original and any(ch.isalpha() for ch in PROTECTED.sub('',original)):
                    issues.append({'group':group,'key':k,'reason':'unchanged source; review'})
                values[group][k]=value
        bundle={'locale':lang,'source_sha256':digest(src),'model':model,'revision':revision,'values':values,'issues':issues,'status':'machine-draft'}
        dump(args.output/(lang+'.json'),bundle)
        print(f'{lang}: {sum(map(len,values.values()))} resources, {len(issues)} flagged for review',flush=True)
        if args.log_bundles:
            # One short, parseable JSON line per bundle part, no secrets or user data.
            for group,data in values.items():
                for offset in range(0,len(data),80):
                    part=dict(list(data.items())[offset:offset+80])
                    print('KOT_LOCALE_PART '+json.dumps({'locale':lang,'group':group,'offset':offset,'values':part},ensure_ascii=False,separators=(',',':')),flush=True)
            print('KOT_LOCALE_META '+json.dumps({k:v for k,v in bundle.items() if k!='values'},ensure_ascii=False,separators=(',',':')),flush=True)

if __name__=='__main__':main()
