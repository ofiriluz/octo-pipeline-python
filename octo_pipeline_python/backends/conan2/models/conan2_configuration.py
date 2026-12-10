from enum import Enum


class Conan2Configuration(str, Enum):
    Debug = "debug"
    Release = "release"
    RelWithDebInfo = "relwithdebinfo"
    MinSizeRel = "minsizerel"
