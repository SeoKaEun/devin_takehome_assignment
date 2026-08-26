---
title: pkg_resources Migration Guide
sidebar_position: 9
---

<!--
Licensed to the Apache Software Foundation (ASF) under one
or more contributor license agreements.  See the NOTICE file
distributed with this work for additional information
regarding copyright ownership.  The ASF licenses this file
to you under the Apache License, Version 2.0 (the
"License"); you may not use this file except in compliance
with the License.  You may obtain a copy of the License at

  http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing,
software distributed under the License is distributed on an
"AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
KIND, either express or implied.  See the License for the
specific language governing permissions and limitations
under the License.
-->

# pkg_resources Deprecation and Migration Guide

## Background

Setuptools 82.0.0 removed the deprecated `pkg_resources` API. Dependencies used with newer setuptools releases must use modern packaging APIs.

## Current Status

### Superset Codebase

The Superset codebase has already migrated away from `pkg_resources` to the modern `importlib.metadata` API:

- `superset/db_engine_specs/__init__.py` - Uses `from importlib.metadata import entry_points`
- All entry point loading uses the modern API

### Production Dependencies

Superset's locked dependencies are compatible with setuptools 83. Dependency upgrades must be checked for direct `pkg_resources` imports because package metadata alone does not expose them.

## Migration Path

### Dependency Requirements

Superset uses a setuptools release without `pkg_resources`:

```python
# requirements/base.in
setuptools>=83.0.0,<84.0.0
```

Dependencies that imported `pkg_resources` must be upgraded to compatible releases. For example, development environments require `nodeenv>=1.10.0`.

### Migration

Update all dependencies to use `importlib.metadata` instead of `pkg_resources`:

#### Migration Example

**Old (deprecated):**

```python
import pkg_resources

version = pkg_resources.get_distribution("package_name").version
entry_points = pkg_resources.iter_entry_points("group_name")
```

**New (recommended):**

```python
from importlib.metadata import version, entry_points

pkg_version = version("package_name")
eps = entry_points(group="group_name")
```

## Action Items

### For Superset Maintainers

1. The Superset codebase already uses `importlib.metadata`
2. Check third-party dependency source for direct `pkg_resources` imports
3. Keep dependency locks on releases compatible with the pinned setuptools version

### For Extension Developers

1. **Update your packages** to use `importlib.metadata` instead of `pkg_resources`
2. **Test with setuptools >= 82.0.0** after migrating

## References

- [setuptools pkg_resources deprecation notice](https://setuptools.pypa.io/en/latest/pkg_resources.html)
- [importlib.metadata documentation](https://docs.python.org/3/library/importlib.metadata.html)
- [Migration guide](https://setuptools.pypa.io/en/latest/deprecated/pkg_resources.html)
