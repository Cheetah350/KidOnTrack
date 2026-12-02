import ipaddress
import os
import ssl
from datetime import datetime, timezone
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from windows.local_tls import endpoint, generate
from windows.server_backend import validate_config


@pytest.mark.parametrize('origin,bind',[
    ('https://127.0.0.1:8443','127.0.0.1'),
    ('https://localhost:8443','127.0.0.1'),
    ('https://192.168.20.2:8443','192.168.20.2'),
    ('https://family.home.arpa:8443','192.168.20.2'),
    ('https://[fd00::2]:8443','fd00::2'),
])
def test_generated_identity(tmp_path,origin,bind):
    result=generate(tmp_path,origin,bind)
    cert=x509.load_pem_x509_certificate(Path(result['certificate']).read_bytes())
    root=x509.load_der_x509_certificate(Path(result['trust']).read_bytes())
    key=serialization.load_pem_private_key(Path(result['key']).read_bytes(),password=None)
    assert root.fingerprint(hashes.SHA256()).hex()==result['sha256']
    assert cert.public_key().public_numbers()==key.public_key().public_numbers()
    root.public_key().verify(cert.signature,cert.tbs_certificate_bytes,padding.PKCS1v15(),hashes.SHA256())
    assert root.extensions.get_extension_for_class(x509.BasicConstraints).value.path_length==0
    assert not cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
    assert root.extensions.get_extension_for_class(x509.NameConstraints).critical
    assert (cert.not_valid_after_utc-datetime.now(timezone.utc)).days<=365
    assert validate_config(result)['origin']==origin
    paths=list(Path(result['key']).parent.iterdir())
    assert sorted(x.name for x in paths)==['server-key.pem','server.pem','trust.cer']
    if os.name!='nt':
        assert Path(result['key']).stat().st_mode & 0o077==0
        assert Path(result['key']).parent.stat().st_mode & 0o077==0
    # In-memory handshake with standard trust and hostname verification.
    # No listening sockets, LAN discovery or operating-system trust changes.
    server=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(result['certificate'],result['key'])
    client=ssl.create_default_context(cadata=ssl.DER_cert_to_PEM_cert(Path(result['trust']).read_bytes()))
    def handshake(host):
        ci,co,si,so=(ssl.MemoryBIO() for _ in range(4))
        c=client.wrap_bio(ci,co,server_hostname=host)
        s=server.wrap_bio(si,so,server_side=True)
        completed=set()
        for _ in range(30):
            for who,conn,src,dst in [('c',c,co,si),('s',s,so,ci)]:
                if who not in completed:
                    try:
                        conn.do_handshake()
                        completed.add(who)
                    except ssl.SSLWantReadError:
                        pass
                data=src.read()
                if data:
                    dst.write(data)
            if completed=={'c','s'}:
                return
        raise AssertionError('TLS handshake incomplete')
    handshake(endpoint(origin,bind)[0].hostname)
    with pytest.raises(ssl.SSLCertVerificationError):
        handshake('wrong.example')


@pytest.mark.parametrize('origin,bind',[
    ('http://localhost','127.0.0.1'),
    ('https://8.8.8.8','8.8.8.8'),
    ('https://localhost','192.168.20.2'),
    ('https://192.168.20.3','192.168.20.2'),
    ('https://example.com','192.168.20.2'),
    ('https://localhost:0','127.0.0.1'),
    ('https://localhost:','127.0.0.1'),
    ('https://localhost/path','127.0.0.1'),
])
def test_refuse_invalid_generation(tmp_path,origin,bind):
    with pytest.raises(ValueError):
        generate(tmp_path,origin,bind)
    assert not list(tmp_path.iterdir())


def test_no_overwrite_and_failed_acl(tmp_path,monkeypatch):
    from windows import local_tls
    config=tmp_path/'config.json'
    config.write_text('existing')
    with pytest.raises(ValueError):
        generate(tmp_path,'https://localhost','127.0.0.1')
    assert config.read_text()=='existing'
    config.unlink()
    def fail(_):
        raise RuntimeError('ACL refused')
    monkeypatch.setattr(local_tls,'_private_directory',fail)
    with pytest.raises(RuntimeError):
        generate(tmp_path,'https://localhost','127.0.0.1')
    assert not list(tmp_path.iterdir())


def test_public_identity_info(tmp_path):
    import json
    from windows.server_backend import identity_info
    result=generate(tmp_path,'https://localhost','127.0.0.1')
    (tmp_path/'config.json').write_text(json.dumps(result))
    info=identity_info(tmp_path)
    assert info=={k:result[k] for k in ('origin','trust','sha256','expires')}
    assert 'key' not in info and 'certificate' not in info
    other=generate(tmp_path/'other','https://localhost','127.0.0.1')
    Path(result['trust']).write_bytes(Path(other['trust']).read_bytes())
    with pytest.raises(ValueError):
        identity_info(tmp_path)


def test_replacement_preserves_origin_database_and_old_certificate(tmp_path):
    import json
    from windows.server_backend import replace_certificate, identity_info
    old=generate(tmp_path,'https://localhost:8443','127.0.0.1')
    config=tmp_path/'config.json'
    config.write_text(json.dumps({k:old[k] for k in ('origin','bind','certificate','key')}))
    data=tmp_path/'data'
    data.mkdir()
    db=data/'myroutine.sqlite3'
    db.write_bytes(b'synthetic database fixture')
    before=config.read_bytes()
    with pytest.raises(ValueError):
        generate(tmp_path,'https://localhost:8444','127.0.0.1',replacement=True)
    new=generate(tmp_path,old['origin'],old['bind'],replacement=True)
    with pytest.raises(ssl.SSLError):
        replace_certificate(tmp_path,{'certificate':new['certificate'],'key':old['key']})
    assert config.read_bytes()==before
    with pytest.raises(ValueError):
        replace_certificate(tmp_path,{'certificate':new['certificate'],'key':new['key'],'origin':'https://localhost:9999'})
    assert config.read_bytes()==before
    result=replace_certificate(tmp_path,{k:new[k] for k in ('certificate','key')})
    assert result['changed']=='yes'
    assert Path(result['previous_config']).read_bytes()==before
    assert json.loads(config.read_text())['origin']==old['origin']
    assert identity_info(tmp_path)['sha256']==new['sha256']
    assert db.read_bytes()==b'synthetic database fixture'
    assert Path(old['key']).is_file()
    assert replace_certificate(tmp_path,{k:new[k] for k in ('certificate','key')})['changed']=='no'
    replace_certificate(tmp_path,{k:old[k] for k in ('certificate','key')})
    assert identity_info(tmp_path)['sha256']==old['sha256']
    assert not list(tmp_path.glob('config-next-*.tmp'))


def test_replacement_refuses_corrupt_or_missing_config(tmp_path):
    from windows.server_backend import replace_certificate
    with pytest.raises(FileNotFoundError):
        replace_certificate(tmp_path,{'certificate':'unused','key':'unused'})
    config=tmp_path/'config.json'
    config.write_text('broken')
    with pytest.raises(ValueError):
        replace_certificate(tmp_path,{'certificate':'unused','key':'unused'})
    assert config.read_text()=='broken'
