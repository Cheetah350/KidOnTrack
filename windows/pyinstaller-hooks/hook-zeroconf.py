"""Keep LGPL zeroconf modules outside the embedded PYZ archive."""
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules, copy_metadata

module_collection_mode = 'py'
hiddenimports = collect_submodules('zeroconf') + collect_submodules('ifaddr')
datas = collect_data_files('zeroconf') + copy_metadata('zeroconf')
binaries = collect_dynamic_libs('zeroconf')
