"""Manually authored task variants. No external translation, no new identities."""
import json
from pydantic import BaseModel, ConfigDict, Field, model_validator
from . import db

KEY = 'manual_text_variants'
REVISION_KEY = 'manual_text_revision'
MAX_VARIANT_BYTES = 4096


def bump(options):
    return {**options, REVISION_KEY: options.get(REVISION_KEY, 0) + 1}


def preserve(previous, current):
    return {**current, **{k: previous[k] for k in (KEY, REVISION_KEY) if k in previous}}


def operational_options(raw):
    """Exclude presentation-only metadata without rewriting old operational bytes."""
    options = json.loads(raw)
    if not any(k in options for k in (KEY, REVISION_KEY)):
        return raw
    operational = {k:v for k,v in options.items() if k not in (KEY, REVISION_KEY)}
    return json.dumps(operational, ensure_ascii=False) if operational else None


def operational_snapshot(raw):
    if not raw:
        return raw
    model = json.loads(raw)
    if 'manual_text' not in model:
        return raw
    model.pop('manual_text')
    return json.dumps(model, ensure_ascii=False) if model else None


class Edit(BaseModel):
    model_config = ConfigDict(extra='forbid')
    revision: str = Field(pattern=r'^[a-f0-9]{64}$')
    title: str = Field('', max_length=120)
    description: str = Field('', max_length=1000)
    steps: dict[str, str] = Field(default_factory=dict, max_length=30)

    @model_validator(mode='after')
    def valid(self):
        if any(not k.strip() or len(k)>100 or not v.strip() or len(v)>100 for k,v in self.steps.items()):
            raise ValueError('Invalid step variant')
        if self.title and not self.title.strip() or self.description and not self.description.strip():
            raise ValueError('Invalid variant')
        return self


def source(task, options):
    return {'title':task['title'],'description':task['description'],'steps':options.get('steps',[])}


def digest(value):
    return db.digest(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')))


def state(task, options):
    original=source(task,options)
    variants=options.get(KEY,{})
    return {'original':original,'variants':variants,'source':digest(original),
            'revision':digest([original,variants,options.get(REVISION_KEY,0)])}


def change(task, options, language, edit):
    from fastapi import HTTPException
    current=state(task,options)
    if edit.revision!=current['revision']:
        raise HTTPException(409,'calendar_conflict')
    if not set(edit.steps)<=set(current['original']['steps']):
        raise HTTPException(422,'Vérifie les champs du formulaire.')
    variants=dict(current['variants'])
    if edit.title or edit.description or edit.steps:
        variants[language]={**edit.model_dump(exclude={'revision'}),'source':current['source']}
    else:
        variants.pop(language,None)
    if len(json.dumps(variants,ensure_ascii=False,separators=(',',':')).encode())>MAX_VARIANT_BYTES:
        raise HTTPException(413,'task_text_limit')
    return bump({**options,KEY:variants}) if variants != current['variants'] else options


def snapshot(task, options, model):
    variants=options.get(KEY)
    if not variants:return model
    identity=digest(source(task,options))
    current={lang:{k:v for k,v in item.items() if k!='source'} for lang,item in variants.items()
             if item.get('source')==identity}
    return {**(model or {}),'manual_text':current} if current else model


def has_variants(raw):
    return bool(raw and json.loads(raw).get('manual_text'))


def trim_window(result):
    """Drop only optional variants if the original task/agenda budget is exceeded."""
    removed=False
    for item in result['tasks']:
        raw=item.get('catalog_snapshot')
        if not has_variants(raw):continue
        model=json.loads(raw);model.pop('manual_text')
        item['catalog_snapshot']=json.dumps(model,ensure_ascii=False) if model else None
        removed=True
    for event in result.get('events',[]):
        if event.pop('text_variants',None):removed=True
    if removed:result['manual_text_limited']=True
