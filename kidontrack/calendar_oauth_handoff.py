"""Bounded in-memory handoff; only the initiating authenticated session may consume it.

The external browser may supply the authorization code, never complete a connection.
Callers hold the calendar pending-store lock for each operation.
"""
import hmac
import re


def native_state(value):
    return isinstance(value, str) and re.fullmatch(r'n_[A-Za-z0-9_-]{43}', value) is not None


def stage(store, state, code, now):
    if not native_state(state) or not isinstance(code, str) or not 1 <= len(code) <= 4096:
        return False
    if any(not 33 <= ord(ch) <= 126 for ch in code):
        return False
    item = store.get(state)
    if not item or item[0] <= now or item[1].get('native') is not True:
        return False
    prior = item[1].get('code')
    if prior is not None:
        return hmac.compare_digest(prior, code)
    item[1]['code'] = code
    return True


def take(store, state, owner, session, now):
    if not native_state(state):
        return None
    item = store.get(state)
    if not item or item[0] <= now:
        return None
    value = item[1]
    if (value.get('native') is not True or value['owner'] != owner
            or not hmac.compare_digest(value['session'], session) or not value.get('code')):
        return None
    del store[state]
    return value
