# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or
# implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from __future__ import absolute_import
from __future__ import print_function

import os.path
import shlex
import sys

import fixtures
import packaging.utils
import testtools
import textwrap

from pbr._compat.five import ConfigParser
from pbr.tests import fixtures as pbr_fixtures
from pbr.tests.functional import base
from pbr.tests import util

PIPFLAGS = shlex.split(os.environ.get('PIPFLAGS', ''))
PIPVERSION = os.environ.get('PIPVERSION', 'pip')
PBRVERSION = os.environ.get('PBRVERSION', 'pbr')
REPODIR = os.environ.get('REPODIR', '')
WHEELHOUSE = os.environ.get('WHEELHOUSE', '')
PIP_CMD = ['-m', 'pip'] + PIPFLAGS + ['install', '-f', WHEELHOUSE]
PROJECTS = shlex.split(os.environ.get('PROJECTS', ''))


def all_projects():
    if os.environ.get('PBR_INTEGRATION', None) != '1':
        return

    if not REPODIR:
        return

    yielded = 0

    # Future: make this path parameterisable.
    excludes = set(['tempest', 'requirements'])
    for name in PROJECTS:
        name = name.strip()
        short_name = name.split('/')[-1]
        repo_dir = os.path.join(REPODIR, short_name)

        if os.path.exists(os.path.join(repo_dir, 'setup.py')):
            with open(os.path.join(repo_dir, 'setup.py'), 'rt') as f:
                if 'pbr' not in f.read():
                    continue
        elif os.path.exists(os.path.join(repo_dir, 'pyproject.toml')):
            with open(os.path.join(repo_dir, 'pyproject.toml'), 'rt') as f:
                if 'pbr' not in f.read():
                    continue
        else:
            continue

        if short_name in excludes:
            continue

        yielded += 1
        yield (short_name, {'name': name, 'short_name': short_name})

    if not yielded:
        raise Exception(
            'no projects found: is PROJECTS set, and do the paths exist'
        )


class TestIntegration(base.BaseTestCase):

    scenarios = list(all_projects())

    def setUp(self):
        # Integration tests need a higher default - big repos can be slow to
        # clone, particularly under guest load.
        env = fixtures.EnvironmentVariable(
            'OS_TEST_TIMEOUT', os.environ.get('OS_TEST_TIMEOUT', '600')
        )
        with env:
            super(TestIntegration, self).setUp()
        util.config_git()

    @testtools.skipUnless(
        os.environ.get('PBR_INTEGRATION', None) == '1',
        'integration tests not enabled',
    )
    def test_integration(self):
        # Test that we can:
        # - run sdist from the repo in a venv
        # - install the resulting tarball in a new venv
        # - pip install the repo
        # - pip install -e the repo
        # We don't break these into separate tests because we'd need separate
        # source dirs to isolate from side effects of running pip, and the
        # overheads of setup would start to beat the benefits of parallelism.
        path = os.path.join(REPODIR, self.short_name)
        setup_cfg = os.path.join(path, 'setup.cfg')
        project_name = packaging.utils.canonicalize_name(
            self.short_name
        ).lower()
        # These projects should all have setup.cfg files but we'll be careful
        if os.path.exists(setup_cfg):
            config = ConfigParser()
            config.read(setup_cfg)
            if config.has_section('metadata'):
                raw_name = config.get(
                    'metadata', 'name', fallback='notapackagename'
                )
                # Technically we should really only need to use the raw
                # name because all our projects should be good and use
                # normalized names but they don't...
                project_name = packaging.utils.canonicalize_name(
                    raw_name
                ).lower()
        constraints = os.path.join(
            REPODIR, 'requirements', 'upper-constraints.txt'
        )
        tmp_constraints = os.path.join(
            self.useFixture(fixtures.TempDir()).path, 'upper-constraints.txt'
        )
        # We need to filter out the package we are installing to avoid
        # conflicts with the constraints.
        with open(constraints, 'r') as src:
            with open(tmp_constraints, 'w') as dest:
                for line in src:
                    constraint = line.split('===')[0]
                    constraint = packaging.utils.canonicalize_name(
                        constraint
                    ).lower()
                    if project_name != constraint:
                        dest.write(line)
        pip_cmd = PIP_CMD + ['-c', tmp_constraints]

        with pbr_fixtures.Venv(
            'sdist',
            modules=['pip', 'wheel', 'build', 'setuptools', PBRVERSION],
            pip_cmd=PIP_CMD,
        ) as venv:
            python = venv.python
            pbr_fixtures.CapturedSubprocess(
                'sdist',
                [python, '-m', 'build', '-s', '--no-isolation'],
                cwd=path,
                test_case=self,
            )

        with pbr_fixtures.Venv(
            'tarball',
            modules=['pip', 'wheel', PBRVERSION],
            pip_cmd=PIP_CMD,
        ) as venv:
            python = venv.python
            filename = os.path.join(
                path, 'dist', os.listdir(os.path.join(path, 'dist'))[0]
            )
            pbr_fixtures.CapturedSubprocess(
                'tarball',
                [python] + pip_cmd + [filename],
                test_case=self,
            )

        with pbr_fixtures.Venv(
            'install-git',
            modules=['pip', 'wheel', PBRVERSION],
            pip_cmd=PIP_CMD,
        ) as venv:
            root = venv.path
            python = venv.python
            pbr_fixtures.CapturedSubprocess(
                'install-git',
                [python] + pip_cmd + ['git+file://' + path],
                test_case=self,
            )
            if self.short_name == 'nova':
                found = False
                for _, _, filenames in os.walk(root):
                    if 'alembic.ini' in filenames:
                        found = True
                self.assertTrue(found)

        with pbr_fixtures.Venv(
            'install-editable',
            modules=['pip', 'wheel', PBRVERSION],
            pip_cmd=PIP_CMD,
        ) as venv:
            python = venv.python
            pbr_fixtures.CapturedSubprocess(
                'install-editable',
                [python] + pip_cmd + ['-e', path],
                test_case=self,
            )


