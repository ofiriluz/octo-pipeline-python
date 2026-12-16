import json
import os
import re
import shutil
import subprocess
from typing import Dict, Final, List, Optional

from octo_pipeline_python.utils.logger import logger

CONAN2_EXECUTABLE_ENV: Final[str] = "OCTO_CONAN2_EXECUTABLE"


class Conan2Error(Exception):
    pass


def conan_executable() -> str:
    """
    The Conan 2 client runs as its own process: Conan 1 and Conan 2 are the same pip package,
    so they can't be imported side by side. Point OCTO_CONAN2_EXECUTABLE at a Conan 2 venv
    """
    executable = os.environ.get(CONAN2_EXECUTABLE_ENV) or shutil.which("conan")
    if not executable:
        raise Conan2Error(f"No conan executable: set {CONAN2_EXECUTABLE_ENV} to a Conan 2 'conan'")
    return executable


def run(args: List[str], conan_home: str, cwd: Optional[str] = None,
        env: Optional[Dict[str, str]] = None, json_output: bool = False):
    """
    Runs a conan command with CONAN_HOME set, and returns its stdout (parsed if json_output)
    :param args:
    :param conan_home:
    :param cwd:
    :param env:
    :param json_output:
    :return:
    """
    command = [conan_executable(), *args]
    if json_output:
        command.append("--format=json")
    logger.info(f"Running [{' '.join(command)}]")
    full_env = {**os.environ, **(env or {}), "CONAN_HOME": conan_home}
    result = subprocess.run(command, cwd=cwd, env=full_env, text=True,
                            stdout=subprocess.PIPE if json_output else None)
    if result.returncode != 0:
        raise Conan2Error(f"[{' '.join(args[:2])}] failed with exit code {result.returncode}")
    return json.loads(result.stdout) if json_output else None


def channel(branch: str) -> str:
    """
    Conan 2 channel for a branch: lowercase, '/' and other characters Conan 2 rejects become '_'
    :param branch:
    :return:
    """
    return re.sub(r"[^a-z0-9_+.-]", "_", branch.lower())[:101]
