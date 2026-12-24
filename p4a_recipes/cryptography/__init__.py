from os.path import isfile, join
import shutil

import sh
from pythonforandroid.logger import info, shprint, warning
from pythonforandroid.recipe import RustCompiledComponentsRecipe


class CryptographyRecipe(RustCompiledComponentsRecipe):
    name = "cryptography"
    version = "46.0.3"
    url = "https://github.com/pyca/cryptography/archive/refs/tags/{version}.tar.gz"
    depends = ["openssl", "cffi"]

    def get_recipe_env(self, arch, **kwargs):
        env = super().get_recipe_env(arch, **kwargs)
        openssl_build_dir = self.get_recipe("openssl", self.ctx).get_build_dir(
            arch.arch
        )
        build_target = self.RUST_ARCH_CODES[arch.arch].upper().replace("-", "_")
        env[f"{build_target}_OPENSSL_INCLUDE_DIR"] = join(
            openssl_build_dir, "include"
        )
        env[f"{build_target}_OPENSSL_LIB_DIR"] = openssl_build_dir
        return env

    def postbuild_arch(self, arch):
        super().postbuild_arch(arch)
        rust_so = join(
            self.ctx.get_python_install_dir(arch.arch),
            "cryptography",
            "hazmat",
            "bindings",
            "_rust.abi3.so",
        )
        if not isfile(rust_so):
            return
        patchelf_path = shutil.which("patchelf")
        if not patchelf_path:
            warning(
                "patchelf not found; cannot patch libpython3.so in "
                f"{rust_so}"
            )
            return
        target_lib = f"libpython{self.ctx.python_recipe.link_version}.so"
        info(f"Patching {rust_so}: libpython3.so -> {target_lib}")
        shprint(
            sh.Command(patchelf_path),
            "--replace-needed",
            "libpython3.so",
            target_lib,
            rust_so,
        )


recipe = CryptographyRecipe()
