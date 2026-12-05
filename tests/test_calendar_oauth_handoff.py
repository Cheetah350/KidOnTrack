from kidontrack.calendar_oauth_handoff import native_state, stage, take

STATE = 'n_' + 'a' * 43
WEB = 'b' * 43


def fixture():
    return {STATE: (100, {'owner': 1, 'session': 'session-a', 'native': True}),
            WEB: (100, {'owner': 1, 'session': 'session-a'})}


def test_stage_then_same_session_consumes_once():
    pending = fixture()
    assert take(pending, STATE, 1, 'session-a', 10) is None
    assert stage(pending, STATE, 'code-a', 10)
    assert stage(pending, STATE, 'code-a', 11)
    assert not stage(pending, STATE, 'code-b', 11)
    assert take(pending, STATE, 2, 'session-a', 11) is None
    assert take(pending, STATE, 1, 'session-b', 11) is None
    assert take(pending, STATE, 1, 'session-a', 12)['code'] == 'code-a'
    assert take(pending, STATE, 1, 'session-a', 13) is None
    assert not stage(pending, STATE, 'code-a', 13)


def test_expiration_and_web_flow_isolation():
    pending = fixture()
    assert not stage(pending, WEB, 'code-a', 10)
    assert take(pending, WEB, 1, 'session-a', 10) is None
    assert not stage(pending, STATE, 'code-a', 100)
    assert stage(pending, STATE, 'code-a', 99)
    assert take(pending, STATE, 1, 'session-a', 100) is None
    assert WEB in pending


def test_malformed_callback_does_not_mutate_store():
    pending = fixture()
    for key in [None, '', 'n_' + 'a' * 42, STATE + '/', 'n_' + 'z' * 43]:
        assert not stage(pending, key, 'code-a', 10)
    for code in [None, '', 'a' * 4097, 'a b', 'a\r\n', 'é']:
        assert not stage(pending, STATE, code, 10)
    assert 'code' not in pending[STATE][1]
    assert native_state(STATE) and not native_state(WEB)
