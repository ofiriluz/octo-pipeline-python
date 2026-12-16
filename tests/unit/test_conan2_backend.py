"""Unit tests for the conan2 backend. The Conan CLI is stubbed (conan2_cli.run), so no Conan is needed."""
import json
from unittest import mock

import pytest

from octo_pipeline_python.actions.action_result import ActionResultCode
from octo_pipeline_python.backends.conan2 import conan2_cli
from octo_pipeline_python.backends.conan2.actions import (Conan2Build,
                                                          Conan2Consume,
                                                          Conan2Deploy,
                                                          Conan2Package,
                                                          Conan2UnitTests)
from octo_pipeline_python.backends.conan2.conan2_backend import Conan2Backend
from octo_pipeline_python.backends.conan2.models import Conan2Model


def make_pipeline(head="feature/PROJ-1/Fix"):
    pipeline = mock.MagicMock()
    pipeline.name = "my-lib"  # MagicMock(name=...) would set the mock's repr, not the attribute
    pipeline.source_dir = "/src"
    pipeline.working_dir = "/src/build"
    pipeline.full_version = "10.2.1.1+7"
    pipeline.user = "prod"
    pipeline.head = head
    return pipeline


def make_context(configurations=("debug", "relwithdebinfo")):
    ctx = mock.MagicMock()

    def attribute(_backend, name, tag=None):
        if name == "conan_home":
            return "/home/.conan2"
        if name == "configurations":
            return list(configurations)
        if name.startswith("output_folder."):
            return f"/src/build/conan/my-lib/{name.split('.', 1)[1]}"
        if name.startswith("package_folder."):
            return f"/src/build/package/my-lib/{name.split('.', 1)[1]}"
        raise KeyError(name)
    ctx.attribute.side_effect = attribute
    return ctx


def run_action(action, model=None, configurations=("debug",), head="feature/PROJ-1/Fix"):
    backend = mock.MagicMock()
    backend.backend_name.return_value = "conan2"
    backend.backend_args.return_value = model or Conan2Model(profile="linux")
    with mock.patch.object(conan2_cli, "run") as run:
        run.return_value = {"graph": {"nodes": {"0": {"package_folder": "/cache/p/pkg"}}}}
        with mock.patch("shutil.copytree"), mock.patch("shutil.rmtree"):
            result = action.execute(backend, make_context(configurations), make_pipeline(head), mock.MagicMock(), None)
    return result, [c.args[0] for c in run.call_args_list]


RECIPE = ["/src", "-of", "/src/build/conan/my-lib/debug",
          "--name", "my-lib", "--version", "10.2.1.1+7", "--user", "prod", "--channel", "feature_proj-1_fix",
          "-pr:h", "linux", "-pr:b", "linux", "-s", "build_type=Debug"]
LOCK = "/src/build/conan/my-lib/debug/conan.lock"


@pytest.mark.parametrize("branch, expected", [
    ("master", "master"),
    ("PROJ-2917/grpc_version", "proj-2917_grpc_version"),
    ("PR-939", "pr-939"),
    ("dev/a b@c", "dev_a_b_c"),
])
def test_channel(branch, expected):
    # Conan 2 rejects uppercase and '/'; branch names often contain uppercase
    assert conan2_cli.channel(branch) == expected


def test_consume_installs_with_update_and_lockfile():
    result, calls = run_action(Conan2Consume())
    assert result.result_code == ActionResultCode.SUCCESS
    assert calls == [["install", *RECIPE, "--update", "--lockfile-out", LOCK]]


def test_consume_build_policy():
    _, calls = run_action(Conan2Consume(), Conan2Model(profile="linux", build_policy="missing"))
    assert calls[0][-2:] == ["--build", "missing"]


def test_consume_runs_every_configuration():
    _, calls = run_action(Conan2Consume(), configurations=("debug", "relwithdebinfo"))
    assert [c[c.index("-s") + 1] for c in calls] == ["build_type=Debug", "build_type=RelWithDebInfo"]


def test_build_uses_lockfile_and_skips_tests():
    _, calls = run_action(Conan2Build())
    assert calls == [["build", *RECIPE, "--lockfile", LOCK, "-c", "tools.build:skip_test=True"]]


def test_unittests_runs_tests():
    _, calls = run_action(Conan2UnitTests())
    assert calls == [["build", *RECIPE, "--lockfile", LOCK, "-c", "tools.build:skip_test=False"]]


def test_jobs_from_settings_and_env(monkeypatch):
    _, calls = run_action(Conan2Build(), Conan2Model(profile="linux", jobs=4))
    assert calls[0][-2:] == ["-c", "tools.build:jobs=4"]
    monkeypatch.setenv("OVERRIDE_CONAN_CPU_COUNT", "2")
    _, calls = run_action(Conan2Build(), Conan2Model(profile="linux", jobs=4))
    assert calls[0][-2:] == ["-c", "tools.build:jobs=2"]


def test_package_exports_and_copies_to_package_folder():
    backend = mock.MagicMock()
    backend.backend_args.return_value = Conan2Model(profile="linux")
    with mock.patch.object(conan2_cli, "run") as run, mock.patch("shutil.copytree") as copytree, \
            mock.patch("shutil.rmtree"):
        run.return_value = {"graph": {"nodes": {"0": {"package_folder": "/cache/p/pkg"}}}}
        result = Conan2Package().execute(backend, make_context(("debug",)), make_pipeline(), mock.MagicMock(), None)
    assert result.result_code == ActionResultCode.SUCCESS
    assert run.call_args.args[0] == ["export-pkg", *RECIPE, "--lockfile", LOCK]
    assert run.call_args.kwargs["json_output"] is True
    copytree.assert_called_once_with("/cache/p/pkg", "/src/build/package/my-lib/debug", symlinks=True)


