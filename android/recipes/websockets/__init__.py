"""websockets for python-for-android, pinned to the version the Metered SDK
supports (python-for-android drops version pins of plain pip requirements).
Installed as pure Python: the optional C speedups are not built."""
from pythonforandroid.recipe import PythonRecipe


class WebsocketsRecipe(PythonRecipe):
    version = '15.0.1'
    url = ('https://files.pythonhosted.org/packages/21/e6/'
           '26d09fab466b7ca9c7737474c52be4f76a40301b08362eb2dbc19dcc16c1/'
           'websockets-{version}.tar.gz')
    sha256sum = '82544de02076bafba038ce055ee6412d68da13ab47f0c60cab827346de828dee'
    site_packages_name = 'websockets'
    depends = ['setuptools']
    call_hostpython_via_targetpython = False

    def get_recipe_env(self, arch=None, with_flags_in_cc=True):
        env = super().get_recipe_env(arch, with_flags_in_cc)
        env['BUILD_EXTENSION'] = 'no'
        return env


recipe = WebsocketsRecipe()
