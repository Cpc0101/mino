#!/usr/bin/env python3
"""Execute auth-gate reference cases without UI, credentials, or cloud writes."""
import importlib.util
from pathlib import Path
import sys


def main():
    path = Path(__file__).resolve().parents[1] / 'skills/write-test-cases/references/authentication-checks.py'
    spec = importlib.util.spec_from_file_location('auth_checks', path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    key = b'isolated-fixture-hmac-key'
    target = module.identity_hash('synthetic-target', key=key)
    old = module.identity_hash('synthetic-old', key=key)
    def sample(received=True, auth=True, actual=target):
        return module.classify_identity(response_received=received, authenticated=auth,
                                        actual_hash=actual, expected_hash=target)
    assert sample().state == 'authenticated'
    assert sample(actual=old).state == 'identity_mismatch'
    assert sample(auth=False).state == 'unauthenticated'
    assert sample(received=False).state == 'api_timeout'
    assert sample(auth=None, actual='').state == 'identity_unverified'
    actions = []
    stream = iter([sample(actual=old), sample(auth=False), sample()])
    result = module.ensure_identity(read_identity=lambda: next(stream), reset_context=lambda: actions.append('reset'),
        login_once=lambda: actions.append('login'), note=lambda s: actions.append(s.state), can_reset=True)
    assert result.state == 'authenticated'
    assert actions == ['identity_mismatch', 'reset', 'unauthenticated', 'login', 'authenticated']
    for blocked_sample in (sample(received=False), sample(auth=None), sample(actual=old)):
        calls = []
        try:
            module.ensure_identity(read_identity=lambda: blocked_sample, reset_context=lambda: calls.append('reset'),
                login_once=lambda: calls.append('login'), note=lambda s: None, can_reset=False)
        except module.AuthenticationBlocked as exc:
            assert exc.sample == blocked_sample
        else:
            raise AssertionError('unverified identity allowed login')
        assert not calls
    calls = []
    samples = iter([sample(auth=False), sample(actual=old)])
    try:
        module.ensure_identity(read_identity=lambda: next(samples), reset_context=lambda: None,
            login_once=lambda: calls.append('login'), note=lambda s: None, can_reset=True)
    except module.AuthenticationBlocked as exc:
        assert exc.sample.state == 'identity_mismatch'
    else:
        raise AssertionError('post-login wrong identity was accepted')
    assert calls == ['login']
    for fields in ({'business_code': 'synthetic@example.invalid'}, {'http_status': -1}, {'identity_hash': 'raw-identity'}):
        try:
            module.IdentitySample('identity_unverified', **fields)
        except ValueError:
            pass
        else:
            raise AssertionError('unsafe diagnostic was accepted')
    print('PASS: five auth states; check-reset-login-check order; no login on unknown; no reset without verified boundary; no issuance retry')


if __name__ == '__main__':
    main()
