# GLINT ✦

넘치는 공고 속, 내 기회만 반짝.

![맞는 공고 3건만 색깔 포스터로 켜지고, 넘긴 공고 8건은 꺼진 채 아래에 남는 GLINT 첫 화면](docs/screenshot.png)

대학생·대학원생에게 쏟아지는 해커톤·공모전 공고를 대신 읽고, **알릴 것만 알리고(알림), 자격이 불분명하면 문의 초안을 준비하고(보류), 나머지는 이유를 남기고 조용히 넘기는(침묵)** 개인 비서입니다.

**바로 보기: https://glint-8l41.onrender.com** (한동안 접속이 없었다면 처음 열릴 때 1분쯤 걸립니다)

> 현재 상태(2026-12-13): 장부 · 이벤트 재생 · 사전 차단 · 근거 검증 · 화면까지 동작합니다. 판단은 통합 확인용 **임시 규칙 판정기(stub)** 가 맡고 있으며, Deep Agents 판정 에이전트로 교체할 예정입니다.

## 실행 방법

Python 3.11 이상이 필요합니다. 아래는 Windows PowerShell 기준입니다.

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m glint web
```

브라우저에서 http://localhost:8000 을 엽니다. API 키 없이 실행됩니다. macOS·Linux 에서는 `python3.11 -m venv .venv` 로 만들고 `.venv\Scripts\python` 대신 `.venv/bin/python` 을 쓰세요.

### 3분 둘러보기

1. 첫 화면에는 한 주 동안 온 공고 12건을 처리한 결과가 걸려 있습니다. 지원할 만하거나 확인이 필요한 공고만 **색깔 포스터로 켜지고**, 나머지는 아래에 **꺼진 채** 이유와 함께 남습니다.
2. 「예비 창업가 실전 프로그램」 포스터를 누르면 공고 원문이 열리고, 판단에 쓴 문장에 형광펜이 칠해져 있습니다. 「재학생 대상」인데 활동 기간이 졸업 이후라 보류한 공고입니다.
3. **메일 초안 보기 → 발송 승인**을 누른 뒤 아래쪽 **주최 측 회신 받기**를 누르면, 같은 포스터가 **지원 자격이 확인됐습니다**로 바뀌고 준비 목록이 생깁니다.
4. **처음부터 다시 보기 → 다음 공고 받기**를 누르면 공고가 하나씩 도착합니다. 세 번째 공고까지 받은 뒤 **내 프로필**에서 졸업 예정 시기를 2027년 8월로 바꾸면 보류였던 공고가 알림으로 바뀝니다.

### 명령줄

```powershell
.venv\Scripts\python -m glint scenarios     # 시연 시나리오 1-8 을 처음부터 실행해 통과 여부 확인
.venv\Scripts\python -m glint eval          # 기대 결과와 비교: 전체 일치 · 오알림 · 누락 건수
.venv\Scripts\python -m glint check-data data\events.sample.jsonl   # 공고 데이터 점검
.venv\Scripts\python -m pytest              # 자동 테스트
```

## 처리 흐름

```
이벤트(예제 재생 / 수신함)
  → 장부 저장      원문을 버전과 함께 보관하고 문장마다 위치(span_id)를 붙임
  → 사전 차단      바뀐 내용 없는 중복, 제외한 공고, 추천을 끈 유형 → LLM 호출 없이 침묵
  → 판정기         읽기 전용 도구로 원문·프로필·이력·FAQ·회신을 확인하고 판단과 근거를 제안
  → 근거 검증      인용한 문장이 해당 버전 원문에 실제로 있는지 대조. 실패하면 사유를 알려 주고 한 번 더 시도
  → 결과 확정      알림 / 보류 / 침묵을 장부에 기록하고 화면에 표시. 끝내 검증하지 못하면 「확인 불가」
  → 사용자 행동    승인 · 보내지 않기 · 제외 · 유형 끄기 → 장부에 기록하고 이후 판단에 반영
```

| 경로 | 내용 |
|---|---|
| `web/` | 화면(포스터 벽 · 공고 상세 · 침묵 기록 · 프로필). 빌드 과정 없는 HTML·CSS·JavaScript |
| `glint/web.py` | 화면용 서버. 접속자마다 장부를 따로 둠 |
| `glint/ledger.py` | 장부(SQLite)와 판정기용 읽기 전용 도구 |
| `glint/replay.py` | 이벤트 재생기와 시연 시계 |
| `glint/dedup.py`, `normalize.py` | 활동 단위 중복 판별, 주요 변경 감지, 날짜·자격 문장 추출 |
| `glint/pipeline.py`, `verify.py` | 처리 흐름, 서버 근거 검증 |
| `glint/judge/` | 판정기 연결부와 임시 판정기 |
| `data/` | 예제 공고 14건과 프로필. **모두 지어낸 공고**이며 실제 기관과 관계없습니다 |
| `docs/` | 팀 내부 연동 규격 |

화면의 장부는 접속자별로 `var/sessions/` 에, `play` 명령의 장부는 `var/ledger.db` 에 생깁니다. 다른 데이터로 실행하려면 환경 변수 `GLINT_EVENTS`, `GLINT_PROFILE` 에 경로를 지정하세요.

## 웹 배포

`render.yaml` 에 [Render](https://render.com) 설정이 들어 있습니다. Render 에서 **New → Blueprint** 로 이 저장소를 고르면 그대로 배포되고, 이후 `main` 에 올릴 때마다 다시 배포됩니다. 무료 요금제는 15분 동안 접속이 없으면 서버가 쉬므로 첫 접속에 1분쯤 걸리고, 그때 접속자별 장부는 지워집니다.

## 알려진 한계

- 메일 발송과 주최 측 회신은 시뮬레이션입니다. 지원서는 자동으로 제출하지 않습니다.
- 실시간 수집은 하지 않습니다. 예제 이벤트를 재생하거나 원문을 직접 붙여 넣습니다.
- 임시 판정기는 키워드 규칙이라 예제 수준의 문장만 판단합니다. 이 판정기로 낸 일치 건수는 성능 지표가 아닙니다.
- 중복 판별은 활동명 표기가 크게 다르면(예: 한글명과 영문명) 같은 활동으로 묶지 못하고 따로 보여 줍니다.
- 이미지 포스터와 PDF 는 아직 읽지 못합니다.

## 사용한 글꼴

[Pretendard](https://github.com/orioncactus/pretendard), [Gasoek One](https://github.com/JAMO-TYPEFACE/Gasoek), [Black Han Sans](https://github.com/zesstype/Black-Han-Sans), [Bagel Fat One](https://github.com/JAMO-TYPEFACE/BagelFat). 모두 SIL Open Font License 1.1 이며 전문은 `web/fonts/` 에 있습니다.
