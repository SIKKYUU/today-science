# ==== 발행 전 검사 ====
# GitHub Actions에서 Claude가 만든 뉴스 파일을 커밋하기 전에 검사하고, 숫자 계산을 바로잡는다.
# 사용법: python scripts/check_news.py 날짜 모드 판종류
#   예:   python scripts/check_news.py 2026-11-27 publish weekday
#         python scripts/check_news.py 2026-11-27 test weekday

# JSON 파일을 읽고 쓰는 파이썬 기본 도구
import json
# 본문 속 "연관된 지난 기사" 링크 표시를 찾는 기본 도구
import re
# 실행할 때 붙인 값(날짜, 모드)을 읽는 기본 도구
import sys
# 파일 위치를 다루는 기본 도구
from pathlib import Path

# 저장소 맨 위 폴더 (이 파일이 있는 scripts 폴더의 한 칸 위)
ROOT = Path(__file__).resolve().parent.parent
# 기사마다 꼭 있어야 하는 항목들 (CLAUDE.md "저장 형식")
REQUIRED = ["type", "title", "field", "lead", "sections", "notes", "one_line", "image",
            "emoji", "read_minutes", "source_site", "original_title", "link", "sources"]
# 쓸 수 있는 분야 이름
FIELDS = {"물리·우주", "생명·의학", "기술·AI", "환경·기후"}
# 국내 기사로 세는 매체 (기사로 고를 수 있는 곳)
DOMESTIC = {"사이언스타임즈", "경향신문", "동아일보", "조선비즈"}

# 본문 속 지난 기사 링크 표시: [[링크 문구|기사 id]]  예: [[지난주 블랙홀 소식|2026-11-25-1]]
RELATED = re.compile(r"\[\[([^\[\]|]+)\|(\d{4}-\d{2}-\d{2}-\d+)\]\]")
# 기사 하나에 넣을 수 있는 지난 기사 링크 수
RELATED_LIMIT = 3

# 문제를 모아두는 목록 (하나라도 있으면 실패)
problems = []


# 지정한 날짜보다 앞선 모든 news 파일의 기사 id를 모은다 (링크가 가리킬 수 있는 "지난 기사")
def past_article_ids(before_date):
    ids = set()
    for news_path in (ROOT / "data").glob("news_*.json"):
        found = re.fullmatch(r"news_(\d{4}-\d{2}-\d{2})\.json", news_path.name)
        if not found or found.group(1) >= before_date:
            continue
        loaded = json.loads(news_path.read_text(encoding="utf-8"))
        items = loaded if isinstance(loaded, list) else loaded.get("articles", [])
        for position, item in enumerate(items, start=1):
            ids.add(item.get("id") or f"{found.group(1)}-{position}")
    return ids


# 링크 표시를 빼고 문구만 남긴 글 (글자 수를 셀 때 쓴다)
def plain(text):
    return RELATED.sub(lambda m: m.group(1), text)


# 문제를 기록하는 도우미
def fail(message):
    problems.append(message)


# 실행할 때 붙인 값 읽기
date, mode, edition = sys.argv[1], sys.argv[2], sys.argv[3]

if mode == "test":
    # ==== 시험 모드: 제목 목록 파일만 있으면 된다 ====
    test_file = ROOT / "review" / f"test-{date}.md"
    if not test_file.exists() or not test_file.read_text(encoding="utf-8").strip():
        fail(f"{test_file.name} 파일이 없거나 비어 있어요")
