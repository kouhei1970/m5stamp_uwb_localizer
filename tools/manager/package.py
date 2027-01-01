#!/usr/bin/env python3
"""Build firmware and collect the images.
ファームをビルドしてイメージを作る。

  python3 tools/manager/package.py [anchor-stamps3mini] [tag-stamps3mini] [tag-stampfly]
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
REPO = os.path.dirname(os.path.dirname(HERE))

import images  # noqa: E402

BUILD_DIRS = {"anchor-stamps3mini": ("anchor", "build_stamps3mini"),
              "tag-stamps3mini": ("tag", "build_stamps3mini"),
              "tag-stampfly": ("tag", "build_manager_stampfly")}
STAMPFLY_DEFAULTS = "CONFIG_UWB_TAG_BOARD_STAMPFLY=y\nCONFIG_UWB_TAG_METHOD_DS=y\n"
# Fixed script; all arguments are positional / 引数はすべて位置引数で渡す
WRAPPER = '. "$1" >/dev/null || exit 1; shift; exec "$@"'


class PackageError(Exception):
    pass


def board_from_sdkconfig(text, role):
    """Decide the board from CONFIG_UWB_*_BOARD_*=y, not from names."""
    lines = set(text.splitlines())
    prefix = "CONFIG_UWB_%s_BOARD_" % role.upper()
    chosen = [l[len(prefix):-2] for l in lines if l.startswith(prefix) and l.endswith("=y")]
    if 'CONFIG_IDF_TARGET="esp32s3"' not in lines:
        raise PackageError("esp32s3 向けのビルドではありません")
    if "CONFIG_UWB_%s_METHOD_DS=y" % role.upper() not in lines:
        raise PackageError("測距方式が DS-TWR ではありません")
    board = {"STAMPFLY": "stampfly", "STAMPS3MINI": "stamps3mini"}.get(
        chosen[0] if len(chosen) == 1 else None)
    if not board:
        raise PackageError("基板の設定が対象外です")
    return board


def collect(build_dir, variant, images_dir, git="unknown", dirty=False):
    """Check a build directory and place the images atomically."""
    role, board, project = images.VARIANTS[variant]
    try:
        with open(os.path.join(build_dir, "sdkconfig"), encoding="utf-8") as f:
            built = board_from_sdkconfig(f.read(), role)
        with open(os.path.join(build_dir, "flasher_args.json"), encoding="utf-8") as f:
            flash_files = {int(k, 0): v for k, v in json.load(f)["flash_files"].items()}
        if built != board:
            raise PackageError("ビルドした基板（%s）が %s と合いません" % (built, variant))
        if sorted(flash_files) != sorted(images.REGIONS):
            raise PackageError("書き込み位置が想定の 3 つと違います")
        names = {0x0: "bootloader.bin", 0x8000: "partition-table.bin",
                 0x10000: project + ".bin"}
        files = {}
        for offset, rel in flash_files.items():
            if os.path.basename(rel) != names[offset]:
                raise PackageError("ビルド結果のファイル名が想定と違います")
            with open(os.path.join(build_dir, rel), "rb") as f:
                files[offset] = (names[offset], f.read())
    except (OSError, ValueError, KeyError) as e:
        raise PackageError("ビルド結果を読めません: %s" % e)
    desc = images.app_descriptor(files[0x10000][1])
    if not desc:
        raise PackageError("app の記述子がありません")

    os.makedirs(images_dir, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix=".tmp-", dir=images_dir)
    try:
        staged = os.path.join(tmp, variant)
        images.write_image_dir(staged, variant, files, desc["version"], git=git,
                               dirty=dirty, built_at=time.strftime("%Y-%m-%dT%H:%M:%S%z"))
        images.load(tmp, variant)  # same checks as at load time
        final = os.path.join(images_dir, variant)
        if os.path.exists(final):
            os.rename(final, os.path.join(tmp, "old"))
        os.rename(staged, final)
    except images.ImageError as e:
        raise PackageError(str(e))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return final


def idf_command(argv):
    if shutil.which("idf.py") and os.environ.get("IDF_PATH"):
        return argv
    export = os.path.expanduser("~/esp/esp-idf/export.sh")
    if not os.path.exists(export):
        raise PackageError("ESP-IDF が見つかりません: %s" % export)
    return ["bash", "-c", WRAPPER, "bash", export] + argv


def build(variant, repo=REPO):
    app, name = BUILD_DIRS[variant]
    build_dir = os.path.join(repo, "firmware", app, name)
    env = dict(os.environ)
    for k in ("BUILD_DIR", "EXTRA_DEFAULTS", "SDKCONFIG", "SDKCONFIG_DEFAULTS"):
        env.pop(k, None)
    if images.VARIANTS[variant][1] == "stamps3mini":
        argv = [os.path.join(repo, "tools", "build_stamps3mini.sh"), app, "build"]
    else:
        os.makedirs(build_dir, exist_ok=True)
        defaults = os.path.join(build_dir, "manager.defaults")
        with open(defaults, "w", encoding="utf-8") as f:
            f.write(STAMPFLY_DEFAULTS)
        argv = ["idf.py", "-C", os.path.join(repo, "firmware", app), "-B", build_dir,
                "-D", "SDKCONFIG=" + os.path.join(build_dir, "sdkconfig"),
                "-D", "IDF_TARGET=esp32s3",
                "-D", "SDKCONFIG_DEFAULTS=sdkconfig.defaults;" + defaults, "build"]
    if subprocess.call(idf_command(argv), cwd=repo, env=env) != 0:
        raise PackageError("%s のビルドに失敗しました" % variant)
    return build_dir


def git_info(repo=REPO):
    def run(*args):
        return subprocess.run(["git", "-C", repo] + list(args), capture_output=True,
                              text=True).stdout.strip()
    return run("rev-parse", "--short", "HEAD") or "unknown", bool(run("status", "--porcelain"))


def main(argv=None):
    variants = (sys.argv[1:] if argv is None else argv) or list(BUILD_DIRS)
    if any(v not in BUILD_DIRS for v in variants):
        sys.exit("使い方: package.py [%s]" % "] [".join(BUILD_DIRS))
    try:
        for v in variants:
            build_dir = build(v)
            git, dirty = git_info()
            print("%s を作りました: %s" % (v, collect(build_dir, v, os.path.join(HERE, "images"),
                                                    git, dirty)), flush=True)
    except PackageError as e:
        sys.exit("エラー: %s" % e)


if __name__ == "__main__":
    main()
