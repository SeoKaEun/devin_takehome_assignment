# Licensed to the Apache Software Foundation (ASF) under one
# or more contributor license agreements.  See the NOTICE file
# distributed with this work for additional information
# regarding copyright ownership.  The ASF licenses this file
# to you under the Apache License, Version 2.0 (the
# "License"); you may not use this file except in compliance
# with the License.  You may obtain a copy of the License at
#
#   http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied.  See the License for the
# specific language governing permissions and limitations
# under the License.
"""Helpers shared by the import/export REST API endpoints."""

from __future__ import annotations

from datetime import datetime
from io import BytesIO
from typing import Any, Callable, Iterable, NamedTuple, TYPE_CHECKING
from zipfile import is_zipfile, ZipFile

from flask import request, Response, send_file

from superset.commands.importers.exceptions import (
    IncorrectFormatError,
    NoValidFilesFoundError,
)
from superset.commands.importers.v1.utils import get_contents_from_bundle
from superset.utils import json
from superset.utils.core import sanitize_cookie_token

if TYPE_CHECKING:
    from werkzeug.datastructures import FileStorage

ZIP_MIMETYPE = "application/zip"

# how long the client-provided download token cookie is kept, in seconds
DOWNLOAD_TOKEN_MAX_AGE = 600

ExportContents = Iterable[tuple[str, Callable[[], str]]]


def get_contents_from_upload(
    upload: FileStorage,
    allow_single_file: bool = False,
) -> dict[str, str]:
    """
    Read the configuration files from an uploaded import payload.

    :param upload: the uploaded file, either a ZIP bundle or a single config file
    :param allow_single_file: accept a bare YAML/JSON config in addition to a ZIP
    :raises IncorrectFormatError: the upload is not a ZIP and single files are not
        allowed
    :raises NoValidFilesFoundError: the upload has no importable file
    """
    if is_zipfile(upload):
        with ZipFile(upload) as bundle:
            contents = get_contents_from_bundle(bundle)
    elif allow_single_file:
        upload.seek(0)
        contents = {upload.filename: upload.read()}
    else:
        raise IncorrectFormatError("Not a ZIP file")

    if not contents:
        raise NoValidFilesFoundError()

    return contents


def get_json_form_field(name: str) -> dict[str, Any] | None:
    """
    Parse an optional JSON encoded field from the request form.
    """
    if name not in request.form:
        return None
    return json.loads(request.form[name])


class SSHTunnelCredentials(NamedTuple):
    passwords: dict[str, str] | None
    private_keys: dict[str, str] | None
    private_key_passwords: dict[str, str] | None


def get_ssh_tunnel_credentials() -> SSHTunnelCredentials:
    """
    Collect the SSH tunnel credentials passed alongside an import payload.
    """
    return SSHTunnelCredentials(
        passwords=get_json_form_field("ssh_tunnel_passwords"),
        private_keys=get_json_form_field("ssh_tunnel_private_keys"),
        private_key_passwords=get_json_form_field("ssh_tunnel_private_key_passwords"),
    )


def build_export_bundle(root: str, contents: ExportContents) -> BytesIO:
    """
    Write the files yielded by an export command into an in-memory ZIP bundle.

    :param root: name of the folder the files are nested under in the bundle
    :param contents: pairs of file name and lazy file content
    """
    buf = BytesIO()
    with ZipFile(buf, "w") as bundle:
        for file_name, file_content in contents:
            with bundle.open(f"{root}/{file_name}", "w") as fp:
                fp.write(file_content().encode())
    buf.seek(0)
    return buf


def send_zip_file(buf: BytesIO, filename: str) -> Response:
    """
    Return a ZIP buffer as an attachment, acknowledging the download token.

    Export endpoints echo a client-provided ``token`` query parameter back as a
    cookie so the client can tell the download completed.
    """
    response = send_file(
        buf,
        mimetype=ZIP_MIMETYPE,
        as_attachment=True,
        download_name=filename,
    )
    if token := sanitize_cookie_token(request.args.get("token")):
        response.set_cookie(token, "done", max_age=DOWNLOAD_TOKEN_MAX_AGE)
    return response


def export_zip_response(prefix: str, contents: ExportContents) -> Response:
    """
    Bundle the output of an export command into a timestamped ZIP attachment.

    :param prefix: resource name used to build the bundle and file name, eg ``chart``
    :param contents: pairs of file name and lazy file content
    """
    timestamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    root = f"{prefix}_export_{timestamp}"
    return send_zip_file(build_export_bundle(root, contents), f"{root}.zip")
