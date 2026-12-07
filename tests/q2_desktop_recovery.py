"""Fault injection only in the signed executable store of disposable Q2 profiles."""
import hashlib
from pathlib import Path
import re

from ios_signed_startup import inventory, marker, UUID, CORRUPT


def checked(path, boundary):
    """Reject link/reparse traversal, including intermediate directories."""
    path, boundary = Path(path), Path(boundary)
    if not path.is_absolute() or not boundary.is_absolute() or not path.is_relative_to(boundary):
        raise ValueError('Store outside disposable profile')
    if '..' in path.relative_to(boundary).parts:
        raise ValueError('Store traversal outside disposable profile')
    if boundary.resolve(strict=True) != boundary:
        raise ValueError('Noncanonical disposable profile')
    for entry in (path, *path.parents):
        if entry.is_symlink() or entry.is_junction():
            raise ValueError('Redirected executable store')
        if entry == boundary:
            break
    return path


class Recovery:
    """Caller must attest app/renderer exit and family listener stopped before each fault."""
    def __init__(self, boundary, store, package, profile_identity):
        self.boundary = Path(boundary)
        self.store = checked(store, self.boundary)
        self.parked = checked(self.store.with_name(self.store.name + '-q2-evicted'), self.boundary)
        self.profile_identity = profile_identity
        self.profile = profile_identity()
        self.expected = inventory(package)
        lines = (package / 'manifest.kot').read_text(encoding='ascii').splitlines()
        if len(lines) < 2 or lines[0] != 'KOT-SHELL-PACKAGE-1' or not re.fullmatch('[a-f0-9]{64}', lines[1]):
            raise ValueError('Invalid bundled identity')
        self.bundle = lines[1]
        self.stage = 0
        self.first = self.selected()
        self.repaired = None
        if self.parked.exists():
            raise ValueError('Unexpected prior synthetic eviction')

    def selected(self):
        if self.profile_identity() != self.profile:
            raise ValueError('Native profile identity changed')
        root = checked(self.store, self.boundary)
        if not root.is_dir():
            raise ValueError('Missing signed store')
        name = marker(checked(root / 'active', self.boundary), re.escape(self.bundle) + '-' + UUID + '\n').rstrip('\n')
        if self.read(root, name) != self.expected:
            raise ValueError('Selected generation differs from bundled bytes')
        return name

    def read(self, root, name):
        directory = checked(root / name, self.boundary)
        assets = checked(directory / 'assets', self.boundary)
        for path in (directory / 'manifest.kot', directory / 'worker.js', *assets.iterdir()):
            checked(path, self.boundary)
        return inventory(directory)

    def damaged(self, root):
        expected = dict(self.expected)
        expected['worker.js'] = (len(CORRUPT), hashlib.sha256(CORRUPT).hexdigest())
        if self.read(root, self.first) != expected:
            raise ValueError('Damaged generation changed unexpectedly')

    def transition(self, name):
        order = ('recoverMarker', 'recoverCorrupt', 'recoverEvicted', 'verifyRecovery')
        if self.stage >= len(order) or order[self.stage] != name:
            raise ValueError('Unexpected recovery transition')
        selected = self.selected()
        if name == 'recoverMarker':
            if selected != self.first:
                raise ValueError('Unexpected starting generation')
            checked(self.store / 'active', self.boundary).unlink()
        elif name == 'recoverCorrupt':
            if selected != self.first:
                raise ValueError('Marker recovery changed surviving generation')
            checked(self.store / self.first / 'worker.js', self.boundary).write_bytes(CORRUPT)
            self.damaged(self.store)
        elif name == 'recoverEvicted':
            if selected == self.first:
                raise ValueError('Corruption recovery reused damaged generation')
            self.damaged(self.store)
            self.repaired = selected
            checked(self.parked, self.boundary)
            if self.parked.exists() or self.parked.is_symlink():
                raise ValueError('Unexpected eviction target')
            self.store.rename(self.parked)
            if self.store.exists():
                raise ValueError('Executable eviction incomplete')
        else:
            if selected in (self.first, self.repaired):
                raise ValueError('Eviction recovery reused parked generation')
            self.damaged(self.parked)
            if self.read(self.parked, self.repaired) != self.expected:
                raise ValueError('Parked repaired generation changed')
        self.stage += 1
