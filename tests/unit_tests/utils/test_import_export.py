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

from io import BytesIO
from zipfile import ZipFile

import pytest
from flask import Flask
from werkzeug.datastructures import FileStorage

from superset.commands.importers.exceptions import (
    IncorrectFormatError,
    NoValidFilesFoundError,
)
from superset.utils.import_export import (
    build_export_bundle,
    export_zip_response,
    get_contents_from_upload,
    get_json_form_field,
    get_ssh_tunnel_credentials,
    send_zip_file,
)


def build_zip(files: dict[str, str]) -> FileStorage:
    buf = BytesIO()
    with ZipFile(buf, "w") as bundle:
        for name, contents in files.items():
            with bundle.open(name, "w") as fp:
                fp.write(contents.encode())
    buf.seek(0)
    return FileStorage(buf, filename="bundle.zip")


def test_get_contents_from_upload_zip() -> None:
    upload = build_zip({"bundle/metadata.yaml": "version: 1.0.0"})

    assert get_contents_from_upload(upload) == {"metadata.yaml": "version: 1.0.0"}


def test_get_contents_from_upload_rejects_single_file() -> None:
    upload = FileStorage(BytesIO(b"version: 1.0.0"), filename="metadata.yaml")

    with pytest.raises(IncorrectFormatError):
        get_contents_from_upload(upload)


def test_get_contents_from_upload_allows_single_file() -> None:
    upload = FileStorage(BytesIO(b"version: 1.0.0"), filename="metadata.yaml")

    assert get_contents_from_upload(upload, allow_single_file=True) == {
        "metadata.yaml": b"version: 1.0.0"
    }


def test_get_contents_from_upload_empty_bundle() -> None:
    with pytest.raises(NoValidFilesFoundError):
        get_contents_from_upload(build_zip({}))


def test_get_json_form_field(app: Flask) -> None:
    with app.test_request_context(
        data={"passwords": '{"databases/db.yaml": "secret"}'}
    ):
        assert get_json_form_field("passwords") == {"databases/db.yaml": "secret"}
        assert get_json_form_field("missing") is None


def test_get_ssh_tunnel_credentials(app: Flask) -> None:
    data = {
        "ssh_tunnel_passwords": '{"databases/db.yaml": "password"}',
        "ssh_tunnel_private_keys": '{"databases/db.yaml": "key"}',
    }
    with app.test_request_context(data=data):
        credentials = get_ssh_tunnel_credentials()

    assert credentials.passwords == {"databases/db.yaml": "password"}
    assert credentials.private_keys == {"databases/db.yaml": "key"}
    assert credentials.private_key_passwords is None


def test_build_export_bundle() -> None:
    buf = build_export_bundle(
        "chart_export_20240101T000000",
        [("metadata.yaml", lambda: "version: 1.0.0")],
    )

    with ZipFile(buf) as bundle:
        assert bundle.namelist() == ["chart_export_20240101T000000/metadata.yaml"]
        assert (
            bundle.read("chart_export_20240101T000000/metadata.yaml")
            == b"version: 1.0.0"
        )


def test_send_zip_file_sets_download_token_cookie(app: Flask) -> None:
    with app.test_request_context("/api/v1/chart/export/?token=my_token"):
        response = send_zip_file(BytesIO(b"zip"), "chart_export.zip")

    assert response.mimetype == "application/zip"
    assert "chart_export.zip" in response.headers["Content-Disposition"]
    assert "my_token=done" in response.headers["Set-Cookie"]


def test_send_zip_file_ignores_invalid_download_token(app: Flask) -> None:
    with app.test_request_context("/api/v1/chart/export/?token=not%20a%20token"):
        response = send_zip_file(BytesIO(b"zip"), "chart_export.zip")

    assert "Set-Cookie" not in response.headers


def test_export_zip_response(app: Flask) -> None:
    with app.test_request_context("/api/v1/chart/export/"):
        response = export_zip_response(
            "chart",
            [("metadata.yaml", lambda: "version: 1.0.0")],
        )

    filename = response.headers["Content-Disposition"].split("filename=")[1].strip('"')
    assert filename.startswith("chart_export_")
    assert filename.endswith(".zip")

    with ZipFile(BytesIO(b"".join(response.response))) as bundle:
        assert bundle.namelist() == [f"{filename[: -len('.zip')]}/metadata.yaml"]
