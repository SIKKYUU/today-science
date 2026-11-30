# ==== 아이폰 홈 화면 앱으로 푸시 알림 보내기 (Web Push) ====
# GitHub Actions에서만 쓴다. 비밀값은 환경변수(= GitHub Secrets)로만 받고, 화면이나 파일에 남기지 않는다.
#   VAPID_PRIVATE_KEY : VAPID 비공개 키 (PEM 글자 그대로, 또는 base64url 한 줄)
#   PUSH_SUBSCRIPTION : 아이폰 앱의 "알림 켜기"에서 복사한 구독 정보(JSON)
# 사용법:
#   python scripts/send_push.py issue 2026-11-30 weekday   ← 발행 알림 (N = 실제 발행된 기사 수)
#   python scripts/send_push.py test                       ← 시험 알림
# 알림이 실패해도 발행을 망치지 않도록, 문제가 생기면 경고만 남기고 정상 종료(0)한다.

# JSON을 읽고 만드는 기본 도구
import json
# 환경변수(Secrets)를 읽는 기본 도구
import os
# 실행할 때 붙인 값을 읽는 기본 도구
import sys
# 비공개 키를 잠깐 파일로 둘 때 쓰는 기본 도구 (끝나면 바로 지운다)
import tempfile
# 파일 위치를 다루는 기본 도구
from pathlib import Path

# 저장소 맨 위 폴더
ROOT = Path(__file__).resolve().parent.parent
# 알림 제목
TITLE = "🌅 오늘 과학"
# 알림을 보내는 쪽을 밝히는 주소 (Web Push 규칙상 필요. 개인 이메일 대신 사이트 주소를 쓴다)
SENDER = "https://sikkyuu.github.io/today-science/"
# 아이폰이 꺼져 있을 때 알림을 보관해 둘 시간(초) = 12시간
TTL = 12 * 60 * 60


# 경고를 Actions 화면(노란 경고)과 실행 요약에 남긴다. 비밀값은 절대 넣지 않는다.
def warn(message):
    print(f"::warning::{message}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as file:
            file.write(f"\n> ⚠️ 알림: {message}\n")


# 성공 기록을 실행 요약에 남긴다
def note(message):
    print(message)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as file:
            file.write(f"\n> 🔔 {message}\n")


# 알림 내용 만들기: (내용, 누르면 열 주소)
def build_message(args):
    if args[:1] == ["test"]:
        return "알림 시험이에요. 이 알림이 보이면 설정 끝! ✅", "./"
    if len(args) == 3 and args[0] == "issue":
        date, edition = args[1], args[2]
        data = json.loads((ROOT / "data" / f"news_{date}.json").read_text(encoding="utf-8"))
        articles = data if isinstance(data, list) else data.get("articles", [])
        count = len(articles)                                   # N = 실제 발행된 기사 수
        if edition == "weekend":
            body = f"이번 주 놓친 기록 {count}건이 도착했어요"
        else:
            body = f"새 관찰 기록 {count}건이 도착했어요"
        return body, f"./#{date}"                               # 누르면 그날 판이 열린다
    raise ValueError("사용법: send_push.py issue 날짜 판종류  또는  send_push.py test")


def main():
    body, url = build_message(sys.argv[1:])

    # 비밀값 읽기 (없으면 경고만 남기고 끝)
    private_key = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
    subscription_text = os.environ.get("PUSH_SUBSCRIPTION", "").strip()
    if not private_key or not subscription_text:
        missing = [name for name, value in (("VAPID_PRIVATE_KEY", private_key), ("PUSH_SUBSCRIPTION", subscription_text)) if not value]
        warn(f"GitHub Secrets에 {', '.join(missing)}가 없어서 알림을 보내지 않았어요.")
        return

    # 구독 정보 확인 (내용은 출력하지 않는다)
    try:
        subscription = json.loads(subscription_text)
        if not subscription.get("endpoint") or not subscription.get("keys", {}).get("p256dh") or not subscription.get("keys", {}).get("auth"):
            raise ValueError
    except (ValueError, AttributeError):
        warn("PUSH_SUBSCRIPTION이 올바른 구독 정보(JSON)가 아니에요. 앱에서 [복사]한 내용을 그대로 넣어주세요.")
        return

    # 알림 보내는 도구 (GitHub Actions에서 pip install pywebpush로 설치)
    try:
        from pywebpush import webpush, WebPushException
    except ImportError:
        warn("pywebpush가 설치돼 있지 않아서 알림을 보내지 않았어요.")
        return

    payload = json.dumps({"title": TITLE, "body": body, "url": url}, ensure_ascii=False)

    # PEM 모양 비공개 키는 잠깐 임시 파일로 넘긴다 (도구가 파일 경로를 가장 확실하게 읽는다). 끝나면 바로 지운다.
    key_file = None
    key_arg = private_key
    if "-----BEGIN" in private_key:
        key_file = tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False)
        key_file.write(private_key + "\n")
        key_file.close()
        key_arg = key_file.name

    try:
        webpush(
            subscription_info=subscription,
            data=payload,
            vapid_private_key=key_arg,
            vapid_claims={"sub": SENDER},
            ttl=TTL,
        )
        note(f"아이폰에 알림을 보냈어요: {TITLE} — {body}")
    except WebPushException as error:
        status = getattr(getattr(error, "response", None), "status_code", "?")
        if status in (404, 410):
            warn(f"알림 실패(응답 {status}): 아이폰의 구독이 만료됐어요. 앱에서 알림을 다시 켜고 PUSH_SUBSCRIPTION을 새로 넣어주세요.")
        elif status in (401, 403):
            warn(f"알림 실패(응답 {status}): 키가 맞지 않아요. 앱의 공개 키와 VAPID_PRIVATE_KEY가 한 쌍인지 확인해주세요.")
        else:
            warn(f"알림 실패(응답 {status}). 발행은 끝났어요.")
    except Exception as error:
        # 오류 내용에 비밀값이 섞일 수 있어 종류만 남긴다
        warn(f"알림 보내기 중 오류가 났어요({type(error).__name__}). 발행은 끝났어요.")
    finally:
        if key_file:
            os.unlink(key_file.name)


main()
