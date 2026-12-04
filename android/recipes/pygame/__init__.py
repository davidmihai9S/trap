"""pygame 2.6.1 recipe for python-for-android.

The recipe that ships with python-for-android is pinned to pygame 2.1.0, which no
longer builds with current SDL2 / Python versions. This one builds pygame 2.6.1 from
the PyPI source release and regenerates its Cython sources with a Cython version
that supports the Python version python-for-android builds.
"""
import glob
import os
from os.path import join

import sh

from pythonforandroid.logger import info, shprint
from pythonforandroid.recipe import CompiledComponentsPythonRecipe
from pythonforandroid.util import current_directory


class Pygame2Recipe(CompiledComponentsPythonRecipe):
    version = '2.6.1'
    url = ('https://files.pythonhosted.org/packages/49/cc/'
           '08bba60f00541f62aaa252ce0cfbd60aebd04616c0b9574f755b583e45ae/'
           'pygame-{version}.tar.gz')
    sha256sum = '56fb02ead529cee00d415c3e007f75e0780c655909aaa8e8bf616ee09c9feb1f'

    site_packages_name = 'pygame'
    name = 'pygame'

    depends = ['sdl2', 'sdl2_image', 'sdl2_mixer', 'sdl2_ttf', 'setuptools', 'jpeg', 'png']
    hostpython_prerequisites = ['setuptools', 'Cython>=3.1,<4']
    call_hostpython_via_targetpython = False
    install_in_hostpython = False

    # C files in the source release that Cython generated (older Cython).
    CYTHON_OUTPUTS = [
        'src_c/_sdl2/audio.c', 'src_c/_sdl2/controller.c', 'src_c/_sdl2/mixer.c',
        'src_c/_sdl2/sdl2.c', 'src_c/_sdl2/video.c', 'src_c/pypm.c', 'src_c/_sprite.c',
    ]

    def prebuild_arch(self, arch):
        super().prebuild_arch(arch)
        with current_directory(self.get_build_dir(arch.arch)):
            setup_template = open(join("buildconfig", "Setup.Android.SDL2.in")).read()
            # pygame's Android template leaves the SIMD blitters out of the
            # surface module, but on arm64 surface.c calls them (SSE2 code
            # through sse2neon), so `import pygame.surface` failed with
            # "cannot locate symbol alphablit_alpha_sse2_argb_surf_alpha" and
            # the app closed at start. The desktop template lists them.
            simd = "src_c/simd_blitters_sse2.c src_c/simd_blitters_avx2.c"
            if simd not in setup_template:
                setup_template = setup_template.replace(
                    "surface src_c/surface.c", "surface " + simd + " src_c/surface.c")
            env = self.get_recipe_env(arch)
            env['ANDROID_ROOT'] = join(self.ctx.ndk.sysroot, 'usr')

            png = self.get_recipe('png', self.ctx)
            png_lib_dir = join(png.get_build_dir(arch.arch), '.libs')
            png_inc_dir = png.get_build_dir(arch)

            jpeg = self.get_recipe('jpeg', self.ctx)
            jpeg_inc_dir = jpeg_lib_dir = jpeg.get_build_dir(arch.arch)

            sdl_mixer_includes = ""
            for include_dir in self.get_recipe('sdl2_mixer', self.ctx).get_include_dirs(arch):
                sdl_mixer_includes += f"-I{include_dir} "

            sdl2_image_includes = ""
            for include_dir in self.get_recipe('sdl2_image', self.ctx).get_include_dirs(arch):
                sdl2_image_includes += f"-I{include_dir} "

            setup_file = setup_template.format(
                sdl_includes=(
                    " -I" + join(self.ctx.bootstrap.build_dir, 'jni', 'SDL', 'include') +
                    " -L" + join(self.ctx.bootstrap.build_dir, "libs", str(arch)) +
                    " -L" + png_lib_dir + " -L" + jpeg_lib_dir + " -L" + arch.ndk_lib_dir_versioned),
                sdl_ttf_includes="-I" + join(self.ctx.bootstrap.build_dir, 'jni', 'SDL2_ttf'),
                sdl_image_includes=sdl2_image_includes,
                sdl_mixer_includes=sdl_mixer_includes,
                jpeg_includes="-I" + jpeg_inc_dir,
                png_includes="-I" + png_inc_dir,
                freetype_includes=""
            )
            open("Setup", "w").write(setup_file)

    def build_arch(self, arch):
        # Regenerate the Cython sources with the host Python's Cython before the
        # normal build, so they match the Python version being built.
        self.install_hostpython_prerequisites()
        build_dir = self.get_build_dir(arch.arch)
        with current_directory(build_dir):
            # Cython 3.1+ refuses to assign __dict__ in __cinit__; the slot is
            # created on demand anyway, so the assignment can go.
            sprite_pyx = join('src_c', 'cython', 'pygame', '_sprite.pyx')
            with open(sprite_pyx) as f:
                source = f.read()
            with open(sprite_pyx, 'w') as f:
                f.write(source.replace('        self.__dict__ = {}\n', '        pass\n'))
            for rel in self.CYTHON_OUTPUTS:
                if os.path.exists(rel):
                    os.remove(rel)
            info('Regenerating pygame Cython sources')
            env = os.environ.copy()
            env.pop('PYTHONPATH', None)
            shprint(sh.Command(self.ctx.hostpython), 'setup.py', 'cython_only', _env=env)
            missing = [rel for rel in self.CYTHON_OUTPUTS if not glob.glob(rel)]
            if missing:
                raise RuntimeError('Cython did not generate: {}'.format(missing))
        super().build_arch(arch)

    def get_recipe_env(self, arch):
        env = super().get_recipe_env(arch)
        env['USE_SDL2'] = '1'
        env["PYGAME_CROSS_COMPILE"] = "TRUE"
        env["PYGAME_ANDROID"] = "TRUE"
        return env


recipe = Pygame2Recipe()
