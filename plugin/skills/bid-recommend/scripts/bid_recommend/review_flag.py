"""대표 확인 필요(더함). 승산이 불확실한 공고만 대표에게 Go/No-go를 묻기 위한 표시.

인터뷰 2: 승산이 분명한 사업은 대표에게 묻지 않고 진행하고, 해 온 영역과 처음 하는 영역이 섞인 사업만 판단을 구한다.
조건마다 설정 ceo_review_rules로 켜고 끈다. 회사 값을 몰라서 생긴 CHECK(H-01 등)는 자료 문제라 넣지 않는다.
"""
from __future__ import annotations

from .common import CHECK, to_num


def reasons(scores, verdicts, quant_res, quant_alert: bool, settings: dict) -> list[str]:
    rules = settings["ceo_review_rules"]
    s = {x.item_id: x for x in scores}
    v = {x.item_id: x for x in verdicts}
    out = []
    if rules.get("s1_low") and s["S-1"].level == "하":
        out.append("해 본 적 없는 영역(같은 유형 실적 없음, 비슷한 실적만 있는 경우 포함)")
    # 자료가 없어서 생긴 CHECK는 넣지 않는다. 인접 실적까지 끌어와야 채우는 경우만
    if rules.get("h08_check") and v.get("H-08") and v["H-08"].result == CHECK and v["H-08"].kind == "near":
        out.append("비슷한 실적까지 넣어야 실적 요건을 채움")
    if rules.get("quant_loss") and quant_alert:
        # 인터뷰 2: 정량에서 잃으면 「가격을 깎아서라도 들어갈지」는 대표가 정한다 → 가격 배점을 같이 보여 준다
        out.append(f"정량 감점 예상 {quant_res.loss:g}점 · {price_text(quant_res.price_weight)}")
    if rules.get("s3_low") and s["S-3"].level == "하":
        out.append(f"{settings['size_bands_krw']['low_from'] / 100_000_000:g}억 이상, 대형사와 경쟁")
    return out


def price_text(weight) -> str:
    """대표 카드에 붙일 가격 문구. 가격 배점을 모르면 그렇다고 적는다."""
    w = to_num(weight)
    if w is None:
        return "가격 배점 미확인, 가격을 낮춰 메울지 대표 판단"
    return f"가격 배점 {w:g}점, 가격을 낮춰 메울지 대표 판단"


def needs_ceo(reason_list: list[str], settings: dict) -> bool:
    """대표 Go/No-go 카드를 보낼지. 범위가 all이면 모든 공고에 보낸다(최종 정리 원래 방식)."""
    return settings["ceo_review_scope"] == "all" or bool(reason_list)
