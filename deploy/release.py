"""Build, verify, install and activate a private Kirameku release on Linux."""

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path
from urllib.request import ProxyHandler, build_opener


class ReleaseError(RuntimeError):
    pass


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "release.json"
COMMIT = re.compile(r"[0-9a-f]{40}")
RUNTIME_PATHS = (Path(".venv"), Path("frontend/.next/cache"), Path(".ready"))
SERVICES = ("kirameku-api.service", "kirameku-web.service")


def run(*argv, cwd=None, env=None):
    subprocess.run(argv, cwd=cwd, env=env, check=True)


def output(*argv, cwd=None):
    return subprocess.check_output(argv, cwd=cwd, text=True).strip()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def identity(value):
    if not isinstance(value, str) or not COMMIT.fullmatch(value):
        raise ReleaseError("Expected a full Git commit ID.")
    return value


def inventory(root, *, installed=False):
    result = {}
    root = root.resolve()
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if relative == Path(MANIFEST):
            continue
        if relative in RUNTIME_PATHS or any(parent in RUNTIME_PATHS for parent in relative.parents):
            if installed:
                continue
            raise ReleaseError(f"Runtime state is forbidden in an artifact: {relative}")
        if path.is_symlink():
            link = os.readlink(path)
            if Path(link).is_absolute() or root not in path.resolve(strict=False).parents:
                raise ReleaseError(f"Artifact link leaves its payload: {relative}")
            if not path.exists():
                raise ReleaseError(f"Artifact link is broken: {relative}")
            result[relative.as_posix()] = {"link": link}
        elif path.is_file():
            digest = hashlib.sha256()
            with path.open("rb") as source:
                for chunk in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(chunk)
            result[relative.as_posix()] = {"sha256": digest.hexdigest()}
        elif not path.is_dir():
            raise ReleaseError(f"Unexpected artifact entry: {relative}")
    return result


def attributes():
    return {"system": platform.system(), "machine": platform.machine()}


def seal(root, commit, toolchain):
    manifest = {"commit": identity(commit), "toolchain": toolchain,
                "platform": attributes(), "libc": platform.libc_ver(), "files": inventory(root)}
    (root / MANIFEST).write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def verify(root, *, installed=False):
    if root.is_symlink() or not root.is_dir() or (root / MANIFEST).is_symlink():
        raise ReleaseError("A release must be a direct directory with its own manifest.")
    manifest = read_json(root / MANIFEST)
    if identity(manifest["commit"]) != root.name or manifest["platform"] != attributes():
        raise ReleaseError("Release name or target platform does not match its manifest.")
    libc_family, libc_version = platform.libc_ver()
    build_family, build_version = manifest["libc"]
    if libc_family == build_family == "glibc":
        if tuple(map(int, libc_version.split("."))) < tuple(map(int, build_version.split("."))):
            raise ReleaseError("Target glibc is older than the build environment.")
    if manifest["files"] != inventory(root, installed=installed):
        raise ReleaseError("Artifact files differ from the manifest.")
    for item in ("frontend/server.js", "backend/requirements.lock", "backend/admin/dist/index.html"):
        if not (root / item).is_file():
            raise ReleaseError(f"Artifact missing {item}.")
    return manifest


def need_versions(versions, *, build):
    actual = {"python": platform.python_version(),
              "node": output("node", "--version").removeprefix("v"),
              "pip": output(sys.executable, "-m", "ensurepip", "--version").split()[1]}
    if build:
        actual["pnpm"] = output("pnpm", "--version")
    for tool, version in actual.items():
        if version != versions[tool]:
            raise ReleaseError(f"{tool} {versions[tool]} required, found {version}.")


def fixture_env():
    env = os.environ.copy()
    for key in ("OSS_ACCESS_KEY_ID", "OSS_ACCESS_KEY_SECRET", "OSS_BUCKET_NAME",
                "OSS_ENDPOINT", "OSS_CUSTOM_DOMAIN", "OSS_PREFIX"):
        env[key] = "fixture"
    env.update(DATABASE_URL="sqlite://", SECRET_KEY="local-build-fixture-key-with-at-least-32-bytes",
               GITHUB_CLIENT_ID="", GITHUB_CLIENT_SECRET="")
    return env


