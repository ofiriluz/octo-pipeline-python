import os
import shutil
from threading import RLock
from typing import Final, List, Optional

from overrides import overrides

from octo_pipeline_python.actions.action_result import ActionResultCode
from octo_pipeline_python.actions.action_type import ActionType
from octo_pipeline_python.backends.backend import Backend
from octo_pipeline_python.backends.backend_auth_details import \
    BackendAuthDetails
from octo_pipeline_python.backends.backend_description import \
    BackendDescription
from octo_pipeline_python.backends.backends_context import BackendsContext
from octo_pipeline_python.backends.conan2 import conan2_cli
from octo_pipeline_python.backends.conan2.actions import (Conan2Build,
                                                          Conan2Consume,
                                                          Conan2Deploy,
                                                          Conan2Package,
                                                          Conan2UnitTests)
from octo_pipeline_python.backends.conan2.models import (Conan2Configuration,
                                                         Conan2Model)
from octo_pipeline_python.pipeline.pipeline_context import PipelineContext
from octo_pipeline_python.utils.logger import logger
from octo_pipeline_python.workspace.workspace_context import WorkspaceContext

TAG: Final[str] = "conan2"


class Conan2Backend(Backend):
    """
    Conan 2 backend. Unlike the conan backend it never imports Conan: it runs the Conan 2 CLI
    (conan2_cli), so both backends can be installed in one environment
    """

    def __init__(self) -> None:
        self.__actions = {
            ActionType.Consume: Conan2Consume(),
            ActionType.Build: Conan2Build(),
            ActionType.UnitTests: Conan2UnitTests(),
            ActionType.Package: Conan2Package(),
            ActionType.Deploy: Conan2Deploy()
        }
        self.__lock = RLock()

    @staticmethod
    def conan_home(backends_context: BackendsContext) -> str:
        return backends_context.attribute(TAG, "conan_home")

    @staticmethod
    def configurations(backends_context: BackendsContext, pipeline_context: PipelineContext) -> List[str]:
        return backends_context.attribute(TAG, "configurations", tag=pipeline_context.name)

    @staticmethod
    def output_folder(backends_context: BackendsContext, pipeline_context: PipelineContext,
                      configuration: str) -> str:
        return backends_context.attribute(TAG, f"output_folder.{configuration}", tag=pipeline_context.name)

    @staticmethod
    def package_folder(backends_context: BackendsContext, pipeline_context: PipelineContext,
                       configuration: str) -> str:
        return backends_context.attribute(TAG, f"package_folder.{configuration}", tag=pipeline_context.name)

    @staticmethod
    def reference_args(pipeline_context: PipelineContext) -> List[str]:
        """
        --name/--version/--user/--channel of the package this pipeline builds
        :param pipeline_context:
        :return:
        """
        args = ["--name", pipeline_context.name, "--version", pipeline_context.full_version,
                "--user", pipeline_context.user]
        if pipeline_context.head:
            args += ["--channel", conan2_cli.channel(pipeline_context.head)]
        return args

    @staticmethod
    def build_type_args(conan_args: Conan2Model, configuration: str) -> List[str]:
        return ["-pr:h", conan_args.profile, "-pr:b", conan_args.profile,
                "-s", f"build_type={Conan2Configuration(configuration).name}"]

    @overrides
    def initialize_backend(self,
                           backends_context: BackendsContext,
                           workspace_context: WorkspaceContext) -> bool:
        conan_dir = os.path.join(workspace_context.working_dir, TAG)
        conan_home = os.path.join(conan_dir, ".conan2")
        os.makedirs(conan_home, exist_ok=True)
        backends_context.add_attribute(TAG, "conan_dir", conan_dir)
        backends_context.add_attribute(TAG, "conan_home", conan_home)
        return True

    def __install_config(self, conan_args: Conan2Model, conan_home: str) -> None:
        # Once per Conan home: the config replaces the remotes and profiles, so it isn't repeated per action
        marker = os.path.join(conan_home, ".octo_config")
        wanted = f"{conan_args.config}@{conan_args.config_ref}"
        if os.path.exists(marker) and open(marker).read() == wanted:
            return
        if conan_args.config:
            args = ["config", "install", conan_args.config]
            if conan_args.config_ref:
                args += ["--args", f"--branch {conan_args.config_ref}"]
            conan2_cli.run(args, conan_home)
        else:
            conan2_cli.run(["profile", "detect", "--exist-ok"], conan_home)
        remotes = conan2_cli.run(["remote", "list"], conan_home, json_output=True)
        if any(remote["name"] == "conancenter" for remote in remotes):
            raise conan2_cli.Conan2Error("conancenter is a remote in the Conan home: the config must replace "
                                         "remotes.json (dependency confusion with public packages)")
        with open(marker, "w") as f:
            f.write(wanted)

    @overrides
    def initialize_backend_pipeline_action(self,
                                           action_type: ActionType,
                                           backends_context: BackendsContext,
                                           pipeline_context: PipelineContext,
                                           workspace_context: WorkspaceContext,
                                           action_name: Optional[str]) -> bool:
        with self.__lock:
            conan_args: Conan2Model = self.backend_args(backends_context, pipeline_context, workspace_context)
            try:
                self.__install_config(conan_args, self.conan_home(backends_context))
            except conan2_cli.Conan2Error as e:
                logger.error(f"[{pipeline_context.name}][{TAG}] Could not configure the Conan home - [{e}]")
                return False
            # Same folders as the conan backend, so tools reading them keep working
            configurations = [str(c.value) for c in (conan_args.configurations or [Conan2Configuration.Debug])]
            for configuration in configurations:
                output_folder = os.path.join(pipeline_context.working_dir, "conan", pipeline_context.name,
                                             configuration)
                os.makedirs(output_folder, exist_ok=True)
                backends_context.add_attribute(TAG, f"output_folder.{configuration}", output_folder,
                                               tag=pipeline_context.name)
                backends_context.add_attribute(TAG, f"package_folder.{configuration}",
                                               os.path.join(pipeline_context.working_dir, "package",
                                                            pipeline_context.name, configuration),
                                               tag=pipeline_context.name)
            backends_context.add_attribute(TAG, "configurations", configurations, tag=pipeline_context.name)
            return super().initialize_backend_pipeline_action(action_type, backends_context, pipeline_context,
                                                              workspace_context, action_name)

    @overrides
    def authenticate_backend(self, auth_details: BackendAuthDetails,
                             backends_context: BackendsContext,
                             workspace_context: WorkspaceContext,
                             pipeline_context: Optional[PipelineContext]) -> ActionResultCode:
        conan_home = self.conan_home(backends_context)
        try:
            if pipeline_context:
                self.__install_config(self.backend_args(backends_context, pipeline_context, workspace_context),
                                      conan_home)
            remotes = [auth_details.target] if auth_details.target else \
                [remote["name"] for remote in conan2_cli.run(["remote", "list"], conan_home, json_output=True)]
            for remote in remotes:
                # Credentials through Conan's env vars, never on the command line
                env_name = remote.upper().replace("-", "_")
                conan2_cli.run(["remote", "login", remote], conan_home, env={
                    f"CONAN_LOGIN_USERNAME_{env_name}": auth_details.username or "",
                    f"CONAN_PASSWORD_{env_name}": auth_details.secret.get_secret_value() if auth_details.secret else ""
                })
                logger.info(f"[{TAG}] Authenticated successfully to remote [{remote}]")
        except conan2_cli.Conan2Error as e:
            logger.error(f"[{TAG}] Failed to authenticate - [{e}]")
            return ActionResultCode.FAILURE
        return ActionResultCode.SUCCESS

    @overrides
    def cleanup_backend(self,
                        backends_context: BackendsContext,
                        workspace_context: WorkspaceContext) -> None:
        conan_dir = backends_context.attribute(TAG, "conan_dir")
        if os.path.exists(conan_dir):
            shutil.rmtree(conan_dir)

    @overrides
    def describe_backend(self,
                         backends_context: BackendsContext,
                         workspace_context: WorkspaceContext) -> BackendDescription:
        return BackendDescription(name=TAG,
                                  working_dir=os.path.join(workspace_context.working_dir, TAG),
                                  actions=self.__actions,
                                  backend_model=Conan2Model)

    @staticmethod
    def backend_name() -> str:
        return TAG
