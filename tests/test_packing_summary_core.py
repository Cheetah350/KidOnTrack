"""Stable-ID material summary: quantities are requirements, not unique objects."""
from kidontrack.packing_summary import group_requirements


def test_group_by_id_preserves_distinct_requirements_and_snapshot_labels():
    rows=[
        ('event',{'id':1,'at':'2026-12-04T08:00:00+00:00','title':'School','lines':[
            {'material_id':1,'name':'Bottle','category':'School','quantity':2,'checked':True},
            {'material_id':2,'name':'Bottle','category':'Sport','quantity':1,'checked':False}]}),
        ('transfer',{'id':1,'at':'2026-12-04T17:00:00+00:00','from_name':'A','to_name':'B','lines':[
            {'material_id':1,'name':'Water bottle','category':'Travel','quantity':3,'checked':False}]})
    ]
    first,second=group_requirements(rows)
    assert first['material_id']==1 and first['required']==5 and first['checked']==2
    assert [line['name'] for line in first['needs']]==['Bottle','Water bottle']
    assert [line['kind'] for line in first['needs']]==['event','transfer']
    assert second['material_id']==2 and second['required']==1 and second['checked']==0
    assert group_requirements([])==[]

def test_mixed_classifications_and_lower_bound():
    base={'material_id':1,'name':'Bottle','category':'Sport','checked':False}
    rows=[('event',{'id':i,'at':f'2026-12-04T0{i}:00:00+00:00','title':'Activity','lines':[{**base,'quantity':q,'usage':u}]})
          for i,q,u in [(1,2,'reusable'),(2,5,'shareable')]]
    group=group_requirements(rows)[0]
    assert group['usage']=='mixed' and group['required']==7 and group['minimum_quantity']==5
    assert [line['usage'] for line in group['needs']]==['reusable','shareable']
