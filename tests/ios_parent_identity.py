"""Continuity of an associated profile in the disposable hosted iOS fixture."""
import secrets

import ios_signed_startup as signed
from q2_desktop_recovery import checked


class ParentProfileContinuity:
    def __init__(self, bundle, expected):
        self.bundle = bundle
        self.expected = expected
        self.witness = None

    def read(self, data):
        # The caller resolves the active container of the same simulator/app.
        # iOS can relocate that container during an XCTest reinstall. Prove
        # preservation with an independent random fixture file, never by
        # writing/reconstructing any application profile or signed assets.
        root = checked(data / 'Library/Application Support/NativeShell', data)
        profile, generation = signed.state(root, self.bundle, self.expected)
        proof = checked(root.parent / '.kot-q2-parent-continuity', data)
        if self.witness is None:
            witness = secrets.token_hex(32)
            with proof.open('x', encoding='ascii') as stream:
                stream.write(witness)
            self.witness = witness
        if signed.marker(proof, '[a-f0-9]{64}') != self.witness:
            raise RuntimeError('iOS parent continuity witness changed')
        return data, profile, generation


def require_same_parent_profile(previous, actual):
    same_path, same_profile, same_generation = (a == b for a, b in zip(previous, actual, strict=True))
    print(f'Q2 parent identity: containerSame={int(same_path)} profileSame={int(same_profile)} generationSame={int(same_generation)} witnessVerified=1', flush=True)
    if not same_profile or not same_generation:
        raise RuntimeError('iOS parent signed profile or generation changed')
