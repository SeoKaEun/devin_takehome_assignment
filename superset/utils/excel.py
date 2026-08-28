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
import io
from datetime import datetime
from typing import Any

import pandas as pd
from pandas.api.types import is_object_dtype, is_string_dtype

from superset.utils.core import GenericDataType

# Fixed, neutral timestamp applied to workbook document properties so that
# exported files do not carry an environment-specific generation time.
NEUTRAL_TIMESTAMP = datetime(2000, 1, 1)

# Document properties that are reset to empty values on export so that
# exported workbooks do not carry identifying information.
NEUTRAL_DOCUMENT_PROPERTIES: dict[str, Any] = {
    "title": "",
    "subject": "",
    "author": "",
    "manager": "",
    "company": "",
    "category": "",
    "keywords": "",
    "comments": "",
    "status": "",
    "created": NEUTRAL_TIMESTAMP,
}

# Leading characters that turn a cell into a formula in spreadsheet apps. Shared
# with the streaming writer (superset.utils.excel_streaming) so both export paths
# guard against the same formula-injection vectors.
FORMULA_PREFIXES = {"=", "+", "-", "@"}


def _quote_formula(value: Any) -> Any:
    """Prefix a string with a quote when it would parse as a formula."""
    return (
        f"'{value}"
        if isinstance(value, str) and len(value) and value[0] in FORMULA_PREFIXES
        else value
    )


def quote_formulas(df: pd.DataFrame) -> pd.DataFrame:
    """
    Make sure to quote any formulas for security reasons.
    """
    # Columns are addressed positionally: duplicate labels (the verbose_map
    # rename can collapse two columns onto one name) make ``df[label]`` return
    # a DataFrame rather than a Series, which would silently skip quoting.
    for idx in range(len(df.columns)):
        series = df.iloc[:, idx]
        if is_object_dtype(series) or is_string_dtype(series):
            df.isetitem(idx, series.map(_quote_formula))

    # Column headers and index labels are written to the sheet as well, and
    # pivot exports promote data values into both (a hostile warehouse string
    # can become a header or row label), so quote them like the CSV writer
    # quotes its headers. ``rename`` applies the mapper to every level of a
    # MultiIndex.
    df = df.rename(columns=_quote_formula, index=_quote_formula)

    # ``rename`` above only touches axis *labels*. The axis *names* (e.g. a
    # pivoted group-by column promoted to ``df.index.name``, or per-level
    # names on a MultiIndex) are a separate attribute that pandas still
    # writes into the sheet as header cells, so quote those too.
    return df.rename_axis(index=_quote_formula, columns=_quote_formula)


def df_to_excel(df: pd.DataFrame, **kwargs: Any) -> Any:
    output = io.BytesIO()

    # make sure formulas are quoted, to prevent malicious injections
    df = quote_formulas(df)

    # pylint: disable=abstract-class-instantiated
    with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
        df.to_excel(writer, **kwargs)

        # Reset workbook document properties so the exported file does not
        # carry identifying details (authoring info, generation timestamps).
        writer.book.set_properties(NEUTRAL_DOCUMENT_PROPERTIES)

    return output.getvalue()


def apply_column_types(
    df: pd.DataFrame, column_types: list[GenericDataType]
) -> pd.DataFrame:
    """
    Applies the column types to the dataframe to prepare for an excel export

    :param df: The dataframe to apply the column types to
    :param column_types: The types of the columns
    :return: The dataframe with the column types applied
    """
    for idx, column_type in enumerate(column_types[: len(df.columns)]):
        series = df.iloc[:, idx]
        if column_type == GenericDataType.NUMERIC:
            try:
                series = pd.to_numeric(series)
                # if the number is too large, convert it to a string
                # Excel does not support numbers larger than 10^15
                series = series.map(
                    lambda x: (
                        str(x) if isinstance(x, (int, float)) and abs(x) > 10**15 else x
                    )
                )
            except ValueError:
                series = series.astype(str)
            df.isetitem(idx, series)
        elif isinstance(series.dtype, pd.DatetimeTZDtype):
            # timezones are not supported
            df.isetitem(idx, series.astype(str))
    return df
