"""Stream multipart uploads, or preserve artifacts outside the checkout."""

import hashlib
from http.client import HTTPException
import json
import shutil
import tempfile
from urllib.request import Request, urlopen
from uuid import uuid4


def upload(url, token, case_id, meta, stream, control):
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
        while data := stream.read(65536):
            control.remaining()
            yield data
        yield tail

    headers = {"Content-Type": f"multipart/form-data; boundary={boundary}",
               "Content-Length": str(len(head) + meta["size"] + len(tail))}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = Request(url, data=chunks(), headers=headers, method="POST")
    with urlopen(req, timeout=min(30, control.remaining())) as response:
        result = json.load(response)
    if result.get("ok") is not True:
        raise ValueError(f"Upload rejected: {result.get('error', 'ok was not true')}")
    data = result["data"]
    if data["sha256"] != meta["sha256"] or data["size"] != meta["size"]:
        raise ValueError("Uploaded digest or size mismatch")
    return {k: data[k] for k in ("artifact_id", "name", "mime", "sha256", "size", "url")}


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
