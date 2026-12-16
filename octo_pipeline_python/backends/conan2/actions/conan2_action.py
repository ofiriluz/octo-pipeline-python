import os
from abc import abstractmethod
from typing import Final, List, Optional

from octo_pipeline_python.actions.action import Action
from octo_pipeline_python.actions.action_result import (ActionResult,
                                                        ActionResultCode)
from octo_pipeline_python.backends.backend import Backend
from octo_pipeline_python.backends.backends_context import BackendsContext
from octo_pipeline_python.backends.conan2 import conan2_cli
from octo_pipeline_python.backends.conan2.models import Conan2Model
from octo_pipeline_python.pipeline.pipeline_context import PipelineContext
from octo_pipeline_python.utils.logger import logger
from octo_pipeline_python.workspace.workspace_context import WorkspaceContext

LOCKFILE: Final[str] = "conan.lock"


class Conan2Action(Action):
    """
    Runs one conan command per configuration (per_configuration), or one in total
    """

    def prepare(self, backend: Backend,
                backends_context: BackendsContext,
                pipeline_context: PipelineContext,
                workspace_context: WorkspaceContext,
                action_name: Optional[str]) -> bool:
        return True

    def execute(self, backend: Backend,
                backends_context: BackendsContext,
                pipeline_context: PipelineContext,
                workspace_context: WorkspaceContext,
                action_name: Optional[str]) -> ActionResult:
        from octo_pipeline_python.backends.conan2.conan2_backend import \
            Conan2Backend
        conan_args: Conan2Model = backend.backend_args(backends_context, pipeline_context, workspace_context,
                                                       self.action_type, action_name)
        conan_home = Conan2Backend.conan_home(backends_context)
        try:
            for configuration in Conan2Backend.configurations(backends_context, pipeline_context):
                logger.info(f"[{pipeline_context.name}][{backend.backend_name()}] "
                            f"Running [{self.action_type.value}] for [{configuration}] configuration")
                self.run_configuration(conan_args, conan_home, backends_context, pipeline_context, configuration)
        except conan2_cli.Conan2Error as e:
            return ActionResult(action_type=self.action_type, result=[str(e)], result_code=ActionResultCode.FAILURE)
        return ActionResult(action_type=self.action_type, result=[], result_code=ActionResultCode.SUCCESS)

    @abstractmethod
    def run_configuration(self, conan_args: Conan2Model, conan_home: str, backends_context: BackendsContext,
                          pipeline_context: PipelineContext, configuration: str) -> None:
        pass

    def cleanup(self, backend: Backend,
                backends_context: BackendsContext,
                pipeline_context: PipelineContext,
                workspace_context: WorkspaceContext,
                action_name: Optional[str]) -> None:
        pass

    @staticmethod
    def recipe_args(conan_args: Conan2Model, backends_context: BackendsContext,
                    pipeline_context: PipelineContext, configuration: str) -> List[str]:
        """
        Arguments shared by install, build and export-pkg of the pipeline's recipe
        :param conan_args:
        :param backends_context:
        :param pipeline_context:
        :param configuration:
        :return:
        """
        from octo_pipeline_python.backends.conan2.conan2_backend import \
            Conan2Backend
        return [pipeline_context.source_dir,
                "-of", Conan2Backend.output_folder(backends_context, pipeline_context, configuration),
                *Conan2Backend.reference_args(pipeline_context),
                *Conan2Backend.build_type_args(conan_args, configuration)]

    @staticmethod
    def lockfile(backends_context: BackendsContext, pipeline_context: PipelineContext, configuration: str) -> str:
        from octo_pipeline_python.backends.conan2.conan2_backend import \
            Conan2Backend
        return os.path.join(Conan2Backend.output_folder(backends_context, pipeline_context, configuration), LOCKFILE)

    @staticmethod
    def jobs_args(conan_args: Conan2Model) -> List[str]:
        jobs = os.environ.get("OVERRIDE_CONAN_CPU_COUNT") or conan_args.jobs
        return ["-c", f"tools.build:jobs={jobs}"] if jobs else []
