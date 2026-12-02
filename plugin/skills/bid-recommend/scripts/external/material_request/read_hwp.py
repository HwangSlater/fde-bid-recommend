#!/usr/bin/env python3
"""
HWP(5.x) / HWPX 텍스트 추출 — 파이썬 표준 라이브러리만 사용(외부 패키지 설치 불필요).

    python3 read_hwp.py <파일.hwp|파일.hwpx> [--max-chars N]

출력: 문단마다 한 줄, 앞에 [s<구역>:p<문단>] 위치 표시. 표는 칸을 " | " 로 이어 한 줄(hwpx).
위치 표시는 요청 리스트에 "근거: RFP s0:p123" 처럼 원문 위치를 남기는 데 쓴다.

지원하지 않는 경우(오류 메시지로 알림):
  - 암호가 걸린 문서, 배포용 문서(ViewText 암호화) — 한글에서 열어 hwpx/pdf 로 저장해 다시 첨부
  - HWP 3.x 이하 구형 포맷
"""
import struct
import sys
import zipfile
import zlib
import re
import xml.etree.ElementTree as ET


# ── OLE 복합 문서(CFB) 최소 리더 ─────────────────────────────
class CFB:
    FREESECT, ENDOFCHAIN = 0xFFFFFFFF, 0xFFFFFFFE

    def __init__(self, data: bytes):
        if data[:8] != b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1":
            raise ValueError("OLE 복합 문서가 아닙니다(HWP 5.x 아님)")
        self.d = data
        self.ss = 1 << struct.unpack_from("<H", data, 0x1E)[0]  # sector size
        self.mss = 1 << struct.unpack_from("<H", data, 0x20)[0]  # mini sector size
        n_fat = struct.unpack_from("<I", data, 0x2C)[0]
        dir_start = struct.unpack_from("<I", data, 0x30)[0]
        self.cutoff = struct.unpack_from("<I", data, 0x38)[0]
        minifat_start, n_minifat = struct.unpack_from("<II", data, 0x3C)
        difat_start, n_difat = struct.unpack_from("<II", data, 0x44)
        difat = list(struct.unpack_from("<109I", data, 0x4C))
        s = difat_start
        for _ in range(n_difat):
            if s in (self.FREESECT, self.ENDOFCHAIN):
                break
            sec = self._sector(s)
            vals = struct.unpack_from("<%dI" % (self.ss // 4), sec)
            difat.extend(vals[:-1])
            s = vals[-1]
        self.fat = []
        for s in difat[:n_fat]:
            self.fat.extend(struct.unpack_from("<%dI" % (self.ss // 4), self._sector(s)))
        dir_bytes = self._chain(dir_start)
        self.entries = []
        for i in range(0, len(dir_bytes), 128):
            e = dir_bytes[i:i + 128]
            nlen = struct.unpack_from("<H", e, 0x40)[0]
            name = e[:max(nlen - 2, 0)].decode("utf-16-le", "ignore")
            typ = e[0x42]
            left, right, child = struct.unpack_from("<iii", e, 0x44)
            start, size = struct.unpack_from("<II", e, 0x74)
            self.entries.append({"name": name, "type": typ, "left": left, "right": right, "child": child, "start": start, "size": size})
        root = self.entries[0]
        self.ministream = self._chain(root["start"])[: root["size"]] if root["start"] != self.ENDOFCHAIN else b""
        self.minifat = []
        if n_minifat:
            mf = self._chain(minifat_start)
            self.minifat = list(struct.unpack_from("<%dI" % (len(mf) // 4), mf))
        self.paths = {}
        self._walk(root["child"], "")

    def _sector(self, s):
        off = (s + 1) * self.ss
        return self.d[off: off + self.ss]

    def _chain(self, s):
        out, seen = [], set()
        while s not in (self.FREESECT, self.ENDOFCHAIN) and s < len(self.fat) and s not in seen:
            seen.add(s)
            out.append(self._sector(s))
            s = self.fat[s]
        return b"".join(out)

    def _mini_chain(self, s, size):
        out, seen = [], set()
        while s not in (self.FREESECT, self.ENDOFCHAIN) and s < len(self.minifat) and s not in seen:
            seen.add(s)
            out.append(self.ministream[s * self.mss: (s + 1) * self.mss])
            s = self.minifat[s]
        return b"".join(out)[:size]

    def _walk(self, idx, prefix):  # 디렉터리 레드블랙 트리 순회
        stack = [idx]
        while stack:
            i = stack.pop()
            if i < 0 or i >= len(self.entries):
                continue
            e = self.entries[i]
            path = prefix + e["name"]
            self.paths[path] = e
            stack.extend([e["left"], e["right"]])
            if e["type"] == 1:  # storage
                self._walk(e["child"], path + "/")

    def read(self, path):
        e = self.paths.get(path)
        if not e:
            return None
        if e["size"] < self.cutoff:
            return self._mini_chain(e["start"], e["size"])
        return self._chain(e["start"])[: e["size"]]


# ── HWP 5.x ───────────────────────────────────────────────
HWPTAG_PARA_TEXT = 67
# 컨트롤 문자: 1글자짜리(0,10,13,24~31), 나머지 1~31 은 8글자(16바이트) 차지
SINGLE = {0, 10, 13} | set(range(24, 32))


def para_text(buf: bytes) -> str:
    # 일반 글자는 UTF-16 코드 단위를 모아 한 번에 디코딩한다(서로게이트 쌍 = 한자 확장·기호 등을 올바르게 합치기 위해)
    out, units, i, n = [], bytearray(), 0, len(buf) // 2

    def flush():
        if units:
            out.append(units.decode("utf-16-le", "replace"))
            units.clear()

    while i < n:
        c = struct.unpack_from("<H", buf, i * 2)[0]
        if c < 32:
            flush()
            if c in SINGLE:
                if c == 10:
                    out.append("\n")
                i += 1
            else:
                if c == 9:
                    out.append("\t")
                i += 8
        else:
            units += buf[i * 2: i * 2 + 2]
            i += 1
    flush()
    return "".join(out).strip()


def read_hwp(path):
    data = open(path, "rb").read()
    cfb = CFB(data)
    header = cfb.read("FileHeader")
    if not header or not header.startswith(b"HWP Document File"):
        raise ValueError("HWP 5.x 파일 헤더가 없습니다(HWP 3.x 이하이거나 손상된 파일)")
    flags = struct.unpack_from("<I", header, 36)[0]
    compressed, encrypted, distribution = bool(flags & 1), bool(flags & 2), bool(flags & 4)
    if encrypted:
        raise ValueError("암호가 걸린 HWP 입니다. 한글에서 암호를 풀고 hwpx 나 pdf 로 저장해 다시 첨부해 주세요")
    if distribution:
        raise ValueError("배포용 HWP 입니다(본문 암호화). 한글에서 열어 hwpx 나 pdf 로 저장해 다시 첨부해 주세요")
    sections = sorted((p for p in cfb.paths if re.fullmatch(r"BodyText/Section\d+", p)), key=lambda p: int(p.rsplit("Section", 1)[1]))
    lines = []
    for p in sections:
        sec_no = int(p.rsplit("Section", 1)[1])
        raw = cfb.read(p)
        if compressed:
            raw = zlib.decompress(raw, -15)
        pos, pno = 0, 0
        while pos + 4 <= len(raw):
            h = struct.unpack_from("<I", raw, pos)[0]
            tag, size = h & 0x3FF, (h >> 20) & 0xFFF
            pos += 4
            if size == 0xFFF:
                size = struct.unpack_from("<I", raw, pos)[0]
                pos += 4
            if tag == HWPTAG_PARA_TEXT:
                t = para_text(raw[pos: pos + size])
                if t:
                    lines.append((sec_no, pno, t))
                pno += 1
            pos += size
    return lines


# ── HWPX ──────────────────────────────────────────────────
def local(tag):
    return tag.rsplit("}", 1)[-1]


def run_text(p):
    """문단(hp:p) 바로 아래 run/t 의 글자만(표 안 문단은 따로)"""
    parts = []
    for run in p:
        if local(run.tag) != "run":
            continue
        for t in run:
            if local(t.tag) == "t":
                parts.append("".join(t.itertext()))
    return "".join(parts).strip()


def walk_hwpx(el, out, sec_no, counter):
    for child in el:
        name = local(child.tag)
        if name == "p":
            t = run_text(child)
            if t:
                out.append((sec_no, counter[0], t))
            counter[0] += 1
            walk_hwpx(child, out, sec_no, counter)  # run 안의 표·글상자
        elif name == "tbl":
            for tr in (x for x in child if local(x.tag) == "tr"):
                cells = []
                for tc in (x for x in tr if local(x.tag) == "tc"):
                    texts = ["".join(t.itertext()) for t in tc.iter() if local(t.tag) == "t"]
                    cells.append(" ".join(s.strip() for s in texts if s.strip()))
                row = " | ".join(cells)
                if row.strip(" |"):
                    out.append((sec_no, counter[0], "[표] " + row))
                counter[0] += 1
        else:
            walk_hwpx(child, out, sec_no, counter)


def read_hwpx(path):
    z = zipfile.ZipFile(path)
    names = sorted((n for n in z.namelist() if re.fullmatch(r"Contents/section\d+\.xml", n)), key=lambda n: int(re.search(r"(\d+)", n.rsplit("/", 1)[1]).group(1)))
    if not names:
        raise ValueError("HWPX 본문(Contents/section*.xml)이 없습니다")
    lines = []
    for n in names:
        sec_no = int(re.search(r"(\d+)", n.rsplit("/", 1)[1]).group(1))
        root = ET.fromstring(z.read(n))
        walk_hwpx(root, lines, sec_no, [0])
    return lines


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # 터미널 인코딩과 무관하게 출력
    except Exception:
        pass
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    path = sys.argv[1]
    max_chars = int(sys.argv[sys.argv.index("--max-chars") + 1]) if "--max-chars" in sys.argv else 0
    with open(path, "rb") as f:
        sig = f.read(8)
    try:
        if sig.startswith(b"PK"):
            lines = read_hwpx(path)
        elif sig == b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1":
            lines = read_hwp(path)
        else:
            raise ValueError("hwp/hwpx 파일이 아닙니다(pdf 는 Claude 가 직접 읽습니다)")
    except ValueError as e:
        print("읽기 실패: " + str(e), file=sys.stderr)
        sys.exit(1)
    total = 0
    for sec, p, t in lines:
        line = "[s%d:p%d] %s" % (sec, p, t)
        if max_chars and total + len(line) > max_chars:
            print("... (이하 생략: --max-chars %d)" % max_chars)
            break
        print(line)
        total += len(line) + 1


if __name__ == "__main__":
    main()
