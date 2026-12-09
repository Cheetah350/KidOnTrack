"""Static locale registry. Never invoke a translation model at runtime."""
import json,re
from pathlib import Path
from functools import lru_cache
from typing import Annotated
from pydantic import AfterValidator

ROOT=Path(__file__).parent/'static'/'locales'
MANIFEST=json.loads((ROOT/'manifest.json').read_text(encoding='utf-8'))
LANGUAGES=frozenset(item['code'] for item in MANIFEST['languages'])
RETIRED_LANGUAGES=frozenset(('ga','is','hy','ka','cy','gd','az','be'))
if LANGUAGES & RETIRED_LANGUAGES:
    raise RuntimeError('Retired locale in active registry')
if not {'fr','nl','en','de'}<=LANGUAGES or not all(re.fullmatch('[a-z]{2}',code) and (ROOT/(code+'.json')).is_file() for code in LANGUAGES):
    raise RuntimeError('Invalid locale registry')
def validate_language(value):
    if value not in LANGUAGES:raise ValueError('Unsupported language')
    return value
Language=Annotated[str,AfterValidator(validate_language)]

@lru_cache(maxsize=6)
def strings(language):
    if language not in LANGUAGES:language='en'
    return json.loads((ROOT/(language+'.json')).read_text(encoding='utf-8'))

def message(language,key):
    return strings(language).get(key) or strings('en').get(key) or key


def number_message(language,key,count):
    """Format one whole, reviewed numeric template; never interpolate family data."""
    if type(count) is not int or not 0<=count<=10080:raise ValueError('Invalid count')
    template=message(language,key)
    if template.count('{count}')!=1:template=message('en',key)
    if template.count('{count}')!=1:raise ValueError('Missing numeric template')
    return template.replace('{count}',str(count))
