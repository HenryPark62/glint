<div align="center">

<h1><img src="docs/wordmark.png" alt="Glimy" width="300"></h1>

넘치는 공고 속, 내 기회만 반짝. ✦

</div>

학교 공지, 공모전 사이트, 단톡방에는 매주 공고가 쏟아지지만, 열어 보면 대학원생만 되거나 일정이 겹치거나 며칠 전에 본 공고일 때가 많습니다.

Glimy는 공모전, 해커톤, 대외활동 공고를 대신 읽고 **내가 지원할 수 있는 공고만 알려 주는** 개인 에이전트입니다. 자격이 애매하면 주최 측에 보낼 문의 메일을 써 두고, 나머지는 이유를 남긴 채 조용히 넘깁니다.

**바로 써 보기: https://glint-8l41.onrender.com** (설치 없이 열립니다. 한동안 접속이 없었다면 첫 화면까지 1분쯤 걸립니다.)

<a href="https://glint-8l41.onrender.com"><img src="docs/screenshot.png" width="880" alt="Glimy 첫 화면. 맨 위에 Glimy 글자 로고, 공고 · 제외된 공고 · 활동 기록 메뉴, 공고 넣기와 란신 님 프로필 단추가 있다. 왼쪽에는 큰 글씨 슬로건 「넘치는 공고 속, 내 기회만 반짝. ✦」 아래로 「안녕하세요, 란신 님!」 인사와 「이번 주 공고 11건을 확인했어요.」, 공고 11칸이 3칸으로 걸러지는 그림, 알림 1건 · 자격 확인 필요 2건 · 제외된 공고 8건이 있다. 그 아래 「마감일 캘린더에 모두 넣기 · 3건」 줄과, 처음 온 사람을 위한 「처음이라면 이렇게 둘러보세요」 세 단계(문의 메일 승인하기 → 주최 측 회신 받기 → 내 프로필 바꿔 보기)가 있다. 오른쪽 「이번 주 챙길 공고」 제목 옆에는 「CV로 나와 맞는 공고 보기」 단추가 있고, 티켓 모양 카드 3장이 걸려 있다. 카드마다 포스터 아래쪽에 알림 또는 자격 확인 필요 스티커가 붙어 있고, 절취선 아래에 D-3 같은 남은 날과 마감일, 판단 문장, 이유, 문의 진행 막대, 큰 버튼이 있다. 아래에는 흐린 포스터로 모은 알림에서 제외한 공고 칸과, 맨 위에 주최 측에 보낼 문의가 노란 상자로 놓인 Glimy 활동 기록 칸이 있다."></a>

> 팀 GLINT의 2026 LangChain Personal Agent Hackathon 출품작입니다. Glimy(글리미)는 GLINT와 My를 합친 이름입니다.

## 제출물 바로가기

