from types import SimpleNamespace
import pytest
from windows.discovery_client import hint, browse, SERVICE


@pytest.mark.parametrize('origin,address,port,expected',[
    ('https://192.168.20.2:8443','192.168.20.2',8443,'https://192.168.20.2:8443'),
    ('https://family.home.arpa','10.0.0.2',443,'https://family.home.arpa'),
    ('https://192.168.20.3','192.168.20.2',443,None),
    ('https://family.local','10.0.0.2',8443,None),
    ('https://family.local','8.8.8.8',443,None),
    ('https://example.com','10.0.0.2',443,None),
    ('https://family.local/#pair=synthetic','10.0.0.2',443,None),
    ('https://family.local:0','10.0.0.2',443,None),
    ('https://name@family.local','10.0.0.2',443,None),
])
def test_hint(origin,address,port,expected):
    assert hint({b'v':b'1',b'origin':origin.encode()},[address],port)==expected


def test_bounded_browse_and_cleanup():
    events=[]
    class Fake:
        def get_service_info(self,kind,name,timeout):
            events.append(('resolve',name,timeout))
            return SimpleNamespace(properties={b'v':b'1',b'origin':b'https://family.local'},
                                   parsed_addresses=lambda:['10.0.0.2'],port=443)
        def close(self): events.append('close')
    class Browser:
        def cancel(self): events.append('cancel')
    def factory(interfaces):
        events.append(interfaces)
        return Fake()
    def browser(zc,listener):
        for i in range(30):
            listener.add_service(zc,SERVICE,str(i))
        return Browser()
    ticks=iter([0,5,9])
    assert browse(['10.0.0.3','10.0.0.3'],factory=factory,browser_factory=browser,
                  clock=lambda:next(ticks),sleep=lambda _:None)==['https://family.local']
    assert events==[['10.0.0.3'],('resolve','0',500),'cancel','close']
    with pytest.raises(ValueError):
        browse(['8.8.8.8'],factory=factory,browser_factory=browser)


def test_close_on_browser_failure():
    events=[]
    class Fake:
        def close(self): events.append('close')
    def fail(*args): raise RuntimeError('fixture failure')
    with pytest.raises(RuntimeError):
        browse(['10.0.0.2'],factory=lambda _:Fake(),browser_factory=fail)
    assert events==['close']
