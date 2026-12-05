"""Literal statements for the two structured checklist schemas.

Only the internal kind selects a statement; all runtime values use bindings.
"""
from types import MappingProxyType

QUERIES = MappingProxyType({
    "event": MappingProxyType({
        "header": "SELECT id,created,revision FROM event_checklists WHERE id=?",
        "history": "SELECT h.revision,h.changed,h.material_id,h.checked,l.name,l.quantity FROM event_checklist_history h LEFT JOIN event_checklist_lines l ON l.checklist_id=h.checklist_id AND l.material_id=h.material_id WHERE h.checklist_id=? AND h.revision<? ORDER BY h.revision DESC LIMIT ?",
        "page": "SELECT * FROM event_checklists WHERE child_id=? AND at>=? AND at<?",
        "retry": "SELECT 1 FROM event_checklist_history WHERE checklist_id=? AND revision=? AND actor_id=? AND material_id=? AND checked=?",
        "last_revision": "SELECT COALESCE(MAX(revision),0) FROM event_checklist_history WHERE checklist_id=? AND material_id=?",
        "future_rows": "SELECT * FROM event_checklists WHERE child_id=? AND at>? AND at<? AND cancelled=0 ORDER BY at,id LIMIT ?",
        "lines": "SELECT * FROM event_checklist_lines WHERE checklist_id=? ORDER BY position",
        "row": "SELECT * FROM event_checklists WHERE id=? AND child_id=?",
        "line": "SELECT * FROM event_checklist_lines WHERE checklist_id=? AND material_id=?",
        "update_line": "UPDATE event_checklist_lines SET checked=? WHERE checklist_id=? AND material_id=?",
        "bump": "UPDATE event_checklists SET revision=revision+1 WHERE id=?",
        "append": "INSERT INTO event_checklist_history(checklist_id,material_id,checked,actor_id,changed,revision) VALUES(?,?,?,?,?,?)",
        "summary": "SELECT * FROM event_checklists WHERE child_id=? AND at>=? AND at<? AND at>? AND cancelled=0 ORDER BY at,id LIMIT ?",
    }),
    "transfer": MappingProxyType({
        "header": "SELECT id,created,revision FROM transfer_checklists WHERE id=?",
        "history": "SELECT h.revision,h.changed,h.material_id,h.checked,l.name,l.quantity FROM transfer_checklist_history h LEFT JOIN transfer_checklist_lines l ON l.checklist_id=h.checklist_id AND l.material_id=h.material_id WHERE h.checklist_id=? AND h.revision<? ORDER BY h.revision DESC LIMIT ?",
        "page": "SELECT * FROM transfer_checklists WHERE child_id=? AND at>=? AND at<?",
        "retry": "SELECT 1 FROM transfer_checklist_history WHERE checklist_id=? AND revision=? AND actor_id=? AND material_id=? AND checked=?",
        "last_revision": "SELECT COALESCE(MAX(revision),0) FROM transfer_checklist_history WHERE checklist_id=? AND material_id=?",
        "future_rows": "SELECT * FROM transfer_checklists WHERE child_id=? AND at>? AND at<? AND cancelled=0 ORDER BY at,id LIMIT ?",
        "lines": "SELECT * FROM transfer_checklist_lines WHERE checklist_id=? ORDER BY position",
        "row": "SELECT * FROM transfer_checklists WHERE id=? AND child_id=?",
        "line": "SELECT * FROM transfer_checklist_lines WHERE checklist_id=? AND material_id=?",
        "update_line": "UPDATE transfer_checklist_lines SET checked=? WHERE checklist_id=? AND material_id=?",
        "bump": "UPDATE transfer_checklists SET revision=revision+1 WHERE id=?",
        "append": "INSERT INTO transfer_checklist_history(checklist_id,material_id,checked,actor_id,changed,revision) VALUES(?,?,?,?,?,?)",
        "summary": "SELECT * FROM transfer_checklists WHERE child_id=? AND at>=? AND at<? AND at>? AND cancelled=0 ORDER BY at,id LIMIT ?",
    }),
})