def record_dependencies(staged, web, admin, python):
    """Record resolved production packages without retaining build paths."""
    def node_packages(directory):
        packages = set()
        pending = json.loads(output("pnpm", "list", "--prod", "--depth", "Infinity",
                                    "--json", "--loglevel=error", cwd=directory))
        while pending:
            entry = pending.pop()
            for group in ("dependencies", "optionalDependencies"):
                for name, child in entry.get(group, {}).items():
                    packages.add((name, child["version"]))
                    pending.append(child)
        return [{"name": name, "version": version} for name, version in sorted(packages)]

    packages = {
        "frontend": node_packages(web),
        "admin": node_packages(admin),
        "backend": json.loads(output(str(python), "-m", "pip", "list", "--format", "json",
                                     "--disable-pip-version-check")),
    }
    (staged / "dependencies.json").write_text(json.dumps(packages, indent=2) + "\n", encoding="utf-8")


def sync_python(venv, lock):
    python = venv / "bin/python"
    if not python.exists():
        run(sys.executable, "-m", "venv", str(venv))
    run(str(python), "-m", "pip", "install", "--disable-pip-version-check", "--no-compile",
        "--require-hashes", "-r", str(lock))
    run(str(python), "-m", "pip", "check", "--disable-pip-version-check")
    return python


