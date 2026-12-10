from octo_pipeline_python.actions.action_type import ActionType
from octo_pipeline_python.backends.backends_context import BackendsContext
from octo_pipeline_python.backends.conan2 import conan2_cli
from octo_pipeline_python.backends.conan2.actions.conan2_action import \
    Conan2Action
from octo_pipeline_python.backends.conan2.models import Conan2Model
from octo_pipeline_python.pipeline.pipeline_context import PipelineContext


class Conan2Consume(Conan2Action):
    def run_configuration(self, conan_args: Conan2Model, conan_home: str, backends_context: BackendsContext,
                          pipeline_context: PipelineContext, configuration: str) -> None:
        # --update: resolve version ranges against the remotes, not only the cache, so the newest build wins.
        # The lockfile pins that graph for the build, unittests and package steps
        args = ["install", *self.recipe_args(conan_args, backends_context, pipeline_context, configuration),
                "--update", "--lockfile-out", self.lockfile(backends_context, pipeline_context, configuration)]
        if conan_args.build_policy:
            args += ["--build", conan_args.build_policy]
        conan2_cli.run(args, conan_home)

    @property
    def action_type(self) -> ActionType:
        return ActionType.Consume
