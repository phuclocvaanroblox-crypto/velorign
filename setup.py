"""Build a platform wheel locally with GCC; the PyPI upload is source-only."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from setuptools import Extension, setup
from setuptools.command.build_ext import build_ext


def elf_identity(path):
    with path.open('rb') as f:
        header = f.read(20)
    if (len(header) < 20 or header[:4] != b'\x7fELF' or header[4] not in (1, 2)
            or header[5] not in (1, 2)):
        raise RuntimeError(f'Not a supported ELF file: {path}')
    endian = 'little' if header[5] == 1 else 'big'
    return header[4], endian, int.from_bytes(header[18:20], endian), int.from_bytes(header[16:18], endian)


class GCCBuild(build_ext):
    def build_extension(self, ext):
        root = Path(__file__).resolve().parent
        target = Path(self.get_ext_fullpath(ext.name)).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        flags = ['-std=c11', '-O2', '-fPIC', '-ffreestanding', '-fno-builtin',
                 '-fno-stack-protector', '-fvisibility=hidden', '-nostdlib', '-shared',
                 '-Wl,-z,defs,-z,noexecstack,-z,max-page-size=16384,--hash-style=both']
        android = (sys.platform == 'android' or hasattr(sys, 'getandroidapilevel') or
                   '/com.termux/files/usr' in os.environ.get('PREFIX', ''))
        if not android and sys.platform != 'linux':
            raise RuntimeError('Velorign needs Android Termux or GNU/Linux.')
        # The kernel can report aarch64 even for a 32-bit Android Python.
        elf_class, endian, machine, _ = elf_identity(Path(sys.executable))
        actual = (elf_class, endian, machine)
        supported = {(2, 'little', 183), (1, 'little', 40), (2, 'little', 62)}
        if android and actual not in supported:
            raise RuntimeError('Termux needs ARM64, ARMv7 (32-bit), or x86_64 (64-bit).')
        if actual == (1, 'little', 40) and android:
            # Android armeabi-v7a uses the base AAPCS, not Debian armhf's hard-float calling convention.
            flags += ['-march=armv7-a', '-mfpu=vfpv3-d16', '-mfloat-abi=softfp']
        cc = os.environ.get('VELORIGN_GCC')
        with tempfile.TemporaryDirectory(prefix='velorign-gcc-', dir=root) as temp:
            work = Path(temp)
            shutil.copyfile(root / 'velorign' / 'dsp.c', work / 'dsp.c')
            result = work / 'dsp.so'
            if android and not cc:
                if not shutil.which('proot-distro'):
                    raise RuntimeError("Install proot-distro, then Debian and its gcc package first.")
                guest = '/mnt/velorign'
                cmd = ['proot-distro', 'login', 'debian', '--bind', f'{work}:{guest}', '--',
                       '/usr/bin/gcc', *flags, '-o', f'{guest}/dsp.so', f'{guest}/dsp.c']
            else:
                cc = cc or 'gcc'
                if not shutil.which(cc):
                    raise RuntimeError('GNU GCC is required to install Velorign.')
                cmd = [cc, *flags, '-o', str(result), str(work / 'dsp.c')]
            env = os.environ.copy()
            # PRoot may use Termux Python; do not inject pip's isolated environment.
            env.pop('PYTHONPATH', None)
            env.pop('PYTHONNOUSERSITE', None)
            subprocess.run(cmd, check=True, env=env)
            if elf_identity(result) != (*actual, 3):
                raise RuntimeError('GCC generated a .so for the wrong architecture. Install Debian/GCC matching your Termux userspace.')
            shutil.copyfile(result, target)


setup(ext_modules=[Extension('velorign.libvelorign', ['velorign/dsp.c'])],
      cmdclass={'build_ext': GCCBuild})
