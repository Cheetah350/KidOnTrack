"""Revision-bound custody review; preview changes are always rolled back."""
from datetime import date, timedelta
import hashlib
import json

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .custody_revision import snapshot


class CopyTarget(BaseModel):
    model_config = ConfigDict(extra='forbid')
    child_id: int = Field(gt=0)
    home_id: int = Field(gt=0)
    start: date


class CopyBatch(BaseModel):
    model_config = ConfigDict(extra='forbid')
    revision: str = Field(pattern=r'^[a-f0-9]{64}$')
    targets: list[CopyTarget] = Field(min_length=1, max_length=20)
    confirm: bool = False
    review: str | None = Field(None, pattern=r'^[a-f0-9]{64}$')

    @model_validator(mode='after')
    def valid(self):
        if len({t.child_id for t in self.targets}) != len(self.targets):
            raise ValueError('Duplicate child')
        if self.confirm and self.review is None:
            raise ValueError('Preview required')
        return self


def fail(message='calendar_conflict', code=409):
    raise HTTPException(code, message)


def current_rule(c, rule_id, expected):
    current = snapshot(c, rule_id)
    if current is None or current['revision'] != expected:
        fail()
    return current


def review_rules(c, rule_id, source, proposals, *, copy, confirm, review, planner, today, sync):
    # Caller holds a write transaction even for previews. The savepoint below
    # includes the existing audit triggers, and leaves no preview history.
    scopes = []
    for rule in proposals:
        planner.require_child(c, rule.child_id)
        planner.require_home(c, rule.child_id, rule.home_id)
        rows = [list(row) for row in c.execute("""SELECT r.id,r.home_id,r.data,
            (SELECT COALESCE(MAX(h.id),0) FROM history_log h
             WHERE h.entity='custody' AND h.entity_id=r.id)
            FROM custody r WHERE r.child_id=? ORDER BY r.id""", (rule.child_id,))]
        if copy and any(json.loads(row[2]) == rule.model_dump(mode='json') for row in rows):
            fail()
        scopes.append([rule.child_id, rows])
    proposal_json = [rule.model_dump(mode='json') for rule in proposals]
    unchanged = not copy and len(proposal_json)==1 and proposal_json[0]==source['rule']

    def write():
        if unchanged:
            return [rule_id]
        ids = []
        for rule in proposals:
            if copy:
                ids.append(c.execute('INSERT INTO custody(child_id,home_id,data) VALUES(?,?,?)',
                                     (rule.child_id, rule.home_id, rule.model_dump_json())).lastrowid)
            else:
                c.execute('UPDATE custody SET home_id=?,data=? WHERE id=? AND child_id=?',
                          (rule.home_id, rule.model_dump_json(), rule_id, rule.child_id))
                ids.append(rule_id)
        return ids

    c.execute('SAVEPOINT custody_review')
    try:
        write()
        reports = []
        for rule in proposals:
            first = max(today, rule.repeat.start)
            # A quarter misses seasonal or annual collisions. Keep the
            # review within the planner's existing maximum civil-day horizon.
            last = min(first + timedelta(days=365), date(2200, 12, 31))
            if first > last:
                fail('Date hors limites', 422)
            reports.append({'child_id': rule.child_id, 'home_id': rule.home_id,
                            'first': first.isoformat(), 'last': last.isoformat(),
                            'segments': planner.preview_custody(c, rule.child_id, first, last)})
    finally:
        c.execute('ROLLBACK TO custody_review')
        c.execute('RELEASE custody_review')
    payload = [rule_id, source['revision'], copy, proposal_json, scopes, reports]
    token = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=True,
                                     separators=(',', ':')).encode('ascii')).hexdigest()
    ids = []
    if confirm:
        if review != token:
            fail()
        # A copy is a new allocation, not permission to introduce an ambiguous
        # household. Existing edit semantics retain explicit conflict review.
        if copy and any(s['status'] == 'conflict' for report in reports for s in report['segments']):
            fail('Resolve custody conflicts before applying vacation plan')
        ids = write()
        if not unchanged:
            sync(c)
    return {'review': token, 'confirmed': confirm, 'changed': bool(confirm and not unchanged),
            'reports': reports, 'ids': ids}


def create_rule(c, body, planner, today, sync):
    """Review a new rule against the exact committed child configuration."""
    rule = body.rule
    planner.require_child(c, rule.child_id)
    planner.require_home(c, rule.child_id, rule.home_id)
    # Preserve the review of the original start, including historical rules.
    # If that window misses the coming quarter, also review the current year.
    first = rule.repeat.start
    last = min(first + timedelta(days=365), date(2200, 12, 31))
    if first > last:
        fail('Date hors limites', 422)
    ranges = [(first, last)]
    if (first < today and rule.repeat.frequency != 'once'
            and last < min(today + timedelta(days=92), date(2200, 12, 31))):
        ranges.append((today, min(today + timedelta(days=365), date(2200, 12, 31))))
    # V21 journals homes, rules, events, exceptions and school options. Bind
    # the preview even to changes later reverted to their original values.
    revision = c.execute('SELECT COALESCE(MAX(id),0) FROM custody_versions WHERE child_id=?',
                         (rule.child_id,)).fetchone()[0]
    reports = [{'child_id': rule.child_id, 'home_id': rule.home_id,
                'first': lo.isoformat(), 'last': hi.isoformat(),
                'segments': planner.preview_custody(c, rule.child_id, lo, hi, rule)}
               for lo, hi in ranges]
    payload = ['create', revision, rule.model_dump(mode='json'), reports]
    token = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=True,
                                     separators=(',', ':')).encode('ascii')).hexdigest()
    ids = []
    if body.confirm:
        if body.review != token:
            fail()
        ids.append(c.execute('INSERT INTO custody(child_id,home_id,data) VALUES(?,?,?)',
                             (rule.child_id, rule.home_id, rule.model_dump_json())).lastrowid)
        sync(c)
    return {'review': token, 'confirmed': body.confirm, 'changed': body.confirm,
            'reports': reports, 'ids': ids}


def edit(c, rule_id, body, planner, today, sync):
    source = current_rule(c, rule_id, body.revision)
    if source['rule']['child_id'] != body.rule.child_id:
        fail('Unknown rule', 404)
    return review_rules(c, rule_id, source, [body.rule], copy=False, confirm=body.confirm,
                        review=body.review, planner=planner, today=today, sync=sync)


def copy_rules(c, rule_id, body, planner, today, sync):
    source = current_rule(c, rule_id, body.revision)
    proposals = []
    for target in sorted(body.targets, key=lambda x: x.child_id):
        if target.child_id == source['rule']['child_id'] or target.start < today:
            fail('Vérifie les champs du formulaire.', 422)
        rule = {**source['rule'], 'child_id': target.child_id, 'home_id': target.home_id,
                'repeat': {**source['rule']['repeat'], 'start': target.start.isoformat()}}
        try:
            proposals.append(planner.Custody.model_validate(rule))
        except ValueError:
            fail('Vérifie les champs du formulaire.', 422)
    return review_rules(c, rule_id, source, proposals, copy=True, confirm=body.confirm,
                        review=body.review, planner=planner, today=today, sync=sync)
