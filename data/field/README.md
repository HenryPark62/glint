# 2026-12-17 데이터 수정 사항

D13은 공식 선착순 1,000명 조건을 복원하고 HOLD를 유지했습니다. D15는 국내 대학 소속을 기본값으로 두는 최신 판정 기준에서 NOTIFY로 바꿨습니다. D12는 입력만으로 설명 가능한 근거로 줄였습니다. 12월 15일 종전 측정과 이번 결과를 같은 실행으로 간주하지 마세요. 전체 51건 검토안과 원문 대조표는 별도 폴더에 있습니다.

# GLINT | 박우진 님 인계용
2026-12-15 KST · 저장소 main efa6aa0c4b1ffb3abeb164fcfa339207b9dcd075 · 이슈 1
압축을 풀어 저장소의 data/field 아래에 둡니다. 운영 중인 예제 파일은 보존합니다.

- dev20.jsonl이 기본 개발 세트입니다. 사람 측정과 비교 실험은 이 세트에서 고릅니다.
- events.jsonl은 기본 D01~D20 + 추가 X01~X10으로 구성한 통합 재생용 30건입니다. 각 파일은 대응하는 .expected.jsonl과 함께 씁니다. 같은 행을 더해 세지 않습니다.
- 다른 폴더의 추가 20건은 X01~X20입니다. events와 함께 전체를 보려면 D20개와 X20개만 합칩니다. 평가용 비공개 활동은 이 중 어느 곳에도 없습니다.
- 프로필은 저장소 예제와 같습니다. at은 12월 15일 오전의 가상 수신 시각입니다. 게시 시각이나 현재 접수 상태를 뜻하지 않습니다. 초기 이력은 비어 있습니다. 12월 15일 마감 공고도 재생 시점에는 열려 있습니다.
- raw_text는 원제 또는 축약 제목, 표기 기관, 실제 자격 문구와 정규화한 마감·일정·장소입니다. 전문은 각 URL에서 확인합니다. 재게시 측정과 포스터·PDF 판독 성능 검증에는 이 정규화본만 사용하지 마세요.
- .expected.jsonl은 이 프로필에 대한 사전 기대 행동 초안입니다. 구체적인 학교, 거주, 나이, 팀 조건, 선착순 잔여 인원은 모르면 보류합니다. 일반 국민에게 열린 기회는 알림 후보로 봅니다. 알림은 최종 자격을 보장하지 않습니다.

```
python -m glint check-data data/field/events.jsonl
python -m glint --judge stub eval --events data/field/events.jsonl --expected data/field/events.expected.jsonl --profile data/field/profile.json --out dev-run.json
python -m glint --judge stub play --events data/field/dev20.jsonl --profile data/field/profile.json --db field-dev.db
```

화면 테스트에서는 GLINT_EVENTS와 GLINT_PROFILE을 두 입력 파일의 경로로 설정하고 별도 GLINT_SESSIONS 디렉터리를 지정한 다음 python -m glint --judge stub web 을 실행합니다. 정정과 문의 시연은 별도 폴더의 작은 파일을 한 번에 하나씩 사용합니다. 새 세션에서 시작합니다.
