# Copyright 2021 Monty Taylor
#
# Licensed under the Apache License, Version 2.0 (the "License"); you may
# not use this file except in compliance with the License. You may obtain
# a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS, WITHOUT
# WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
# License for the specific language governing permissions and limitations
# under the License.

"""PEP-517 / PEP-660 support

Add::

    [build-system]
    requires = ["pbr>=6.0.0", "setuptools>=64.0.0"]
    build-backend = "pbr.build"

to ``pyproject.toml`` to use this.
"""

from __future__ import absolute_import
from __future__ import print_function

import os
import platform
import sys

import setuptools
from setuptools import build_meta

from pbr._compat import packaging as packaging_compat

__all__ = [
    'get_requires_for_build_sdist',
    'get_requires_for_build_wheel',
    'prepare_metadata_for_build_wheel',
    'build_wheel',
    'build_sdist',
    'build_editable',
]

pep660_support = (
    # setuptools has has __version__ since day 0. If it disappears in the
    # future, we're clearly on a newer version of setuptools
    not hasattr('setuptools', '__version__')
    or packaging_compat.parse_version(setuptools.__version__)
    >= packaging_compat.parse_version('64.0.0')
)

if pep660_support:
    __all__ += [
        'get_requires_for_build_editable',
        'prepare_metadata_for_build_editable',
    ]


def _check_pyproject_only_support():
    # PEP 517/660 hooks run with the source-tree root as their working
    # directory. Unlike the global setuptools hook, these are only called
    # when the project explicitly selects pbr as its build backend.
    if sys.version_info < (3, 11) and not (
        os.path.exists('setup.py') or os.path.exists('setup.cfg')
    ):
        raise RuntimeError(
            'This project only ships a pyproject.toml file, but you are '
            'using Python %s. pbr requires Python 3.11 or greater to '
            'build pyproject.toml-only projects' % platform.python_version()
        )


# PEP-517


def get_requires_for_build_wheel(config_settings=None):
    _check_pyproject_only_support()
    return build_meta.get_requires_for_build_wheel(
        config_settings=config_settings,
    )


def get_requires_for_build_sdist(config_settings=None):
    _check_pyproject_only_support()
    return build_meta.get_requires_for_build_sdist(
        config_settings=config_settings,
    )


def prepare_metadata_for_build_wheel(metadata_directory, config_settings=None):
    _check_pyproject_only_support()
    return build_meta.prepare_metadata_for_build_wheel(
        metadata_directory,
        config_settings=config_settings,
    )


def build_wheel(
    wheel_directory,
    config_settings=None,
    metadata_directory=None,
):
    _check_pyproject_only_support()
    return build_meta.build_wheel(
        wheel_directory,
        config_settings=config_settings,
        metadata_directory=metadata_directory,
    )


def build_sdist(sdist_directory, config_settings=None):
    _check_pyproject_only_support()
    return build_meta.build_sdist(
        sdist_directory,
        config_settings=config_settings,
    )


# PEP-660

if pep660_support:

    def build_editable(
        wheel_directory,
        config_settings=None,
        metadata_directory=None,
    ):
        _check_pyproject_only_support()
        return build_meta.build_editable(
            wheel_directory,
            config_settings=config_settings,
            metadata_directory=metadata_directory,
        )

    def get_requires_for_build_editable(config_settings=None):
        _check_pyproject_only_support()
        return build_meta.get_requires_for_build_editable(
            config_settings=config_settings,
        )

    def prepare_metadata_for_build_editable(
        metadata_directory,
        config_settings=None,
    ):
        _check_pyproject_only_support()
        return build_meta.prepare_metadata_for_build_editable(
            metadata_directory,
            config_settings=config_settings,
        )