else:
    # ==== 발행 모드 ====
    news_file = ROOT / "data" / f"news_{date}.json"
    review_file = ROOT / "review" / f"{date}.md"
    index_file = ROOT / "data" / "index.json"

    # 1) 뉴스 파일 검사
    if not news_file.exists():
        fail(f"{news_file.name} 파일이 없어요")
    else:
        data = json.loads(news_file.read_text(encoding="utf-8"))
        # 형식: { "articles": [기사 10개], "more": [더 볼거리 6개] }
        news = data.get("articles") if isinstance(data, dict) else None
        if not isinstance(news, list) or not news:
            fail('뉴스 파일 형식이 { "articles": [...], "more": [...] } 가 아니거나 기사가 비어 있어요')
        else:
            # 더 볼거리 검사: 항목마다 site, title, link(http 주소)가 있어야 한다
            more = data.get("more", [])
            if not isinstance(more, list):
                fail('"more"가 목록 형식이 아니에요')
                more = []
            for number, item in enumerate(more, start=1):
                if not isinstance(item, dict) or not all(item.get(key) for key in ("site", "title", "link")):
                    fail(f"더 볼거리 {number}번에 site/title/link가 빠졌어요")
                elif not str(item["link"]).startswith(("http://", "https://")):
                    fail(f"더 볼거리 {number}번 링크가 http 주소가 아니에요")
            sites = [item.get("site") for item in more if isinstance(item, dict)]
            too_many = sorted({site for site in sites if sites.count(site) > 3})
            if len(more) != 6 or too_many:
                # 후보가 모자랄 수 있으니 발행은 한다. 기록만 남긴다.
                print(f"⚠ 더 볼거리는 6개(한 사이트 최대 3개)여야 해요: {len(more)}개, 사이트 {sites}")
            data["more"] = more
            if len(news) != 10:
                # 10개가 아니어도 발행은 한다 (본문을 못 읽어 줄었을 수 있음). 기록만 남긴다.
                print(f"⚠ 기사 수가 10개가 아니라 {len(news)}개예요")
            # 링크가 가리킬 수 있는 지난 기사 id들
            past_ids = past_article_ids(date)
            # 기사마다 바뀌지 않는 id를 붙인다 (날짜-순번, 맨 앞 항목으로)
            news = [{**{"id": f"{date}-{number}"}, **{k: v for k, v in article.items() if k != "id"}}
                    for number, article in enumerate(news, start=1)]
            data["articles"] = news
            for number, article in enumerate(news, start=1):
                missing = [key for key in REQUIRED if key not in article]
                if missing:
                    fail(f"{number}번 기사에 항목이 빠졌어요: {missing}")
                    continue
                if article["field"] not in FIELDS:
                    fail(f"{number}번 기사 분야가 이상해요: {article['field']}")
                # 기사 링크는 원문 주소여야 한다 (구글 뉴스 주소면 원문을 못 읽은 것)
                if "news.google.com" in str(article["link"]) or not str(article["link"]).startswith("http"):
                    fail(f"{number}번 기사 링크가 원문 주소가 아니에요: {article['link']}")
                # 지난 기사 링크 검사: 도입부·본문에만, 기사당 3개 이하, 가리키는 기사가 실제로 있어야 한다
                texts = [article["lead"]] + [s.get("body", "") for s in article["sections"]]
                links = [m for text in texts for m in RELATED.finditer(text)]
                if len(links) > RELATED_LIMIT:
                    fail(f"{number}번 기사에 지난 기사 링크가 {len(links)}개예요 (최대 {RELATED_LIMIT}개)")
                for m in links:
                    if m.group(2) not in past_ids:
                        fail(f"{number}번 기사 링크가 없는 기사를 가리켜요: {m.group(0)}")
                # 형식이 깨진 링크 표시([[ 나 ]]만 남은 것)가 있으면 화면에 그대로 보이므로 막는다
                for text in texts:
                    leftover = RELATED.sub("", text)
                    if "[[" in leftover or "]]" in leftover:
                        fail(f"{number}번 기사에 형식이 틀린 링크 표시가 있어요: {text[:60]}…")
                # 제목·한 줄 요약에는 링크를 넣지 않는다
                for key in ("title", "one_line"):
                    if "[[" in str(article[key]):
                        fail(f"{number}번 기사 {key}에 링크 표시가 들어 있어요")
                # 읽는 시간을 규칙대로 다시 계산한다 (도입부 + 본문 글자 수 ÷ 500, 반올림, 최소 1. 링크 표시는 문구만 셈)
                chars = len(plain(article["lead"])) + sum(len(plain(s.get("body", ""))) for s in article["sections"])
                article["read_minutes"] = max(1, int(chars / 500 + 0.5))
            # 국내 기사 수 (가능하면 4개 이상. 모자라도 발행은 하고 기록만 남긴다)
            domestic = sum(a.get("source_site") in DOMESTIC for a in news)
            if domestic < 4:
                print(f"⚠ 국내 기사가 {domestic}개예요 (목표 4개 이상)")
            # 다시 계산한 읽는 시간을 저장한다
            news_file.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 2) 검수 메모 검사
    if not review_file.exists() or not review_file.read_text(encoding="utf-8").strip():
        fail(f"review/{review_file.name} 파일이 없거나 비어 있어요")

    # 3) 목차(index.json)에 그 날짜가 맞는 판 종류로 들어 있게 맞춘다
    index = json.loads(index_file.read_text(encoding="utf-8"))
    issues = [issue for issue in index.get("issues", []) if issue.get("date") != date]
    issues.append({"date": date, "edition": edition})
    issues.sort(key=lambda issue: issue["date"])
    index_file.write_text(json.dumps({"issues": issues}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# ==== 결과 ====
if problems:
    print("❌ 검사 실패 — 발행하지 않아요")
    for problem in problems:
        print("  -", problem)
    sys.exit(1)
print("✅ 검사 통과")
