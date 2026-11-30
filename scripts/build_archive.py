# ==== 지난 기사 목록 만들기 ====
# 모든 data/news_날짜.json에서 날짜, id, 제목, 한 줄 요약, 분야만 모아 data/archive_index.json을 만든다.
# Claude는 "연관된 지난 기사" 링크를 고를 때 기사 전문 대신 이 목록만 읽는다 (사용량을 줄이려고).
# 사용법: python scripts/build_archive.py

# JSON 파일을 읽고 쓰는 파이썬 기본 도구
import json
# 파일 이름에서 날짜를 꺼낼 때 쓰는 기본 도구
import re
# 파일 위치를 다루는 기본 도구
from pathlib import Path

# 저장소 맨 위 폴더 (이 파일이 있는 scripts 폴더의 한 칸 위)
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

# 목록에 담을 기사들
archive = []
# news 파일을 날짜순으로 하나씩 읽는다
for news_file in sorted(DATA_DIR.glob("news_*.json")):
    match = re.fullmatch(r"news_(\d{4}-\d{2}-\d{2})\.json", news_file.name)
    if not match:
        continue
    date = match.group(1)
    data = json.loads(news_file.read_text(encoding="utf-8"))
    # 예전 파일은 기사 목록만, 새 파일은 { "articles": [...], "more": [...] }
    articles = data if isinstance(data, list) else data.get("articles", [])
    for number, article in enumerate(articles, start=1):
        archive.append({
            "date": date,                                         # 발행 날짜
            "id": article.get("id") or f"{date}-{number}",        # 바뀌지 않는 기사 id (없으면 날짜-순번)
            "title": article.get("title", ""),                    # 제목
            "one_line": article.get("one_line", ""),              # 한 줄 요약
            "field": article.get("field", ""),                    # 분야
        })

# 최신 날짜가 위로 오게 정렬한다 (같은 날은 순번대로)
archive.sort(key=lambda item: (item["date"], -int(item["id"].rsplit("-", 1)[1])), reverse=True)
# 저장한다
output = DATA_DIR / "archive_index.json"
output.write_text(json.dumps(archive, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"지난 기사 목록 저장: {output.relative_to(ROOT)} ({len(archive)}개)")