| 제출물 | 바로가기 |
|---|---|
| 작품설명서 (10쪽) | [제출물/1_작품설명서.pdf](제출물/1_작품설명서.pdf) |
| 시연 영상 (2분 57초) | [제출물/2_시연영상.mp4](제출물/2_시연영상.mp4) |
| 소스 고정 커밋 | 태그 [`submission-2026-12-22`](https://github.com/HenryPark62/glint/tree/submission-2026-12-22), [실행 방법](#내-컴퓨터에서-실행하기), [예제 데이터](data) |
| 핵심 실행 기록 5건 | [제출물/4_핵심_실행_기록.pdf](제출물/4_핵심_실행_기록.pdf), [실행 기록](제출물/실행_기록.md) |
| Deep Agents가 수행한 단계 | [제출물/5_DeepAgents_수행_단계.pdf](제출물/5_DeepAgents_수행_단계.pdf), [Deep Agents 활용](#deep-agents-활용) |
| 새로 구현한 범위 | [제출물/6_새로_구현한_범위.pdf](제출물/6_새로_구현한_범위.pdf), [새로 구현한 범위](#새로-구현한-범위) |
| 알려진 한계 | [제출물/7_알려진_한계.pdf](제출물/7_알려진_한계.pdf), [한계](#한계) |

체크리스트별 정리는 [제출물](제출물) 폴더에 있습니다.

## 주요 기능

| 기능 | 내용 |
|---|---|
| 자격 판단 | 공고 원문을 내 학적, 졸업 예정 시기, 일정, 지역, 관심 분야와 맞춰 보고 **알림 · 자격 확인 필요 · 제외** 가운데 하나로 정리합니다. 판단에 쓴 문장은 원문에 형광펜으로 표시합니다. |
| 문의와 재판단 | 자격이 애매하면 결론을 지어내지 않고 문의 메일 초안을 씁니다. 보낼지는 사용자가 정하고, 회신이 오면 다시 판단합니다. 발송과 회신은 지금 시뮬레이션입니다. |
| 중복과 변경 감지 | 이미 본 공고가 다른 곳에 또 올라오면 다시 알리지 않습니다. 마감이 바뀌면 바뀐 점과 함께 다시 알립니다. |
| 공고 넣기 | 단톡방 글이나 메일을 붙여 넣거나 PDF, 스캔본, 포스터 사진을 올리면 같은 흐름으로 판단합니다. |
| 지원 준비 | 준비 목록과 캘린더 파일을 만들고, CV를 읽어 프로필과 지원서 뼈대를 제안합니다. CV는 자격 판단에 보내지 않습니다. |
| 되짚어 보기 | 공고마다 에이전트가 읽은 자료, 판단 단계, LangSmith 기록 ID를 볼 수 있습니다. 잘못 제외된 공고는 알림으로 옮길 수 있습니다. |

## 써 보기

배포 주소에서 아래 순서로 누르면 핵심 흐름을 볼 수 있습니다. 모델이 판단하는 공고 하나에 10–50초쯤 걸립니다.

1. **문의 메일 승인**: 「예비 창업가 실전 프로그램 3기」 카드의 ‘메일 초안 보기’ → 발송 승인
2. **회신 받기**: 맨 아래 시연 줄의 ‘주최 측 회신 받기’ → 에이전트가 회신을 읽고 ‘자격 확인 필요’를 ‘알림’으로 바꿉니다.
3. **공고를 하나씩 받기**: ‘처음부터 다시 보기’ → ‘다음 공고 받기’. 두 번째 글은 이미 본 공고라 모델을 부르지 않고 제외합니다.
4. **판단 과정 보기**: Glimy 활동 기록의 줄마다 있는 ‘판단 과정’
5. **프로필 바꾸기**: ‘내 프로필’에서 졸업 예정 시기를 바꾸면 마감 전 공고를 새 조건으로 다시 판단합니다.

처음 보이는 공고는 키워드 규칙이 미리 판단해 둔 것이고, 위 순서에서 새로 하는 판단부터 Deep Agents가 맡습니다. 공고 넣기, 실제 공고 51건, CV, 캘린더, 휴대폰 화면은 [사용 안내](docs/사용_안내.md)에 있습니다.

## 구성

브라우저 화면과 Python 서버 하나로 동작합니다. 에이전트는 **자격 판단** 한 칸만 맡고, 저장과 중복 확인, 근거 확인은 정해진 규칙대로 움직이는 코드가 합니다. 그래서 이미 본 공고에는 모델을 부르지 않습니다.

<img src="docs/workflow.png" alt="작동 방식. 소식이 도착하면 원문을 저장하고, 중복을 확인하고, 자격을 판단하고, 근거를 확인한다. 이미 본 공고와 지원할 수 없는 공고는 제외된 공고, 애매한 공고는 자격 확인 필요, 지원할 수 있는 공고는 알림이 된다. 주최 측 회신이 오거나 공고가 정정되거나 프로필을 바꾸면 처음부터 다시 판단한다.">

에이전트가 낸 근거 문장은 서버가 원문과 대조합니다. 원문에 없으면 한 번 더 판단하게 하고, 두 번째에도 없으면 ‘확인하지 못했어요’로 남깁니다. 자세한 과정과 코드 구성은 [작동 방식](docs/작동_방식.md)에 있습니다.

### Deep Agents 활용

판정 에이전트는 [LangChain Deep Agents](https://github.com/langchain-ai/deepagents)로 만들었습니다. 판단은 모델에게 맡기되 권한은 필요한 만큼만 줍니다.

| 쓴 것 | Glimy에서 하는 일 |
|---|---|
| `create_deep_agent` | 공고 한 건마다 에이전트를 만들어 판단, 근거 문장, 다음에 할 일을 받습니다. |
| 읽기 도구 5개 | 공고 원문, 프로필, 지난 기록, FAQ, 회신을 읽습니다. 다섯 가지를 모두 읽기 전에 낸 답은 받지 않습니다. |
| 미들웨어 | 모델에게 읽기 도구 5개만 보이게 하고, 다른 공고를 읽으려는 호출은 실행 직전에 거절합니다. 판단 한 번의 모델 요청(8회)과 읽는 양(8만 자)도 제한합니다. |
| 구조화 출력 | 결과를 정해진 형식(`JudgeResult`)으로만 받습니다. |
| LangSmith | 실행마다 기록을 남기고, 같은 ID를 화면의 ‘판단 과정’에 보여 줍니다. |

코드는 [`glint/judge/deep_agent.py`](glint/judge/deep_agent.py), 설계는 [판정기 구현 명세](docs/판정기_구현_명세.md)에 있습니다.

## 내 컴퓨터에서 실행하기

Python 3.11 이상이 필요합니다. API 키가 없어도 키워드 규칙으로 화면과 전체 흐름을 볼 수 있습니다.

macOS·Linux

```sh
git clone https://github.com/HenryPark62/glint.git
cd glint
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m glint web        # http://localhost:8000
```

Windows PowerShell

```powershell
git clone https://github.com/HenryPark62/glint.git
cd glint
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m glint web        # http://localhost:8000
```

키 없이 확인하는 명령입니다. Windows에서는 `.venv/bin/python`을 `.venv\Scripts\python`으로 바꿉니다.

```sh
.venv/bin/python -m glint scenarios     # 시연 시나리오 8개
.venv/bin/python -m glint eval          # 시연 예제 12건을 기대 결과와 비교
.venv/bin/python -m pytest              # 자동 테스트
```

나머지 확인 명령은 [작동 방식](docs/작동_방식.md#코드를-고친-뒤-확인하기)에 있습니다.

### 판정 모델

실제 모델로 돌리려면 `requirements-agent.txt`를 설치하고 환경 변수로 모델을 고릅니다. 순서는 [판정기 실행 가이드](docs/판정기_실행_가이드.md)에 있습니다. 모델 사용료는 키 주인의 계정으로 청구됩니다.

| 모델 | 필요한 키 | 확인 상태 |
|---|---|---|
| Gemini (`gemini-flash-latest`) | `GOOGLE_API_KEY` | 실제로 실행해 확인. 배포 주소에서 사용 중 |
| Claude (Haiku 5.5) | `ANTHROPIC_API_KEY` | 실제로 실행해 확인(개발 점검). 배포 주소에서는 쓰지 않음 |
| 키워드 규칙 | 없음 | 내 컴퓨터에서 돌릴 때의 기본값. 배포 주소에서는 하루 한도를 넘거나 모델이 답하지 못할 때 대신 판단 |

## 검증 결과

| 확인한 것 | 결과 |
|---|---|
| **처음 보는 공고 10건** (독립 테스트, Gemini, 12/18) | 일치 **9/10**, 오알림 0/5, 누락 1/5 |
| 시연 시나리오 8개 (Gemini, 12/19) | 8/8 |
| 시연 예제 12건 (Gemini, 12/16) | 12/12 |
| 실제 공고 51건 (Gemini, 12/17–18) | 30/30, 20/21 |
| 배포 주소 점검 (Gemini, 12/18) | 점검 목록 17개 항목 통과, 예제 12건 일치, 프로필 변경 후 8건 재판정 |
| 같은 자료를 Claude로 (Haiku 5.5, 12/22) | 시나리오 8/8, 예제 12/12, 실제 공고 30/30, 21/21 |
| 자동 테스트 (12/22) | 판정기 패키지까지 설치하면 314개 통과, 실제 모델을 부르는 5개는 건너뜀. 위 안내대로 기본 패키지만 설치하면 270개 통과, 5개 건너뜀 |

성능으로 볼 수 있는 것은 첫 줄의 10건뿐이고 표본이 작습니다. 나머지는 판단 기준을 고치며 보던 자료로 돌린 개발 점검입니다. 틀린 1건의 원인과 실행 조건은 [검증 결과](docs/검증_결과.md)에 적었습니다.

실제 실행 기록은 로그인 없이 볼 수 있습니다.

| 공고 | 판단 | 기록 |
|---|---|---|
| 2027 캠퍼스 AI 해커톤 | 알림 | [LangSmith](https://smith.langchain.com/public/8acddb82-cc9f-495c-b4be-2bfa8f234a06/r) |
| 예비 창업가 실전 프로그램 3기 | 자격 확인 필요, 문의 초안 | [LangSmith](https://smith.langchain.com/public/2bb984ed-b9c8-4251-9756-3adeb95203a7/r) |
| 같은 공고, 졸업 예정 시기를 바꾼 뒤 | 알림 | [LangSmith](https://smith.langchain.com/public/4fa64d17-c8a3-4794-b723-e648c959914b/r) |
| 차세대 연구 아이디어 공모전 | 제외 (대학원생만 지원 가능) | [LangSmith](https://smith.langchain.com/public/e43a7c41-bf54-499b-8125-e3113c303fff/r) |
| 구조물 경진대회 | 제외 (건축학 전공자만 지원 가능) | [LangSmith](https://smith.langchain.com/public/12fd5f23-95d2-4cf0-aca9-cca738c79be8/r) |

## 새로 구현한 범위

코드는 모두 이번 해커톤 기간에 새로 썼습니다. 저장소의 첫 커밋은 2026-12-13이고, 그 전에 만들어 둔 코드는 가져오지 않았습니다.

- **서버** (박우진): 이벤트 재생, 장부, 원문 정리, 중복 확인과 변경 감지, 사전 차단, 근거 확인, 웹 서버, PDF와 사진 입력(스캔본과 포스터 사진은 모델이 글자를 읽음), CV 읽기와 지원서 뼈대, 캘린더 파일
- **화면** (박우진): 첫 화면, 공고 상세, 제외된 공고, 활동 기록과 판단 과정, 공고 넣기, 프로필, CV 넣기, 휴대폰 화면 (`web/`)
  - 브랜드 컬러, 로고, 슬로건, 화면 문구 안은 마란신
- **판정기** (김범구): Deep Agents 판정기, 판단 지침, 도구 제한, 수행 단계 기록 (`glint/judge/deep_agent.py`)
- **데이터** (`data/`)
  - 시연 예제 공고 14건과 기대 결과, 지어낸 공고 (박우진)
  - 실제 공고 51건의 자격 문구와 일정, 기대 결과 (권인석, 마란신)

- **바탕으로 한 팀 자료**: 기획서의 시나리오 8개와 P0/P1 범위, 기술 구조 설계, 팀 색상 가이드
- **가져다 쓴 것**: FastAPI, Pydantic, uvicorn, pypdf, deepagents, LangChain, LangSmith, Gemini API, 글꼴 4종([자료와 글꼴](#자료와-글꼴))

만든 사람별 자세한 표는 [설명서 자료 10장](docs/설명서_자료_시스템.md#10-기존-자산과-신규-구현-범위)에 있습니다.

## 한계

- 공고를 스스로 모으지 않습니다. 붙여 넣기, 파일 올리기, 예제 재생으로만 들어옵니다.
- 문의 메일 발송과 주최 측 회신, 바로 알림과 묶음 알림은 시뮬레이션입니다.
- 로그인이 없습니다. 무료 서버가 쉬었다 깨면 기록이 처음 상태로 돌아갑니다.
- 스캔본과 사진은 모델이 글자를 잘못 읽을 수 있습니다.
- 배포 주소에 넣은 공고, 사진, 프로필은 LangSmith 기록에 남습니다. 부르는 이름과 CV는 남지 않습니다.

전체 목록은 [한계](docs/한계.md), 하루 한도와 기록 방식은 [배포와 운영](docs/배포와_운영.md)에 있습니다.

## 저장소 구성

| 폴더 | 내용 |
|---|---|
| [`제출물/`](제출물) | 대회 제출물. 작품설명서, 시연 영상, [핵심 실행 기록 5건](제출물/실행_기록.md), 체크리스트 4~7번 PDF(실행 기록, Deep Agents 단계, 새로 구현한 범위, 한계), 체크리스트별 바로가기 |
| [`glint/`](glint) | 서버. 이벤트 처리 흐름(`pipeline.py`), 예제 재생(`replay.py`), 장부(`ledger.py`), 원문 정리(`normalize.py`), 중복 확인(`dedup.py`), 근거 확인(`verify.py`), 웹 서버(`web.py`), PDF · 사진 · CV 읽기(`pdf.py`, `ocr.py`, `cv.py`), 캘린더 파일(`ics.py`), 시나리오와 평가(`scenarios.py`, `evaluate.py`) |
| [`glint/judge/`](glint/judge) | 판정기. Deep Agents 판정기([`deep_agent.py`](glint/judge/deep_agent.py)), 키워드 규칙(`stub.py`), 하루 요청 한도(`limit.py`) |
| [`web/`](web) | 화면. PC 화면(`index.html`, `app.js`, `style.css`), 휴대폰 화면(`phone.html`, `phone.js`), 글꼴과 아이콘 |
| [`data/`](data) | 시연 예제 이벤트 14건(`events.sample.jsonl`)과 기대 결과, 시연 사용자 프로필. [`data/field/`](data/field)는 실제 공고 51건 |
| [`tests/`](tests) | 자동 테스트 |
| [`docs/`](docs) | 문서와 그림. 아래 표 |

| 문서 | 내용 |
|---|---|
| [사용 안내](docs/사용_안내.md) | 공고 넣기, 실제 공고 51건, CV, 캘린더, 휴대폰 화면 사용법 |
| [작동 방식](docs/작동_방식.md) | 처리 순서와 코드 구성 |
| [검증 결과](docs/검증_결과.md) | 독립 테스트, 시나리오, 실제 공고 점검, 실행 기록 |
| [배포와 운영](docs/배포와_운영.md) | 배포 주소 설정, 하루 한도, 기록 방식 |
| [한계](docs/한계.md) | 알려진 한계 전체 목록 |
| [판정기 실행 가이드](docs/판정기_실행_가이드.md), [구현 명세](docs/판정기_구현_명세.md), [변경점](docs/판정기_변경점.md) | Deep Agents 판정기 실행법, 설계, 변경 기록 |
| [공고 데이터 형식](docs/공고_데이터_형식.md), [장부 연동 규격](docs/장부_연동_규격.md) | 데이터 파일과 판정기 연동 형식 |
| [시연 순서표](docs/시연_순서표.md) | 3분 시연 영상 순서 |
| [설명서 자료](docs/설명서_자료_시스템.md) | 작품설명서 중 시스템 부분 원고 |
| [디자인 가이드](docs/디자인_가이드.md), [디자인 후보](docs/디자인_후보.md) | 색상, 글꼴, 화면 시안 |

## Team Glint

GLINT는 ‘반짝이는 빛’이라는 뜻입니다. 전공과 역량이 다른 다섯 명이 함께 만들었습니다.

<table align="center">
  <tr>
    <td align="center" valign="top" width="20%">
      <a href="https://github.com/hmlanxin1029"><img src="docs/team/ma-lanxin.jpg" width="112" alt="마란신"></a><br>
      <b>마란신</b><br>
      <sub>연세대학교<br>국제학대학원<br>국제학 전공</sub>
    </td>
    <td align="center" valign="top" width="20%">
      <a href="https://github.com/insukkwon"><img src="docs/team/kwon-insuk.jpg" width="112" alt="권인석"></a><br>
      <b>권인석</b><br>
      <sub>POSTECH<br>컴퓨터공학과</sub>
    </td>
    <td align="center" valign="top" width="20%">
      <a href="https://github.com/userkim7"><img src="docs/team/kim-beomgu.jpg" width="112" alt="김범구"></a><br>
      <b>김범구</b><br>
      <sub>서울대학교<br>기계공학부</sub>
    </td>
    <td align="center" valign="top" width="20%">
      <a href="https://github.com/HenryPark62"><img src="docs/team/park-woojin.jpg" width="112" alt="박우진"></a><br>
      <b>박우진</b><br>
      <sub>성균관대학교<br>대학원 의학과</sub>
    </td>
    <td align="center" valign="top" width="20%">
      <a href="https://github.com/jechoi2026-00"><img src="docs/team/choi-jungeun.jpg" width="112" alt="최정은"></a><br>
      <b>최정은</b><br>
      <sub>성균관대학교<br>대학원 의학과</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="20%">
      팀장 · PM<br>
      <sub>서비스 기획<br>프로젝트 총괄</sub>
    </td>
    <td align="center" valign="top" width="20%">
      시장 조사 총괄<br>
      <sub>경쟁 서비스 분석<br>데이터 구축</sub>
    </td>
    <td align="center" valign="top" width="20%">
      AI Agent 개발<br>
      <sub>판단 로직<br>Deep&nbsp;Agents 판&#8288;정&#8288;기</sub>
    </td>
    <td align="center" valign="top" width="20%">
      시스템 개발<br>
      <sub>데이터 흐름과 화면</sub>
    </td>
    <td align="center" valign="top" width="20%">
      AI 판단 검증<br>
      <sub>품질 관리<br>시연 영상 제작</sub>
    </td>
  </tr>
</table>

## 자료와 글꼴

- 시연 예제 공고와 사용자는 지어낸 것입니다. 실제 공고 51건은 권인석, 마란신 님이 공개된 공고에서 자격 문구와 일정을 옮긴 것이고, 원문 저작권은 각 주최 기관에 있습니다.
- [Pretendard](https://github.com/orioncactus/pretendard), [Gasoek One](https://github.com/JAMO-TYPEFACE/Gasoek), [Black Han Sans](https://github.com/zesstype/Black-Han-Sans), [Bagel Fat One](https://github.com/JAMO-TYPEFACE/BagelFat)
- 모두 SIL Open Font License 1.1, 전문은 `web/fonts/`
