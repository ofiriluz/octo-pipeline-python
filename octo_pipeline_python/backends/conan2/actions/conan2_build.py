from octo_pipeline_python.actions.action_type import ActionType
from octo_pipeline_python.backends.backends_context import BackendsContext
from octo_pipeline_python.backends.conan2 import conan2_cli
from octo_pipeline_python.backends.conan2.actions.conan2_action import \
    Conan2Action
from octo_pipeline_python.backends.conan2.models import Conan2Model
from octo_pipeline_python.pipeline.pipeline_context import PipelineContext


class Conan2Build(Conan2Action):
    # Recipes call cmake.test() in build(); tests run in the unittests step instead
    skip_test = True

    def run_configuration(self, conan_args: Conan2Model, conan_home: str, backends_context: BackendsContext,
                          pipeline_context: PipelineContext, configuration: str) -> None:
        conan2_cli.run(["build", *self.recipe_args(conan_args, backends_context, pipeline_context, configuration),
                        "--lockfile", self.lockfile(backends_context, pipeline_context, configuration),
                        "-c", f"tools.build:skip_test={self.skip_test}", *self.jobs_args(conan_args)],
                       conan_home)

    @property
    def action_type(self) -> ActionType:
        return ActionType.Build


class Conan2UnitTests(Conan2Build):
    # The same conan build: CMake only rebuilds what changed, then build() runs the tests
    skip_test = False

    @property
    def action_type(self) -> ActionType:
        return ActionType.UnitTests
