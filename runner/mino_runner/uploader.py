import hashlib
from http.client import HTTPException
from io import BytesIO
import json
import os
import shutil
import ssl
import tempfile
from urllib.error import HTTPError
from urllib.parse import urljoin
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener
from uuid import uuid4


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _ssl_context():
    ctx = ssl.create_default_context()
    if not os.environ.get("SSL_CERT_FILE") and not ctx.cert_store_stats().get("x509_ca"):
        for candidate in ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt"):
            if os.path.isfile(candidate):
                ctx.load_verify_locations(cafile=candidate)
                break
    return ctx


_http = build_opener(_NoRedirect, HTTPSHandler(context=_ssl_context()))


def _post(url, token, body, headers, control, *, require_200=False):
    req = Request(url, data=body, headers=headers, method="POST")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with _http.open(req, timeout=min(180, control.remaining())) as response:
        if require_200 and response.status != 200:
            raise ValueError(f"Unexpected upload response: HTTP {response.status}")
        result = json.load(response)
    if result.get("ok") is not True:
        raise ValueError(f"Upload rejected: {result.get('error', 'ok was not true')}")
    return result["data"]


def _chunks(stream, control):
    while data := stream.read(65536):
        control.remaining()
        yield data


def upload_bytes(url, token, case_id, name, mime, payload, control):
    meta = dict(name=name, mime=mime, size=len(payload),
                sha256=hashlib.sha256(payload).hexdigest())
    with BytesIO(payload) as stream:
        return upload(url, token, case_id, meta, stream, control)


ACCOUNT_FIELDS = {"id": "MINO_ACCOUNT_ID", "username": "MINO_ACCOUNT_USERNAME", "email": "MINO_ACCOUNT_EMAIL",
                  "phone": "MINO_ACCOUNT_PHONE", "password": "MINO_ACCOUNT_PASSWORD", "otp": "MINO_ACCOUNT_OTP"}


def fetch_secrets(url, token, control):
    """Fetch the run's leased account once from Nexus; returns MINO_ACCOUNT_* values."""
    data = _post(url, token, b"{}", {"Content-Type": "application/json"}, control, require_200=True)
    account = data.get("account") if isinstance(data, dict) else None
    if account is None:
        return {}
    if not isinstance(account, dict):
        raise ValueError("Malformed run secrets response")
    return {env: str(account[key]) for key, env in ACCOUNT_FIELDS.items()
            if isinstance(account.get(key), (str, int)) and str(account[key])}


def send_callback(url, token, payload, timeout=15):
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    req = Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with _http.open(req, timeout=max(1.0, float(timeout))) as response:
        if not 200 <= response.status < 300:
            raise ValueError(f"Unexpected callback response: HTTP {response.status}")
        result = json.load(response)
    if result.get("ok") is not True:
        raise ValueError(f"Callback rejected: {result.get('error', 'ok was not true')}")
    return result.get("data")


def upload(url, token, case_id, meta, stream, control):
    headers = {"Content-Type": "application/json"}
    fields = {key: meta[key] for key in ("name", "mime", "sha256", "size")}
    body = json.dumps({"case_id": case_id, **fields}).encode()
    try:
        plan = _post(url.rstrip("/") + "/presign", token, body, headers, control, require_200=True)
    except HTTPError as exc:
        exc.close()
        if exc.code not in (404, 405):
            raise
        plan = {"mode": "multipart"}

    if plan["mode"] == "presigned_put":
        if not plan["commit_url"]:
            raise ValueError("Missing commit URL")
        put = Request(plan["upload_url"], data=_chunks(stream, control),
                      headers=plan.get("headers") or {}, method="PUT")
        if put.type not in ("http", "https"):
            raise ValueError("Expected an HTTP(S) upload URL")
        put.add_header("Content-Length", str(meta["size"]))
        with _http.open(put, timeout=min(180, control.remaining())) as response:
            if not 200 <= response.status < 300:
                raise ValueError(f"PUT failed: HTTP {response.status}")
        data = _post(urljoin(url, plan["commit_url"]), token, b"{}", headers, control)
    elif plan["mode"] == "multipart":
        target = urljoin(url, plan["upload_url"]) if plan.get("upload_url") else url
        data = _multipart(target, token, case_id, meta, stream, control)
    else:
        raise ValueError(f"Unexpected upload mode: {plan['mode']}")

    if data["sha256"] != meta["sha256"] or data["size"] != meta["size"]:
        raise ValueError("Uploaded digest or size mismatch")
    return {k: data[k] for k in ("artifact_id", "name", "mime", "sha256", "size", "url")}


def _multipart(url, token, case_id, meta, stream, control):
    boundary = uuid4().hex
    fields = {"case_id": case_id, **{k: meta[k] for k in ("name", "mime", "sha256")}}
    prefix = "".join(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'
        for key, value in fields.items()
    )
    head = (prefix + f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
            f'filename="artifact"\r\nContent-Type: {meta["mime"]}\r\n\r\n').encode()
    tail = f"\r\n--{boundary}--\r\n".encode()

    def chunks():
        yield head
        yield from _chunks(stream, control)
        yield tail

    headers = {"Content-Type": f"multipart/form-data; boundary={boundary}",
               "Content-Length": str(len(head) + meta["size"] + len(tail))}
    return _post(url, token, chunks(), headers, control)


def collect(case, attachments, project, url, token, control):
    for item in attachments:
        control.remaining()
        try:
            path = project / item["path"]
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
                stream.seek(0)
                meta = dict(name=item["name"], mime=item["mime"], sha256=digest,
                            size=path.stat().st_size)
                if url:
                    meta = upload(url, token, case["case_id"], meta, stream, control)
                else:
                    with tempfile.NamedTemporaryFile(prefix="mino-artifact-", suffix=path.suffix,
                                                     delete=False) as dest:
                        shutil.copyfileobj(stream, dest)
                        meta["path"] = dest.name
                case["artifacts"].append(meta)
        except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError) as exc:
            case["upload_errors"].append(f"{item['name']}: {exc}")
