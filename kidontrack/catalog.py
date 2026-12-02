"""Stable task model identifiers for built-in overrides and custom tasks."""
import json,re
from pathlib import Path
BUILTIN={t['key']:t for t in json.loads((Path(__file__).parent/'static/catalog.json').read_text(encoding='utf-8'))['tasks']}

def task_model(c,key):
    if key in BUILTIN:
        model=BUILTIN[key]
        row=c.execute('SELECT data,archived FROM catalog_overrides WHERE key=?',(key,)).fetchone()
        if not row:return model,False
        override=json.loads(row['data'])
        return {**model,**override,'labels':{**model['labels'],**override['labels']}},bool(row['archived'])
    if key and re.fullmatch(r'custom:[1-9][0-9]{0,15}',key):
        row=c.execute("SELECT data,archived FROM custom_catalog WHERE id=? AND kind='task'",(int(key.split(':')[1]),)).fetchone()
        if row:
            data=json.loads(row['data'])
            return {**data,'key':key,'svg':data['icon'],'icon':''},bool(row['archived'])
    return None,False
