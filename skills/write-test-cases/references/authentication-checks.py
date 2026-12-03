"""Pure auth gates; the caller supplies source-verified identity and Scout callbacks."""
from dataclasses import dataclass
import hashlib
import hmac
import re


@dataclass(frozen=True)
class IdentitySample:
    state: str
    identity_hash: str = ''
    http_status: int | None = None
    business_code: int | str | None = None

    def __post_init__(self):
        if self.state not in {'authenticated', 'identity_mismatch', 'unauthenticated', 'api_timeout', 'identity_unverified'}:
            raise ValueError('identity_state_invalid')
        if not isinstance(self.identity_hash, str) or (self.identity_hash and not re.fullmatch(r'[0-9a-f]{64}', self.identity_hash)):
            raise ValueError('identity_hash_invalid')
        if self.state in {'authenticated', 'identity_mismatch'} and not self.identity_hash:
            raise ValueError('identity_hash_required')
        if self.http_status is not None and (type(self.http_status) is not int or not 100 <= self.http_status <= 599):
            raise ValueError('http_status_invalid')
        if self.business_code is not None:
            if type(self.business_code) is int:
                return
            if not isinstance(self.business_code, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,64}', self.business_code):
                raise ValueError('business_code_invalid')


class AuthenticationBlocked(RuntimeError):
    def __init__(self, sample):
        self.sample = sample
        super().__init__(sample.state)


def identity_hash(value, *, key):
    if not isinstance(value, str) or not value or not isinstance(key, bytes) or len(key) < 16:
        raise ValueError('identity_hash_input_invalid')
    return hmac.new(key, value.encode('utf-8'), hashlib.sha256).hexdigest()


def classify_identity(*, response_received, authenticated, actual_hash, expected_hash,
                      http_status=None, business_code=None):
    if not isinstance(expected_hash, str) or not re.fullmatch(r'[0-9a-f]{64}', expected_hash):
        raise ValueError('expected_identity_hash_invalid')
    if type(response_received) is not bool or (authenticated is not None and type(authenticated) is not bool):
        raise ValueError('identity_sample_invalid')
    if http_status is not None and type(http_status) is not int:
        raise ValueError('http_status_invalid')
    if business_code is not None and type(business_code) not in (int, str):
        raise ValueError('business_code_invalid')
    if not response_received:
        state, actual_hash = 'api_timeout', ''
    elif authenticated is False:
        state, actual_hash = 'unauthenticated', ''
    elif authenticated is not True or not isinstance(actual_hash, str) or not re.fullmatch(r'[0-9a-f]{64}', actual_hash):
        state, actual_hash = 'identity_unverified', ''
    else:
        state = 'authenticated' if hmac.compare_digest(actual_hash, expected_hash) else 'identity_mismatch'
    return IdentitySample(state, actual_hash, http_status, business_code)


def ensure_identity(*, read_identity, reset_context, login_once, note, can_reset):
    """Check before login; reset only a proven wrong identity; never retry issuance."""
    sample = read_identity()
    note(sample)
    if sample.state == 'authenticated':
        return sample
    if sample.state == 'identity_mismatch':
        if can_reset is not True:
            raise AuthenticationBlocked(sample)
        reset_context()
        sample = read_identity()
        note(sample)
        if sample.state != 'unauthenticated':
            raise AuthenticationBlocked(sample)
    if sample.state != 'unauthenticated':
        raise AuthenticationBlocked(sample)
    login_once()
    sample = read_identity()
    note(sample)
    if sample.state != 'authenticated':
        raise AuthenticationBlocked(sample)
    return sample


def note_identity(case, sample):
    case.nexus.note('Authentication observation', auth_state=sample.state,
                    identity_hash=sample.identity_hash, http_status=sample.http_status,
                    business_code=sample.business_code)
