# Packages/LSP-terraform/plugin.py

from __future__ import annotations

import platform
import re
import shutil
import sys
from pathlib import Path

import sublime
from LSP.plugin import LspPlugin, OnPreStartContext
from lsp_utils import InstallDirectory, download_and_extract, http_request

TAG = '0.39.1'

# GitHub releases page: https://github.com/hashicorp/terraform-ls/releases
HASHICORP_RELEASES_BASE = 'https://releases.hashicorp.com/terraform-ls/{tag}/{filename}'
HASHICORP_SHA256_BASE = 'https://releases.hashicorp.com/terraform-ls/{tag}/terraform-ls_{tag}_SHA256SUMS'
HASHICORP_FILENAME_BASE = 'terraform-ls_{tag}_{platform}_{arch}.zip'
BINARY = 'terraform-ls.exe' if sublime.platform() == 'windows' else 'terraform-ls'


def plat() -> str | None:
    """Return the user friendly platform version that sublime is running on."""
    if sublime.platform() == 'osx':
        return 'darwin'
    if sublime.platform() == 'windows':
        return 'windows'
    if sublime.platform() == 'linux':
        if platform.system() == 'Linux':
            return 'linux'
        if sys.platform.startswith('freebsd'):
            return 'freebsd'
        if sys.platform.startswith('openbsd'):
            return 'openbsd'
    return None


def arch() -> str | None:
    """Return the user friendly architecture version that sublime is running on."""
    if sublime.arch() == "x32":
        return "386"
    elif sublime.arch() == "x64":
        return "amd64"
    elif sublime.arch() == "arm64":
        return "arm64"
    else:
        return None


class Terraform(LspPlugin):
    """LspPlugin implementation acts as a helper package for the Terraform Language Server (terraform-ls)."""

    @classmethod
    def on_pre_start_async(cls, context: OnPreStartContext) -> None:
        if plat() is None:
            raise ValueError('System platform not detected or supported')

        if arch() is None:
            raise ValueError('System architecture not detected or supported')

        filename = HASHICORP_FILENAME_BASE.format(tag=TAG, platform=plat(), arch=arch())
        install_dir = InstallDirectory(cls.plugin_storage_path, 'server', TAG, filename)
        server_dir = install_dir.install(lambda path: download_server(filename, path))
        cls.remove_legacy_installation()
        context.variables['server_path'] = str(server_dir / BINARY)

    @classmethod
    def remove_legacy_installation(cls) -> None:
        """Remove the server that previous releases extracted directly into the package storage."""
        storage_path = cls.plugin_storage_path
        version_file = storage_path / 'VERSION'
        if not version_file.is_file():
            return
        install_dir_pattern = re.compile(r'server-[0-9a-f]{8}')
        removed_all = True
        for path in storage_path.iterdir():
            if path == version_file or install_dir_pattern.fullmatch(path.name):
                continue
            try:
                if path.is_dir():
                    shutil.rmtree(path)
                else:
                    path.unlink()
            except OSError:
                removed_all = False
        # The VERSION file goes last, so that files still locked by a running server (on Windows) are retried on the
        # next start.
        if removed_all:
            version_file.unlink()


def download_server(filename: str, path: Path) -> None:
    """Download the release archive, verified against the release's SHA256SUMS, into the installation directory."""
    with http_request(HASHICORP_SHA256_BASE.format(tag=TAG)) as response:
        sha256sums = response.read().decode('utf-8')
    for line in sha256sums.splitlines():
        sha256, _, name = line.partition('  ')
        if name.strip() == filename:
            break
    else:
        raise ValueError(f'{filename} is missing from the SHA256SUMS of terraform-ls {TAG}')
    url = HASHICORP_RELEASES_BASE.format(tag=TAG, filename=filename)
    download_and_extract(url, path, executables=[BINARY], sha256=sha256.strip())


def plugin_loaded():
    Terraform.register()


def plugin_unloaded():
    Terraform.unregister()
