"""질문하기 탭에서 실제로 쓰는 스프레드만 골라 output/spreads_active.json 을 만든다.

- output/spreads.json 은 원본 추출 데이터(28항목)로 그대로 둔다.
- 여기서 널리 쓰이는 스프레드만 고르고, 선택용 한 줄 설명(when_to_use)을 붙인다.
- 호스슈·관계 3카드는 원본에 없어서 새로 정의한다.
실행: python3 scripts/build_active_spreads.py
"""
import json
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent.parent / "output"

# (원본 이름 일부, 선택용 한 줄 설명)
KEEP = [
    ("3 카드 스프레드", "과거·현재·미래의 흐름을 간단히 볼 때. 가장 기본이고 범용적인 스프레드"),
    ("기초 3카드 스프레드", "앞으로의 방향과 조언이 필요할 때. 지금 잘 되는 것, 안 되는 것, 배워야 할 것을 본다"),
    ("교차 3카드 스프레드", "갈등·장애물·막힌 상황의 원인과 극복 방법을 알고 싶을 때"),
    ("켈트 십자가 타로 스프레드", "복잡하고 중요한 문제를 10장으로 깊이 있게 종합해서 볼 때"),
]

NEW = [
    {
        "id": "relationship3",
        "name": "관계 3카드 스프레드",
        "card_count": 3,
        "positions": [
            {"position": 1, "label": "나의 마음", "meaning": "내담자는 이 관계에서 어떤 마음과 상태인가?"},
            {"position": 2, "label": "상대의 마음", "meaning": "상대는 이 관계에서 어떤 마음과 상태인가?"},
            {"position": 3, "label": "관계의 흐름", "meaning": "두 사람의 관계는 어떻게 흘러가고 있는가?"},
        ],
        "when_to_use": "연애·부부·친구·직장 등 사람과의 관계에서 나와 상대의 마음, 관계의 흐름을 볼 때",
        "how_to_read": "1번과 2번을 비교한 뒤 3번으로 두 사람의 흐름을 읽는다",
    },
    {
        "id": "horseshoe7",
        "name": "호스슈 7카드 스프레드",
        "card_count": 7,
        "layout": "horseshoe",
        "positions": [
            {"position": 1, "label": "과거의 영향", "meaning": "현재 상황에 영향을 준 지난 일은 무엇인가?"},
            {"position": 2, "label": "현재 상황", "meaning": "지금 내담자는 어떤 상황에 있는가?"},
            {"position": 3, "label": "가까운 미래", "meaning": "가까운 시일 안에 다가올 흐름은 무엇인가?"},
            {"position": 4, "label": "나의 태도", "meaning": "내담자는 이 상황을 어떻게 바라보고 대하고 있는가?"},
            {"position": 5, "label": "주변의 영향", "meaning": "주변 사람과 환경은 어떤 영향을 주는가?"},
            {"position": 6, "label": "장애물", "meaning": "앞으로 나아가는 데 가로막는 것은 무엇인가?"},
            {"position": 7, "label": "가능성이 높은 결과", "meaning": "지금의 흐름이 이어질 때 도달할 가능성이 높은 결과는 무엇인가?"},
        ],
        "when_to_use": "일·진로·이직·시험·목표 등 계획의 전망과 결과를 상황·장애물·결과까지 종합해서 볼 때",
        "how_to_read": "과거에서 현재, 가까운 미래로 이어지는 흐름을 읽고, 태도·주변 영향·장애물을 거쳐 결과로 마무리한다",
    },
]


def main():
    source = json.loads((OUTPUT / "spreads.json").read_text(encoding="utf-8"))
    active = []
    for name_part, when in KEEP:
        matches = [s for s in source if s.get("card_count") and s.get("positions") and name_part in s.get("name", "")]
        # 같은 이름 조각이 여럿이면 가장 짧은 이름(정확히 일치하는 쪽)을 쓴다
        spread = dict(min(matches, key=lambda s: len(s["name"])))
        spread["when_to_use"] = when
        active.append(spread)
    active.extend(NEW)
    # 풀이 순서: 3장 계열 → 관계 → 호스슈 → 켈트 십자가
    order = ["3 카드 스프레드", "기초 3카드 스프레드", "교차 3카드 스프레드", "관계 3카드 스프레드",
             "호스슈 7카드 스프레드", "켈트 십자가 타로 스프레드"]
    active.sort(key=lambda s: next(i for i, n in enumerate(order) if n in s["name"]))
    (OUTPUT / "spreads_active.json").write_text(json.dumps(active, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for s in active:
        print(s["card_count"], s["name"])


if __name__ == "__main__":
    main()
