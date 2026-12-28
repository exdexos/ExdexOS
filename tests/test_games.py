import os
from pathlib import Path
import subprocess


def test_games_retry(tmp_path):
    helper = Path(__file__).resolve().parents[1] / "packages/exdex-games/exdex-games"
    fake = tmp_path / "flatpak"
    fake.write_text("""#!/bin/bash
id=${!#}
case "$1 $2" in
    'remote-add --user') exit 0 ;;
    'info --user') test -f "$id" ;;
    'info --system') test -f "$id.system" ;;
    'install --user')
        echo "$id" >> attempts
        if [[ $id == com.heroicgameslauncher.hgl && ! -f retry ]]; then
            touch retry
            exit 1
        fi
        touch "$id" ;;
    *) exit 2 ;;
esac
""")
    fake.chmod(0o755)
    mimeapps = tmp_path / "mimeapps.list"
    original = b"[Default Applications]\napplication/x-msdownload=exdex-runner.desktop\n"
    mimeapps.write_bytes(original)
    attempts = tmp_path / "attempts"

    def run():
        attempts.write_text("")
        result = subprocess.run([helper], cwd=tmp_path, stdin=subprocess.DEVNULL, env={
            **os.environ, "HOME": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path),
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
        })
        return result.returncode, attempts.read_text().splitlines()

    code, ids = run()
    assert code != 0 and set(ids) == {
        "com.valvesoftware.Steam", "com.heroicgameslauncher.hgl",
        "io.github.Faugus.faugus-launcher", "net.lutris.Lutris"}
    assert run() == (0, ["com.heroicgameslauncher.hgl"])
    (tmp_path / "net.lutris.Lutris").rename(tmp_path / "net.lutris.Lutris.system")
    assert run() == (0, [])
    assert mimeapps.read_bytes() == original
