#!/usr/bin/env python3
"""
나라장터 첨부 링크(공고 수집 시트 「첨부파일」 탭의 URL)를 내려받아 바로 텍스트로 읽는다.
파이썬 표준 라이브러리만 사용(+ pdf 는 pypdf 가 있으면 사용).

    python3 fetch_rfp.py <URL> [<URL> ...] [--out 폴더] [--max-chars N]

- 파일마다 "===== 파일명 (형식, 크기) =====" 머리줄 뒤에 본문을 출력한다.
  hwp/hwpx 는 read_hwp.py 와 같은 [s<구역>:p<문단>] 위치 표시가 붙는다.
- 내려받은 원본은 --out 폴더(기본 ./rfp_files)에 남는다.

종료 코드
  0  모두 읽음
  2  나라장터 접속 자체가 막힘(코드 실행 환경의 네트워크 허용 설정) → 사용자에게 파일 첨부를 요청
  1  일부 파일만 실패(형식 미지원·암호·배포용 등) → 실패한 파일만 첨부 요청
"""
import os
import re
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import read_hwp  # noqa: E402  같은 폴더

UA = "Mozilla/5.0 (rfp-reader; material-request skill)"


def filename_from(headers, url):
    cd = headers.get("Content-Disposition", "") or ""
    m = re.search(r"filename\*=UTF-8''([^;]+)", cd, re.I) or re.search(r'filename="?([^";]+)"?', cd, re.I)
    if m:
        name = urllib.parse.unquote(m.group(1).strip())
        try:  # 일부 서버는 UTF-8 바이트를 latin-1 로 보낸다
            name = name.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
        return os.path.basename(name)
    return os.path.basename(urllib.parse.urlparse(url).path) or "download.bin"


def download(url, out_dir):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
        name = filename_from(r.headers, url)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, name)
    with open(path, "wb") as f:
        f.write(data)
    return path, data


def kind_of(data, name):
    if data[:8] == b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1":
        return "hwp"
    if data[:2] == b"PK":
        return "hwpx" if name.lower().endswith(".hwpx") or b"hwpml" in data[:4000].lower() or b"Contents/section" in data else "zip"
    if data[:4] == b"%PDF":
        return "pdf"
    if data.lstrip()[:1] == b"<":
        return "html"  # 로그인·오류 페이지 등
    return "unknown"


def read_pdf(path):
    try:
        from pypdf import PdfReader  # 코드 실행 환경에 흔히 설치돼 있음
    except ImportError:
        raise ValueError("pdf 읽기 도구(pypdf)가 없습니다 — 이 pdf 는 채팅에 첨부해 주시면 Claude 가 직접 읽습니다")
    out = []
    for i, page in enumerate(PdfReader(path).pages, 1):
        t = (page.extract_text() or "").strip()
        if t:
            out.append("[page %d] %s" % (i, t))
    return out


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    args = sys.argv[1:]
    out_dir = "rfp_files"
    max_chars = 0
    if "--out" in args:
        i = args.index("--out"); out_dir = args[i + 1]; del args[i:i + 2]
    if "--max-chars" in args:
        i = args.index("--max-chars"); max_chars = int(args[i + 1]); del args[i:i + 2]
    urls = [a for a in args if a.startswith("http")]
    if not urls:
        print(__doc__)
        sys.exit(2)

    net_fail = 0
    other_fail = 0
    for url in urls:
        try:
            path, data = download(url, out_dir)
        except Exception as e:  # 접속 차단·DNS 실패·시간 초과
            net_fail += 1
            print("===== 내려받기 실패: %s =====\n%s\n" % (url, e))
            continue
        name = os.path.basename(path)
        kind = kind_of(data, name)
        print("===== %s (%s, %s KB) =====" % (name, kind, len(data) // 1024))
        try:
            if kind == "hwp":
                lines = ["[s%d:p%d] %s" % x for x in read_hwp.read_hwp(path)]
            elif kind == "hwpx":
                lines = ["[s%d:p%d] %s" % x for x in read_hwp.read_hwpx(path)]
            elif kind == "pdf":
                lines = read_pdf(path)
            elif kind == "html":
                raise ValueError("파일이 아니라 웹페이지가 왔습니다(링크 만료·로그인 필요 등) — 링크를 열어 파일을 첨부해 주세요")
            else:
                raise ValueError("읽을 수 없는 형식입니다(zip 등) — 압축을 풀어 hwp·hwpx·pdf 를 첨부해 주세요")
        except ValueError as e:
            other_fail += 1
            print("읽기 실패: %s\n" % e)
            continue
        total = 0
        for line in lines:
            if max_chars and total + len(line) > max_chars:
                print("... (이하 생략: --max-chars %d)" % max_chars)
                break
            print(line)
            total += len(line) + 1
        print()

    if net_fail == len(urls):
        print("※ 나라장터(www.g2b.go.kr) 접속이 막혀 있습니다. 코드 실행 환경의 네트워크 허용 설정을 확인하거나, 링크를 열어 파일을 채팅에 첨부해 주세요.")
        sys.exit(2)
    sys.exit(1 if (net_fail or other_fail) else 0)


if __name__ == "__main__":
    main()
