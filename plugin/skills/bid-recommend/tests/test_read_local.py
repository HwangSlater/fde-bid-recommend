"""채팅에 올린 첨부 읽기: 형식을 보고 Skill C 사본 함수로 나눠 부른다."""
import io
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import read_local  # noqa: E402


def _hwpx(path: Path):
    sec = ('<?xml version="1.0" encoding="UTF-8"?><hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" '
           'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph"><hp:p><hp:run><hp:t>참가자격 대학</hp:t></hp:run></hp:p></hs:sec>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/hwp+zip")
        z.writestr("Contents/section0.xml", sec)


def test_hwpx는_위치와_함께_읽고_아닌_파일은_실패(tmp_path, capsys):
    good, bad = tmp_path / "제안요청서.hwpx", tmp_path / "메모.txt"
    _hwpx(good)
    bad.write_text("그냥 글", encoding="utf-8")
    assert read_local.main([str(good)]) == 0
    assert "참가자격 대학" in capsys.readouterr().out
    assert read_local.main([str(good), str(bad)]) == 1      # 일부만 읽음
    assert "읽기 실패" in capsys.readouterr().out
    assert read_local.main([str(bad)]) == 2                 # 하나도 못 읽음
    assert read_local.main([str(tmp_path / "없음.pdf")]) == 2
