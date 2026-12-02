import signal
import threading
import pytest
from windows.lan_discovery import advertisement, announce, main, SERVICE


@pytest.mark.parametrize('origin,bind,port',[
    ('https://192.168.20.2:8443','192.168.20.2',8443),
    ('https://family.home.arpa','192.168.20.2',443),
    ('https://family.local:443','10.0.0.2',443),
])
def test_hint_only(origin,bind,port):
    address,actual,properties=advertisement(origin,bind)
    assert address==bind and actual==port
    assert set(properties)=={b'v',b'origin'}
    assert properties[b'v']==b'1'
    assert b'#' not in properties[b'origin'] and b'?' not in properties[b'origin']


@pytest.mark.parametrize('origin,bind',[
    ('https://localhost','127.0.0.1'),
    ('https://8.8.8.8','8.8.8.8'),
    ('https://example.com','192.168.20.2'),
    ('https://192.168.20.3','192.168.20.2'),
    ('https://192.168.20.2/#pair=synthetic','192.168.20.2'),
    ('https://[fd00::2]','fd00::2'),
])
def test_refuse_non_lan_or_secret(origin,bind):
    with pytest.raises(ValueError):
        advertisement(origin,bind)


def test_lifecycle_and_bound_interface():
    events=[]
    class Fake:
        def register_service(self,info): events.append(('register',info))
        def unregister_service(self,info): events.append(('unregister',info))
        def close(self): events.append(('close',))
    def factory(address):
        events.append(('interface',address))
        return Fake()
    stopped=threading.Event()
    stopped.set()
    announce('https://192.168.20.2:8443','192.168.20.2',stopped,
             factory=factory,info_factory=lambda *a,**kw:(a,kw))
    assert events[0]==('interface','192.168.20.2')
    assert events[1][1][0][0]==SERVICE
    assert events[1][1][1]['properties']=={b'v':b'1',b'origin':b'https://192.168.20.2:8443'}
    assert events[2]==('unregister',events[1][1])
    assert events[3]==('close',)
    with pytest.raises(ValueError):
        announce('https://192.168.20.2','192.168.20.2',duration=121,
                 factory=factory,info_factory=lambda *a,**kw:None)


def test_close_on_registration_error():
    events=[]
    class Fake:
        def register_service(self,info): raise RuntimeError('fixture failure')
        def close(self): events.append('closed')
    with pytest.raises(RuntimeError):
        announce('https://192.168.20.2','192.168.20.2',
                 factory=lambda _:Fake(),info_factory=lambda *a,**kw:None)
    assert events==['closed']


def test_foreground_host_cli_and_signal_cleanup():
    previous = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)}
    calls = []
    def check(address):
        calls.append(('interface', address))
    def publish(origin, address, stopped, *, duration):
        calls.append(('announce', origin, address, duration))
        assert not stopped.is_set()
        signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)
        assert stopped.is_set()
    assert main(['--origin','https://family.home.arpa:8443','--bind','192.168.20.2','--duration','60'],
                publish=publish,check_interface=check)==0
    assert calls==[('interface','192.168.20.2'),('announce','https://family.home.arpa:8443','192.168.20.2',60)]
    assert all(signal.getsignal(sig)==old for sig,old in previous.items())


@pytest.mark.parametrize('origin,bind,duration', [
    ('https://family.home.arpa','192.168.20.2','0'),
    ('https://family.home.arpa','192.168.20.2','121'),
    ('https://family.home.arpa','127.0.0.1','120'),
    ('https://family.home.arpa/#pair=synthetic','192.168.20.2','120'),
])
def test_host_cli_invalid_configuration_never_binds(origin,bind,duration):
    calls=[]
    assert main(['--origin',origin,'--bind',bind,'--duration',duration],
                publish=lambda *a,**kw:calls.append('publish'),
                check_interface=lambda x:calls.append('bind'))==1
    assert calls==[]


def test_host_cli_unassigned_address_stops_before_publish():
    def unavailable(address):
        raise OSError('synthetic unavailable interface')
    def unexpected(*a,**kw):
        pytest.fail('must not advertise unassigned address')
    assert main(['--origin','https://192.168.20.2','--bind','192.168.20.2'],
                publish=unexpected,check_interface=unavailable)==1


def test_host_cli_dependency_failure_restores_signal_handlers():
    previous = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)}
    def unavailable(*a,**kw):
        raise ImportError('synthetic optional package missing')
    assert main(['--origin','https://192.168.20.2','--bind','192.168.20.2'],
                publish=unavailable,check_interface=lambda _:None)==1
    assert all(signal.getsignal(sig)==old for sig,old in previous.items())
