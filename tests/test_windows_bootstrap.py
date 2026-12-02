import pytest
from windows.server_backend import validate_config

@pytest.mark.parametrize('address', ['0.0.0.0', '8.8.8.8', '::', '2001:4860:4860::8888'])
def test_windows_refuses_public_and_wildcard_bind(address):
    with pytest.raises(ValueError, match='private'):
        validate_config(dict(origin='https://localhost:8443', bind=address, certificate='unused', key='unused'))

@pytest.mark.parametrize('origin', ['http://localhost:8080', 'https://user:pass@localhost', 'https://localhost/a', 'https://localhost?x=y'])
def test_windows_refuses_insecure_or_noncanonical_origin(origin):
    with pytest.raises(ValueError, match='canonical HTTPS'):
        validate_config(dict(origin=origin, bind='127.0.0.1', certificate='unused', key='unused'))