def build_release(revision, output_dir):
    commit = identity(output("git", "rev-parse", "--verify", f"{revision}^{{commit}}", cwd=ROOT))
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / commit
    if target.exists() or target.is_symlink():
        raise ReleaseError("This commit already has an artifact in the output directory.")
    with tempfile.TemporaryDirectory(prefix=".build-", dir=output_dir) as temporary:
        temporary = Path(temporary)
        archive = temporary / "source.tar"
        run("git", "archive", "--format=tar", f"--output={archive}", commit, cwd=ROOT)
        checkout = temporary / "source"
        with tarfile.open(archive) as source:
            source.extractall(checkout, filter="data")
        versions = read_json(checkout / "deploy/toolchain.json")
        need_versions(versions, build=True)
        api, web = checkout / "Kirameku-backend", checkout / "Kirameku"
        python = sync_python(temporary / "test-env", api / "requirements.lock")
        run(str(python), "-m", "unittest", "discover", "-s", "tests", cwd=api, env=fixture_env())
        web_env = os.environ.copy()
        web_env.update(KIRAMEKU_GIT_SHA=commit, KIRAMEKU_BUILD_STATIC="1",
                       KIRAMEKU_API_ORIGIN="http://127.0.0.1:8000",
                       NEXT_PUBLIC_API_URL="", NEXT_TELEMETRY_DISABLED="1")
        admin = api / "admin"
        for directory in (web, admin):
            run("pnpm", "install", "--frozen-lockfile", "--ignore-scripts", cwd=directory)
        run("node", "--experimental-strip-types", "--test", "tests/markdown-html.test.mjs", cwd=web)
        run("pnpm", "build", cwd=web, env=web_env)
        run("pnpm", "exec", "vite", "build", cwd=admin)

        staged = temporary / commit
        staged.mkdir()
        frontend, backend = staged / "frontend", staged / "backend"
        shutil.copytree(web / ".next/standalone", frontend, symlinks=True)
        shutil.copytree(web / "public", frontend / "public", dirs_exist_ok=True, symlinks=True)
        shutil.copytree(web / ".next/static", frontend / ".next/static", dirs_exist_ok=True, symlinks=True)
        for directory in ("app", "migrations"):
            shutil.copytree(api / directory, backend / directory, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(admin / "dist", backend / "admin/dist")
        shutil.copyfile(api / "requirements.lock", backend / "requirements.lock")
        shutil.copyfile(checkout / "LICENSE", staged / "LICENSE")
        (staged / "licenses").mkdir()
        for font in ("geist", "geist-mono", "noto-serif-sc"):
            shutil.copyfile(web / "node_modules/@fontsource-variable" / font / "LICENSE",
                            staged / "licenses" / f"{font}.txt")
        record_dependencies(staged, web, admin, python)
        seal(staged, commit, versions)
        verify(staged)
        staged.rename(target)
    return target


def install_release(source, base, state, service_user):
    import pwd

    manifest = verify(source)
    need_versions(manifest["toolchain"], build=False)
    target = base / "releases" / source.name
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        with tempfile.TemporaryDirectory(prefix=".install-", dir=target.parent) as temporary:
            staged = Path(temporary) / source.name
            shutil.copytree(source, staged, symlinks=True)
            verify(staged)
            staged.rename(target)
    if verify(target, installed=True) != manifest:
        raise ReleaseError("The installed release differs from the incoming manifest.")
    if (target / ".ready").is_file():
        return target
    cache = state / "cache" / source.name
    cache.mkdir(parents=True, exist_ok=True)
    account = pwd.getpwnam(service_user)
    if os.geteuid() == 0:
        os.chown(cache, account.pw_uid, account.pw_gid)
    elif os.geteuid() != account.pw_uid:
        raise ReleaseError("Install as root or as the specified service user.")
    cache_link = target / "frontend/.next/cache"
    if not cache_link.is_symlink():
        cache_link.symlink_to(cache, target_is_directory=True)
    if cache_link.resolve() != cache.resolve():
        raise ReleaseError("Installed Next cache points at an unexpected directory.")
    sync_python(target / ".venv", target / "backend/requirements.lock")
    (target / ".ready").touch()
    return target


def link_release(base, name, release):
    with tempfile.TemporaryDirectory(prefix=".link-", dir=base) as temporary:
        link = Path(temporary) / name
        link.symlink_to(os.path.relpath(release, base), target_is_directory=True)
        link.replace(base / name)


def read_pointer(base, name):
    pointer = base / name
    if not pointer.is_symlink():
        if pointer.exists():
            raise ReleaseError(f"{name} must be a managed release symlink.")
        return None
    target = pointer.resolve(strict=True)
    if target.parent != (base / "releases").resolve():
        raise ReleaseError(f"{name} points outside the release directory.")
    identity(target.name)
    return target


def ready_release(base, commit):
    candidate = base / "releases" / identity(commit)
    if not (candidate / ".ready").is_file() or (candidate / ".ready").is_symlink():
        raise ReleaseError("Release has not been installed.")
    verify(candidate, installed=True)
    return candidate


def activate(base, commit, restart, health, stop=None):
    candidate = ready_release(base, commit)
    current = read_pointer(base, "current")
    if current == candidate:
        if not health():
            raise ReleaseError("The active release failed its health checks.")
        return
    if current is not None:
        ready_release(base, current.name)
        link_release(base, "previous", current)
    link_release(base, "current", candidate)
    try:
        restart()
        if not health():
            raise ReleaseError("Candidate failed its health checks.")
    except BaseException:
        if current is not None:
            link_release(base, "current", current)
            restart()
            if not health():
                raise ReleaseError("Previous pointer restored, but the previous release also failed health checks.")
        else:
            (base / "current").unlink()
            if stop is not None:
                stop()
        raise


def smoke():
    http = build_opener(ProxyHandler({}))
    origin = "http://127.0.0.1:18080"
    for _ in range(15):
        try:
            with http.open(origin + "/api/health", timeout=2) as health:
                if json.load(health) != {"status": "ok"}:
                    return False
            with http.open(origin + "/api/projects", timeout=2) as projects:
                if not isinstance(json.load(projects), list):
                    return False
            for path in ("/", "/admin/"):
                with http.open(origin + path, timeout=3) as page:
                    if page.status != 200 or "text/html" not in page.headers.get("Content-Type", ""):
                        return False
            return True
        except (OSError, ValueError):
            time.sleep(1)
    return False


def main():
    import fcntl

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=Path("/opt/kirameku"))
    parser.add_argument("--state", type=Path, default=Path("/var/lib/kirameku"))
    parser.add_argument("--service-user", default="kirameku")
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build")
    build.add_argument("--revision", default="HEAD")
    build.add_argument("--output-dir", type=Path, required=True)
    for operation in ("verify", "install"):
        commands.add_parser(operation).add_argument("artifact", type=Path)
    commands.add_parser("activate").add_argument("commit")
    commands.add_parser("rollback").add_argument("commit", nargs="?")
    args = parser.parse_args()
    base = args.base.resolve()
    try:
        if args.command == "build":
            print(build_release(args.revision, args.output_dir.resolve()))
        elif args.command == "verify":
            print(verify(args.artifact.absolute())["commit"])
        else:
            base.mkdir(parents=True, exist_ok=True)
            with (base / ".release.lock").open("a") as lock:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
                if args.command == "install":
                    print(install_release(args.artifact.absolute(), base, args.state.resolve(), args.service_user))
                else:
                    commit = args.commit
                    if commit is None:
                        previous = read_pointer(base, "previous")
                        if previous is None:
                            raise ReleaseError("No previous managed release exists.")
                        commit = previous.name
                    activate(base, commit, lambda: run("systemctl", "restart", *SERVICES), smoke,
                             lambda: run("systemctl", "stop", *SERVICES))
                    print(f"Active release: {commit}")
    except (ReleaseError, OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Release failed: {error}\n")


if __name__ == "__main__":
    main()
