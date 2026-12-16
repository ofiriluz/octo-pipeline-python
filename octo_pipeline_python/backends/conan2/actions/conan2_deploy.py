from typing import Optional

from octo_pipeline_python.actions.action import Action
from octo_pipeline_python.actions.action_result import (ActionResult,
                                                        ActionResultCode)
from octo_pipeline_python.actions.action_type import ActionType
from octo_pipeline_python.backends.backend import Backend
from octo_pipeline_python.backends.backends_context import BackendsContext
from octo_pipeline_python.backends.conan2 import conan2_cli
from octo_pipeline_python.backends.conan2.models import Conan2Model
from octo_pipeline_python.pipeline.pipeline_context import PipelineContext
from octo_pipeline_python.utils.logger import logger
from octo_pipeline_python.workspace.workspace_context import WorkspaceContext


class Conan2Deploy(Action):
    """
    One upload of the reference sends the packages of every configuration, so unlike the other conan2 actions this
    doesn't run per configuration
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
        """
        Uploads the recipe and every packaged configuration of this build to the deploy remote
        """
        from octo_pipeline_python.backends.conan2.conan2_backend import \
            Conan2Backend
        conan_args: Conan2Model = backend.backend_args(backends_context, pipeline_context, workspace_context,
                                                       self.action_type, action_name)
        if not conan_args.deploy:
            return ActionResult(action_type=self.action_type, result=["No deploy remote set"],
                                result_code=ActionResultCode.FAILURE)
        reference = f"{pipeline_context.name}/{pipeline_context.full_version}@{pipeline_context.user}"
        if pipeline_context.head:
            reference += f"/{conan2_cli.channel(pipeline_context.head)}"
        logger.info(f"[{pipeline_context.name}][{backend.backend_name()}] Uploading [{reference}] "
                    f"to [{conan_args.deploy}]")
        try:
            conan2_cli.run(["upload", reference, "-r", conan_args.deploy, "-c"],
                           Conan2Backend.conan_home(backends_context))
        except conan2_cli.Conan2Error as e:
            return ActionResult(action_type=self.action_type, result=[str(e)], result_code=ActionResultCode.FAILURE)
        return ActionResult(action_type=self.action_type, result=[], result_code=ActionResultCode.SUCCESS)

    def cleanup(self, backend: Backend,
                backends_context: BackendsContext,
                pipeline_context: PipelineContext,
                workspace_context: WorkspaceContext,
                action_name: Optional[str]) -> None:
        pass

    @property
    def action_type(self) -> ActionType:
        return ActionType.Deploy
