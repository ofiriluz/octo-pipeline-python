from typing import List, Optional

from pydantic import BaseModel, Field

from octo_pipeline_python.backends.conan2.models.conan2_configuration import \
    Conan2Configuration


class Conan2Model(BaseModel):
    config: Optional[str] = Field(default=None,
                                  description="Conan config to install into the Conan home (git URL or path), "
                                              "e.g. a shared remotes/profiles repo")
    config_ref: Optional[str] = Field(default=None, description="Branch or tag of `config` to install")
    profile: str = Field(default="default", description="Profile for the host and build contexts")
    configurations: Optional[List[Conan2Configuration]] = Field(default=None,
                                                                description="List of configurations to use, "
                                                                            "debug if not set")
    deploy: Optional[str] = Field(default=None, description="Remote to upload to")
    jobs: Optional[int] = Field(default=None, description="Parallel build jobs (tools.build:jobs)")
    build_policy: Optional[str] = Field(default=None,
                                        description="--build policy for install (e.g. 'missing'). "
                                                    "None never builds dependencies from source")