class TestInstallWithoutPbr(base.BaseTestCase):

    @testtools.skipUnless(
        os.environ.get('PBR_INTEGRATION', None) == '1',
        'integration tests not enabled',
    )
    def test_install_without_pbr(self):
        """Test install of a thing that depends on a thing using pbr."""
        tempdir = self.useFixture(fixtures.TempDir()).path
        # a directory containing sdists of the things we're going to depend on
        # in using-package.
        dist_dir = os.path.join(tempdir, 'distdir')
        os.mkdir(dist_dir)

        venv = pbr_fixtures.Venv('nopbr', ['pip', 'wheel', 'build'])
        venv.create()

        # create packages
        #
        # we have a pbr-less package that depends on a pbr-using package
        pkgs = {
            'pkgTest': {
                # override setup.py, setup.cfg since we don't want pbr used for
                # this package
                'setup.py': textwrap.dedent(
                    """\
                    #!/usr/bin/env python
                    import setuptools
                    setuptools.setup(
                        name='pkgTest',
                        # TODO(clarkb) should we use a random prefix to
                        # avoid collisions?
                        install_requires=['pkgReq'],
                    )
                    """
                ),
            },
            # We don't need to use PBRVERSION here because we precreate the
            # pbr sdist and point to it with find_links.
            'pkgReq': {
                # ...but we use the standard setup.py, setup.cfg provided by
                # the fixture since we do want pbr here, in the dependency
                'pyproject.toml': textwrap.dedent(
                    """\
                    [build-system]
                    requires = ["pbr"]
                    build-backend = "pbr.build"
                    """
                ),
                'requirements.txt': textwrap.dedent(
                    """\
                    pbr
                    """
                ),
                'pkgReq/__init__.py': "",
                'pkgReq/__main__.py': textwrap.dedent(
                    """\
                    # import pbr to ensure it has been installed
                    # (it's a runtime dep)
                    import pbr

                    print("FakeTest loaded and ran")
                    """
                ),
            },
        }
        pkg_dirs = self.useFixture(pbr_fixtures.Packages(pkgs)).package_dirs
        test_pkg_dir = pkg_dirs['pkgTest']
        req_pkg_dir = pkg_dirs['pkgReq']

        # build sdist for pbr; we need build isolation here (the default)
        # since the venv doesn't have setuptools installed
        self._run_cmd(
            venv.python,
            ('-m', 'build', '-s', '-o', dist_dir, pbr_fixtures.PBR_ROOT),
            allow_fail=False,
        )

        # build sdist for our pbr-using dependency package; we need build
        # isolation here since the venv doesn't have pbr installed (pkgReq
        # declares pbr as a build dependency in its pyproject.toml)
        self._run_cmd(
            venv.python,
            ('-m', 'build', '-s', '-o', dist_dir, req_pkg_dir),
            allow_fail=False,
        )

        # download setuptools into dist_dir so that pip's build isolation
        # can find it with --no-index
        self._run_cmd(
            venv.python,
            (
                '-m',
                'pip',
                'download',
                '--no-deps',
                '-d',
                dist_dir,
                'setuptools',
            ),
            allow_fail=False,
        )

        # install both packages using --no-index to avoid network requests
        # and ensure we are really testing the local version of pbr; pip's
        # build isolation will install setuptools and pbr (declared in
        # pkgReq's pyproject.toml) from dist_dir
        pbr_fixtures.CapturedSubprocess(
            'nopbr',
            [
                venv.python,
                '-m',
                'pip',
                'install',
                '--no-index',
                '-f',
                dist_dir,
                '.',
            ],
            cwd=test_pkg_dir,
            test_case=self,
        )
        # execute code that should only be present if the install worked.
        pbr_fixtures.CapturedSubprocess(
            'nopbr',
            [venv.python, '-m', 'pkgReq'],
            cwd=test_pkg_dir,
            test_case=self,
        )

        venv.delete()


