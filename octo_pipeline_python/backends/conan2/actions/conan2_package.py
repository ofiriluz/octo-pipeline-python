import shutil

from octo_pipeline_python.actions.action_type import ActionType
from octo_pipeline_python.backends.backends_context import BackendsContext
from octo_pipeline_python.backends.conan2 import conan2_cli
from octo_pipeline_python.backends.conan2.actions.conan2_action import \
    Conan2Action
from octo_pipeline_python.backends.conan2.models import Conan2Model
from octo_pipeline_python.pipeline.pipeline_context import PipelineContext


class Conan2Package(Conan2Action):
    def run_configuration(self, conan_args: Conan2Model, conan_home: str, backends_context: BackendsContext,
                          pipeline_context: PipelineContext, configuration: str) -> None:
        from octo_pipeline_python.backends.conan2.conan2_backend import \
            Conan2Backend
        graph = conan2_cli.run(["export-pkg",
                                *self.recipe_args(conan_args, backends_context, pipeline_context, configuration),
                                "--lockfile", self.lockfile(backends_context, pipeline_context, configuration)],
                               conan_home, json_output=True)
        # Also at <working dir>/package/<name>/<configuration>, where the conan backend packages, for the
        # tools that read the package from there
        package_folder = graph["graph"]["nodes"]["0"]["package_folder"]
        target = Conan2Backend.package_folder(backends_context, pipeline_context, configuration)
        shutil.rmtree(target, ignore_errors=True)
        shutil.copytree(package_folder, target, symlinks=True)

    @property
    def action_type(self) -> ActionType:
        return ActionType.Package
