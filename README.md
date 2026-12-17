# 📡 쇼츠 레이더

이슈·정보 쇼츠 채널들의 최신 쇼츠를 한 화면에 모아 보는 웹.

- 웹: GitHub Pages (매시간 GitHub Actions가 유튜브 공식 RSS를 읽어 `data.json` 갱신)
- 로컬: `python server.py` → http://localhost:8765 (채널 추가·삭제 가능)
- 채널 목록: `channels.json` (고치면 자동으로 다시 수집)

정렬 기준
- 🔥 평소 대비 떡상: 영상 조회수 ÷ 그 채널 최근 쇼츠 15개 조회수의 중앙값
- ⚡ 시간당 조회수: 조회수 ÷ 올라온 뒤 지난 시간
