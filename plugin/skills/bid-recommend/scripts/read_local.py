"""사용자가 채팅에 올린 첨부(hwp · hwpx · pdf)를 글자로 바꿔 출력한다.

python read_local.py <파일> [<파일> ...]
- 읽는 일은 Skill C 사본(scripts/external/material_request)의 함수를 그대로 쓴다. 사본은 고치지 않는다.
  (사본의 read_hwp.py 는 pdf 를 받지 않아서, 형식을 보고 나눠 부르는 일만 여기서 한다.)
- 글마다 원문 위치를 붙인다: hwp · hwpx 는 [s1:p351], pdf 는 [page 3].
- 종료 0: 모두 읽음 · 1: 일부 못 읽음(그 파일만 다시 올려 달라고 함) · 2: 하나도 못 읽음. 글자가 0줄인 파일(스캔본)도 못 읽음으로 센다.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "external" / "material_request"))
import fetch_rfp  # noqa: E402
import read_hwp  # noqa: E402


def lines_of(path: Path) -> list[str]:
    with open(path, "rb") as f:
        head = f.read(8192)
    kind = fetch_rfp.kind_of(head, path.name)
    if kind == "hwp":
        return ["[s%d:p%d] %s" % x for x in read_hwp.read_hwp(str(path))]
    if kind == "hwpx" or (kind == "zip" and path.suffix.lower() == ".hwpx"):
        return ["[s%d:p%d] %s" % x for x in read_hwp.read_hwpx(str(path))]
    if kind == "pdf":
        return fetch_rfp.read_pdf(str(path))
    raise ValueError("hwp · hwpx · pdf 가 아닙니다. 압축 파일이면 풀어서 올려 주세요")


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # 윈도 기본 출력(cp949)에서 깨지지 않게
    ok = 0
    for name in argv:
        path = Path(name)
        print(f"===== {path.name} =====")
        try:
            lines = [x for x in lines_of(path) if x.split("] ", 1)[-1].strip()]
            if not lines:   # 스캔본 pdf · 빈 파일: 글자를 하나도 못 뽑으면 읽은 것으로 치지 않는다(12/2 E2E)
                raise ValueError("글자를 뽑지 못함(스캔본이거나 빈 파일). Drive 커넥터의 글자 인식으로 읽거나 글자가 있는 파일을 받아 주세요")
            print("\n".join(lines))
            ok += 1
        except Exception as e:  # noqa: BLE001 — 파일 하나가 깨져도 나머지는 읽음
            print(f"읽기 실패: {e}")
        print()
    return 0 if ok == len(argv) else (1 if ok else 2)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