def test_deploy_uploads_this_build_only():
    _, calls = run_action(Conan2Deploy(), Conan2Model(profile="linux", deploy="dev-local"))
    assert calls == [["upload", "my-lib/10.2.1.1+7@prod/feature_proj-1_fix", "-r", "dev-local", "-c"]]


def test_deploy_needs_a_remote():
    result, calls = run_action(Conan2Deploy())
    assert result.result_code == ActionResultCode.FAILURE
    assert calls == []


def test_conan_failure_fails_the_action():
    backend = mock.MagicMock()
    backend.backend_args.return_value = Conan2Model(profile="linux")
    with mock.patch.object(conan2_cli, "run", side_effect=conan2_cli.Conan2Error("install failed")):
        result = Conan2Consume().execute(backend, make_context(), make_pipeline(), mock.MagicMock(), None)
    assert result.result_code == ActionResultCode.FAILURE


def test_cli_runs_with_conan_home_and_parses_json(monkeypatch, tmp_path):
    fake = tmp_path / "conan"
    fake.write_text('#!/bin/sh\necho "{\\"home\\": \\"$CONAN_HOME\\", \\"args\\": \\"$*\\"}"\n')
    fake.chmod(0o755)
    monkeypatch.setenv(conan2_cli.CONAN2_EXECUTABLE_ENV, str(fake))
    out = conan2_cli.run(["remote", "list"], "/my/home", json_output=True)
    assert out == {"home": "/my/home", "args": "remote list --format=json"}


def test_cli_raises_on_failure(monkeypatch, tmp_path):
    fake = tmp_path / "conan"
    fake.write_text("#!/bin/sh\nexit 3\n")
    fake.chmod(0o755)
    monkeypatch.setenv(conan2_cli.CONAN2_EXECUTABLE_ENV, str(fake))
    with pytest.raises(conan2_cli.Conan2Error, match="exit code 3"):
        conan2_cli.run(["install", "."], "/home")


def make_backend(tmp_path):
    backend = Conan2Backend()
    ctx = mock.MagicMock()
    attributes = {}
    ctx.add_attribute.side_effect = lambda b, k, v, tag=None, **kw: attributes.__setitem__((k, tag), v)
    ctx.attribute.side_effect = lambda b, k, tag=None: attributes[(k, tag)]
    workspace = mock.MagicMock()
    workspace.working_dir = str(tmp_path)
    backend.initialize_backend(ctx, workspace)
    return backend, ctx, attributes


def test_config_is_installed_once_and_conancenter_rejected(tmp_path):
    backend, ctx, _ = make_backend(tmp_path)
    model = Conan2Model(config="https://git/conan-config.git", config_ref="v1.0.0", profile="linux")
    pipeline = make_pipeline()
    pipeline.working_dir = str(tmp_path / "build")
    with mock.patch.object(Conan2Backend, "backend_args", return_value=model), \
            mock.patch.object(conan2_cli, "run") as run:
        run.side_effect = lambda args, *a, **k: [{"name": "release-local"}] if args[:2] == ["remote", "list"] \
            else None
        for _ in range(2):
            assert backend.initialize_backend_pipeline_action(mock.MagicMock(), ctx, pipeline, mock.MagicMock(), None) \
                is False  # the MagicMock action type has no action; the config part is what's checked
    installs = [c.args[0] for c in run.call_args_list if c.args[0][:2] == ["config", "install"]]
    assert installs == [["config", "install", "https://git/conan-config.git", "--args", "--branch v1.0.0"]]

    backend, ctx, _ = make_backend(tmp_path / "other")
    with mock.patch.object(Conan2Backend, "backend_args", return_value=model), \
            mock.patch.object(conan2_cli, "run") as run:
        run.side_effect = lambda args, *a, **k: [{"name": "conancenter"}] if args[:2] == ["remote", "list"] else None
        assert backend.initialize_backend_pipeline_action(mock.MagicMock(), ctx, pipeline, mock.MagicMock(), None) \
            is False
    assert not (tmp_path / "other" / "conan2" / ".conan2" / ".octo_config").exists()


def test_authenticate_passes_credentials_in_env_only(tmp_path):
    from octo_pipeline_python.backends.backend_auth_details import \
        BackendAuthDetails
    backend, ctx, _ = make_backend(tmp_path)
    auth = BackendAuthDetails(username="ci-user", secret="s3cr3t", target="release-local")
    with mock.patch.object(conan2_cli, "run") as run:
        assert backend.authenticate_backend(auth, ctx, mock.MagicMock(), None) == ActionResultCode.SUCCESS
    call = run.call_args
    assert call.args[0] == ["remote", "login", "release-local"]
    assert "s3cr3t" not in json.dumps(call.args[0])
    assert call.kwargs["env"] == {"CONAN_LOGIN_USERNAME_RELEASE_LOCAL": "ci-user",
                                  "CONAN_PASSWORD_RELEASE_LOCAL": "s3cr3t"}


def test_never_imports_conan():
    # Both backends share one environment; importing the conan package here would load Conan 1
    import ast
    import pathlib
    root = pathlib.Path(__file__).parents[2] / "octo_pipeline_python" / "backends" / "conan2"
    for path in root.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            assert not any(n == "conans" or n.startswith(("conans.", "conan.")) or n == "conan" for n in names), path
            # The conan backend package's __init__ loads Conan 1, and the conan2 wheel ships without it
            assert not any(n == "octo_pipeline_python.backends.conan" or
                           n.startswith("octo_pipeline_python.backends.conan.") for n in names), path