# Handle various compatability issues with pip and setuptools versions against
# python3 versions. Unfortunately python3.12 in particular isn't very backward
# compatible with pip and setuptools.
# TODO(clarkb) add other distros like EL9 and EL10
if sys.version_info[0:3] < (3, 10, 0):
    lts_scenarios = [
        ('Bionic', {'pip': '9.0.1', 'setuptools': '39.0.1'}),
        ('Stretch', {'pip': '9.0.1', 'setuptools': '33.1.1'}),
        ('EL8', {'pip': '9.0.3', 'setuptools': '39.2.0'}),
        ('Buster', {'pip': '18.1', 'setuptools': '40.8.0'}),
        ('Focal', {'pip': '20.0.2', 'setuptools': '45.2.0'}),
    ]
elif sys.version_info[0:3] < (3, 12, 0):
    lts_scenarios = [
        ('Bullseye', {'pip': '20.3.4', 'setuptools': '52.0.0'}),
        ('Bookworm', {'pip': '23.0.1', 'setuptools': '66.1.1'}),
        ('Focal', {'pip': '20.0.2', 'setuptools': '45.2.0'}),
        ('Jammy', {'pip': '22.0.2', 'setuptools': '59.6.0'}),
    ]
else:
    lts_scenarios = [
        ('Noble', {'pip': '24.0.0', 'setuptools': '68.1.2'}),
    ]


class TestLTS(base.BaseTestCase):

    scenarios = [
        ('pip-latest', {'pip': None, 'setuptools': None}),
    ] + lts_scenarios

    @testtools.skipUnless(
        os.environ.get('PBR_INTEGRATION', None) == '1',
        'integration tests not enabled',
    )
    def test_pip_versions(self):
        """Test installation using different versions of pip, setuptools."""
        pkgs = {
            'test_markers': {
                'requirements.txt': textwrap.dedent(
                    """\
                    pkg_a; python_version=='1.2'
                    pkg_b; python_version!='1.2'
                    """
                )
            },
            'pkg_a': {},
            'pkg_b': {},
        }
        pkg_dirs = self.useFixture(pbr_fixtures.Packages(pkgs)).package_dirs
        temp_dir = self.useFixture(fixtures.TempDir()).path
        repo_dir = os.path.join(temp_dir, 'repo')

        modules = [
            'pip' if self.pip is None else 'pip==%s' % self.pip,
            (
                'setuptools'
                if self.setuptools is None
                else 'setuptools==%s' % self.setuptools
            ),
            'wheel',
            'build',
            # we install pbr separately to ensure that we are testing pbr
            # itself with the versions of pip and setuptools installed here
        ]

        with pbr_fixtures.Venv('markers', modules=modules) as venv:
            os.mkdir(repo_dir)
            pbr = 'file://%s#egg=pbr' % pbr_fixtures.PBR_ROOT
            # Installing PBR is a reasonable indication that we are not broken
            # on this particular combination of setuptools and pip.
            self._run_cmd(
                venv.python,
                [
                    '-m',
                    'pip',
                    'install',
                    '--no-build-isolation',
                    pbr,
                ],
                cwd=venv.path,
                allow_fail=False,
            )
            for pkg in pkg_dirs:
                self._run_cmd(
                    venv.python,
                    [
                        '-m',
                        'build',
                        '-s',
                        '--no-isolation',
                        '-o',
                        repo_dir,
                        '.',
                    ],
                    cwd=pkg_dirs[pkg],
                    allow_fail=False,
                )
            self._run_cmd(
                venv.python,
                [
                    '-m',
                    'pip',
                    'install',
                    # we use no-index to avoid network requests and ensure we are
                    # really testing the local version of pbr
                    '--no-index',
                    # With --no-index above we can't install deps for isolated
                    # builds. Just rely on the existing installs for now.
                    '--no-build-isolation',
                    '-f',
                    repo_dir,
                    'test_markers',
                ],
                cwd=venv.path,
                allow_fail=False,
            )

            # confirm that dependencies were installed along with the package
            # itself
            pkgs = self._run_cmd(
                venv.python,
                ['-m', 'pip', 'freeze'],
                cwd=venv.path,
                allow_fail=False,
            )[0]
            # Depending on the version of pip/setuptools etc the name of the
            # installed package may be noramlized to 'pkg-b'. As of March 2024
            # 'pkg_b' is what we get and previously 'pkg-b' was the result.
            self.assertTrue('pkg_b' in pkgs or 'pkg-b' in pkgs)
