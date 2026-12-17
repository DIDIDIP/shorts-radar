"""GitHub Actions용: 채널들의 최신 쇼츠를 모아 data.json 으로 저장한다 (웹 배포판이 이 파일을 읽음)."""
import json
from pathlib import Path
import server

data = server.collect(force=True)
Path(__file__).with_name("data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
print(f"채널 {len(data['channels'])}개, 쇼츠 {len(data['videos'])}개 저장")
