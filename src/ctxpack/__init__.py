"""ctxpack: Pack codebases into clean, token-budgeted LLM context."""

from ctxpack.config import Config, ConfigError, load_config
from ctxpack.packer import PackOptions, PackResult, PackedFile, pack_directory

__all__ = [
    "Config",
    "ConfigError",
    "PackOptions",
    "PackResult",
    "PackedFile",
    "__version__",
    "load_config",
    "pack_directory",
]

__version__ = "0.2.0"
