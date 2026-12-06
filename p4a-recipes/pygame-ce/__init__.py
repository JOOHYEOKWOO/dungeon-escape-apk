"""Android pygame-ce recipe adapted from Rufus Pearce's MIT-licensed recipe."""

from os.path import join
from pathlib import Path
import shutil
import struct
from tempfile import TemporaryDirectory

from pythonforandroid.recipe import CompiledComponentsPythonRecipe
from pythonforandroid.toolchain import current_directory


def _patch_target_simd(setup_text, target_arch):
    if target_arch not in ("arm64-v8a", "x86_64"):
        raise ValueError(f"Unsupported pygame-ce Android ABI: {target_arch}")

    host_probe = "machine_name = platform.machine()"
    target_probe = f"machine_name = {target_arch!r}"
    if setup_text.count(target_probe) == 1 and host_probe not in setup_text:
        return setup_text
    if setup_text.count(host_probe) != 1 or target_probe in setup_text:
        raise RuntimeError("pygame-ce SIMD target probe changed; review the Android recipe")
    return setup_text.replace(host_probe, target_probe, 1)


def _install_cross_built_extensions(build_root, install_root, target_arch):
    machine_by_arch = {"arm64-v8a": 183, "x86_64": 62}
    if target_arch not in machine_by_arch:
        raise ValueError(f"Unsupported pygame-ce Android ABI: {target_arch}")

    source = build_root / "src_py"
    candidates = sorted(
        directory / "pygame"
        for directory in (build_root / "build").glob("lib.*")
        if (directory / "pygame").is_dir()
    )
    if not (source / "__init__.py").is_file() or len(candidates) != 1:
        raise RuntimeError("pygame-ce build_ext did not produce one pygame package")

    compiled = candidates[0]
    libraries = sorted(compiled.rglob("*.so"))
    if not libraries or not any(path.name.split(".")[0] == "base" for path in libraries):
        raise RuntimeError("pygame-ce cross-build is missing its base extension")
    for library in libraries:
        with library.open("rb") as binary:
            header = binary.read(20)
        if (
            len(header) < 20
            or header[:6] != b"\x7fELF\x02\x01"
            or struct.unpack_from("<H", header, 18)[0] != machine_by_arch[target_arch]
        ):
            raise RuntimeError(f"pygame-ce built a non-{target_arch} extension: {library}")

    install_root.mkdir(parents=True, exist_ok=True)
    destination = install_root / "pygame"
    if destination.is_symlink():
        raise RuntimeError("Refusing to overwrite a symlinked pygame package")
    with TemporaryDirectory(prefix=".pygame-ce-", dir=install_root) as staging:
        staged = Path(staging) / "pygame"
        shutil.copytree(source, staged)
        shutil.copytree(compiled, staged, dirs_exist_ok=True)
        if destination.exists():
            shutil.rmtree(destination)
        shutil.move(str(staged), str(destination))


class PygameCeRecipe(CompiledComponentsPythonRecipe):
    version = "2.5.8"
    url = "https://github.com/pygame-community/pygame-ce/archive/refs/tags/{version}.tar.gz"

    name = "pygame-ce"
    site_packages_name = "pygame"
    depends = [
        "sdl2",
        "sdl2_image",
        "sdl2_mixer",
        "sdl2_ttf",
        "setuptools",
        "jpeg",
        "png",
    ]
    call_hostpython_via_targetpython = False
    install_in_hostpython = False
    hostpython_prerequisites = ["setuptools", "Cython<3.2"]

    def install_python_package(self, arch, name=None, env=None, is_dir=True):
        _install_cross_built_extensions(
            Path(self.get_build_dir(arch.arch)),
            Path(self.ctx.get_python_install_dir(arch.arch)),
            arch.arch,
        )

    def get_recipe_env(self, arch, **kwargs):
        env = super().get_recipe_env(arch, **kwargs)
        env.update(
            ANDROID_ROOT=join(self.ctx.ndk.sysroot, "usr"),
            USE_SDL2="1",
            PYGAME_CROSS_COMPILE="TRUE",
            PYGAME_ANDROID="TRUE",
        )
        return env

    def prebuild_arch(self, arch):
        super().prebuild_arch(arch)
        with current_directory(self.get_build_dir(arch.arch)):
            setup_path = Path("setup.py")
            setup_text = setup_path.read_text(encoding="utf-8")
            setup_text = setup_text.replace(
                "os.path.abspath(sys.argv[0])",
                "os.path.abspath(__file__)",
            )
            marker = "import buildconfig.get_version as pg_ver"
            if "# Android setuptools path" not in setup_text:
                setup_text = setup_text.replace(
                    marker,
                    "# Android setuptools path\n"
                    "import os, sys\n"
                    "sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))\n"
                    + marker,
                    1,
                )
            setup_text = _patch_target_simd(setup_text, arch.arch)
            setup_path.write_text(setup_text, encoding="utf-8")

            with open(
                join("buildconfig", "Setup.Android.SDL2.in"),
                encoding="utf-8",
            ) as template_file:
                setup_template = template_file.read()

            png = self.get_recipe("png", self.ctx)
            png_lib_dir = join(png.get_build_dir(arch.arch), ".libs")
            png_inc_dir = png.get_build_dir(arch)
            jpeg = self.get_recipe("jpeg", self.ctx)
            jpeg_inc_dir = jpeg.get_build_dir(arch.arch)

            mixer_includes = " ".join(
                f"-I{directory}"
                for directory in self.get_recipe("sdl2_mixer", self.ctx).get_include_dirs(arch)
            )
            image_includes = " ".join(
                f"-I{directory}"
                for directory in self.get_recipe("sdl2_image", self.ctx).get_include_dirs(arch)
            )
            setup = setup_template.format(
                sdl_includes=(
                    " -I"
                    + join(self.ctx.bootstrap.build_dir, "jni", "SDL", "include")
                    + " -L"
                    + join(self.ctx.bootstrap.build_dir, "libs", str(arch))
                    + " -L"
                    + png_lib_dir
                    + " -L"
                    + jpeg_inc_dir
                    + " -L"
                    + arch.ndk_lib_dir_versioned
                ),
                sdl_ttf_includes="-I"
                + join(self.ctx.bootstrap.build_dir, "jni", "SDL2_ttf"),
                sdl_image_includes=image_includes,
                sdl_mixer_includes=mixer_includes,
                jpeg_includes="-I" + jpeg_inc_dir,
                png_includes="-I" + png_inc_dir,
                freetype_includes="",
            )
            with open("Setup", "w", encoding="utf-8") as setup_file:
                setup_file.write(setup)


recipe = PygameCeRecipe()
