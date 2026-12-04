import pytest
from kidontrack.device_sync import child_change, administrative_change

@pytest.mark.parametrize('method,path',[
    ('PUT','/api/occurrences/1'),('POST','/api/personal'),('PUT','/api/planner/packing/2'),
    ('PUT','/api/family/steps/3'),('PUT','/api/reminders/ready/4'),
    ('PUT','/api/family/event-checklists/5/check'),('PUT','/api/family/transfer-checklists/6/check'),
    ('POST','/api/rewards/7/request'),('PUT','/api/family/options'),('PUT','/api/preferences'),
])
def test_child_writes(method,path):
    assert child_change(method,path)
    assert not child_change(method,path,read_only=True)
    assert not child_change('GET',path)

@pytest.mark.parametrize('method,path',[
    ('POST','/api/offline/v1/window'),('POST','/api/offline/v1/replay-safe-v1'),
    ('POST','/api/offline/v1/ack'),('POST','/api/login'),('POST','/api/logout'),
    ('PUT','/api/users/1'),('POST','/api/family/event-checklists/1/cancel'),
    ('POST','/api/family/transfer-checklists/review'),('PUT','/api/occurrences/1/extra'),
    ('PUT','/api/occurrences/0'),('PUT','/api/occurrences/1x'),
])
def test_other_routes(method,path):
    assert not child_change(method,path)

@pytest.mark.parametrize('method,path,expected',[
    ('POST','/api/calendar/connections/example/apply',True),
    ('POST','/api/calendar/connections/example/preview',False),
    ('GET','/api/calendar/connections/example/apply',False),
    ('POST','/api/calendar/oauth/start',False),
    ('POST','/api/calendar/connections/example/apply/extra',False),
])
def test_calendar(method,path,expected):
    assert administrative_change(method,path) is expected
    assert not administrative_change(method,path,read_only=True)
