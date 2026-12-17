<div align="center">

<h1><img src="docs/wordmark.png" alt="Glimy" width="300"></h1>

넘치는 공고 속, 내 기회만 반짝. ✦<br>
<sub>Your opportunities, in a new light.</sub>

<br>

<a href="https://glint-8l41.onrender.com"><img src="docs/screenshot.png" width="880" alt="Glimy 첫 화면. 맨 위에 Glimy 글자 로고, 공고 · 제외된 공고 · 활동 기록 메뉴, 공고 넣기와 란신 님 프로필 단추가 있다. 왼쪽에는 큰 글씨 슬로건 「넘치는 공고 속, 내 기회만 반짝. ✦」 아래로 「안녕하세요, 란신 님!」 인사와 「이번 주 공고 11건을 확인했어요.」, 공고 11칸이 3칸으로 걸러지는 그림, 알림 1건 · 자격 확인 필요 2건 · 제외된 공고 8건이 있다. 오른쪽 「이번 주 반짝 기회」에는 티켓 모양 카드 3장이 걸려 있다. 카드마다 포스터 아래쪽에 알림 또는 자격 확인 필요 스티커가 붙어 있고, 절취선 아래에 D-3 같은 남은 날과 마감일, 판단 문장, 이유, 문의 진행 막대, 큰 버튼이 있다. 아래에는 흐린 포스터로 모은 알림에서 제외한 공고 칸과, 맨 위에 주최 측에 보낼 문의가 노란 상자로 놓인 Glimy 활동 기록 칸이 있고, 맨 아래에는 점선으로 된 시연 조작 줄이 있다."></a>

![Python 3.11](https://img.shields.io/badge/Python-3.11-0B7C78?style=flat-square&logo=python&logoColor=white) ![LangChain Deep Agents](https://img.shields.io/badge/LangChain-Deep_Agents-0B7C78?style=flat-square&logo=langchain&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-0B7C78?style=flat-square&logo=fastapi&logoColor=white) ![SQLite](https://img.shields.io/badge/SQLite-0B7C78?style=flat-square&logo=sqlite&logoColor=white) ![Render](https://img.shields.io/badge/Render-0B7C78?style=flat-square&logo=render&logoColor=white)

**https://glint-8l41.onrender.com**

[Team](#team) &nbsp;·&nbsp; [화면](#화면) &nbsp;·&nbsp; [디자인 후보](#디자인-후보) &nbsp;·&nbsp; [써 보기](#써-보기) &nbsp;·&nbsp; [작동 방식](#공고-하나가-처리되는-과정) &nbsp;·&nbsp; [서비스 파이프라인](#서비스-파이프라인) &nbsp;·&nbsp; [실행하기](#내-컴퓨터에서-실행하기)

</div>

<br>

학교 공지, 공모전 사이트, 단톡방에는 매주 공고가 쏟아집니다. 막상 열어 보면 대학원생만 되거나, 일정이 겹치거나, 며칠 전에 본 그 공고입니다.

Glimy는 이 공고들을 대신 읽습니다. 지원할 수 있는 공고는 벽에 포스터로 걸고, 자격이 애매하면 주최 측에 보낼 메일을 써 두고, 나머지는 조용히 넘깁니다. 넘긴 공고도 이유와 함께 남아 있어 나중에 열어 볼 수 있습니다.

Glimy(글리미)는 GLINT와 My를 합친 이름으로, 수많은 공고 속에서 나에게 맞는 기회를 발견하는 순간을 뜻합니다. 팀 GLINT가 2026 LangChain Personal Agent Hackathon에 내려고 만들고 있습니다.

## Team

GLINT는 반짝이는 빛이라는 뜻입니다. 전공과 역량이 다른 다섯 명이 함께 만들고 있습니다.

<table align="center">
  <tr>
    <td align="center" valign="top" width="20%">
      <a href="https://github.com/hmlanxin1029"><img src="https://github.com/hmlanxin1029.png?size=240" width="112" alt="마란신"></a><br>
      <b>마란신</b><br>
      <sub>연세대학교<br>국제대학원<br>국제학 전공</sub>
    </td>
    <td align="center" valign="top" width="20%">
      <a href="https://github.com/insukkwon"><img src="https://github.com/insukkwon.png?size=240" width="112" alt="권인석"></a><br>
      <b>권인석</b><br>
      <sub>POSTECH<br>컴퓨터공학과</sub>
    </td>
    <td align="center" valign="top" width="20%">
      <a href="https://github.com/userkim7"><img src="https://github.com/userkim7.png?size=240" width="112" alt="김범구"></a><br>
      <b>김범구</b><br>
      <sub>서울대학교<br>기계공학부</sub>
    </td>
    <td align="center" valign="top" width="20%">
      <a href="https://github.com/HenryPark62"><img src="https://github.com/HenryPark62.png?size=240" width="112" alt="박우진"></a><br>
      <b>박우진</b><br>
      <sub>성균관대학교<br>의학과</sub>
    </td>
    <td align="center" valign="top" width="20%">
      <a href="https://github.com/jechoi2026-00"><img src="https://github.com/jechoi2026-00.png?size=240" width="112" alt="최정은"></a><br>
      <b>최정은</b><br>
      <sub>성균관대학교<br>의학과</sub>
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

## 화면

첫머리에 슬로건과 이번 주 반짝 기회(티켓 카드 줄)가 있고, 그 아래에 알림에서 제외한 공고와 Glimy 활동 기록이 나란히 있습니다. 맨 위 메뉴(공고 · 제외된 공고 · 활동 기록)를 누르면 그 칸으로 옮겨 갑니다. 휴대폰에서는 칸이 한 줄로 이어지고, 아래 탭(공고 · 제외된 공고 · 활동 기록 · 프로필)으로 옮겨 다닙니다. 홈 화면에 추가하면 앱처럼 열립니다. PC에서 [glint-8l41.onrender.com/phone](https://glint-8l41.onrender.com/phone)을 열면 휴대폰 틀 안에서 화면을 눌러 볼 수 있고, 옆의 QR로 휴대폰에서 바로 열 수 있습니다.

| 자리 | 보이는 것 |
|---|---|
| 맨 위 | Glimy 글자 로고(마란신 님 디자인), 메뉴, ‘공고 넣기’, 프로필 단추. 휴대폰은 로고와 시연 시계만 두고 나머지는 아래 탭으로 옮깁니다 |
| 슬로건과 인사 | 큰 글씨 슬로건 「넘치는 공고 속, 내 기회만 반짝. ✦」, 「안녕하세요, 란신 님! ✦」와 「이번 주 공고 N건을 확인했어요.」, 공고가 몇 건으로 걸러지는지 보여 주는 칸 그림과 알림, 자격 확인 필요, 제외된 공고 건수. 건수는 지금 티켓 줄과 제외 칸에 보이는 것을 세므로, 회신이나 제외로 판단이 바뀌면 바로 따라 바뀌고 더하면 N이 됩니다. 휴대폰에서는 건수가 판단별 동그란 바로 가기로 나옵니다 |
| 이번 주 반짝 기회 | 지원할 수 있거나 자격 확인이 필요한 공고를 티켓 카드로, 마감이 가까운 순서로 옆으로 늘어놓습니다. 넓은 화면은 이전·다음 단추(키보드로도)로, 휴대폰은 손가락으로 넘기고 아래 점이 위치를 알려 줍니다. 카드에는 남은 날(시연 시계 기준, 당일 마감은 ‘오늘 마감’), 판단, 이유, 바뀐 점, 문의 진행(메일 초안 → 승인하고 보내기 → 주최 측 회신 → 다시 판단)이 있습니다. 주최 측 회신으로 자격이 확인되면 카드가 한 번 반짝이고 ‘자격 확인됨’이 붙습니다 |
| 판단 표시 | **알림**(파랑)은 지원할 수 있는 공고, **자격 확인 필요**(호박색)는 지원 자격을 더 확인해야 하는 공고, **제외된 공고**(회색)는 알림에서 뺀 공고. 색만 보고 헷갈리지 않게 글자와 아이콘을 함께 붙입니다 |
| 알림에서 제외한 공고 | 알리지 않은 공고를 흐린 포스터로 모아 두고 이유를 적습니다. 이유별로 거를 수 있고, 누르면 원문이 열립니다 |
| Glimy 활동 기록 | 맨 위 연노란 상자에 내가 정해야 할 일(주최 측에 보낼 문의), 그 아래에 공고를 언제 어떻게 처리했는지 적은 기록. 판정기가 판단한 줄은 ‘판단 과정’을 펼치면 거친 단계와 LangSmith 기록 ID가 나옵니다 |
| 공고 넣기 | 단톡방 글이나 메일을 붙여 넣거나 PDF를 올리는 창. 넓은 화면은 맨 위 ‘공고 넣기’, 휴대폰은 활동 기록 칸 맨 위 ‘공고 넣기’로 엽니다. 넓은 화면에서는 PDF 파일을 화면 아무 곳에 끌어다 놓아도 됩니다 |
| 시연 조작 | 맨 아래 점선 줄(휴대폰은 맨 아래 점선 카드). 시연 시계, 다음 공고 받기, 처음부터 다시 보기, 공고 묶음 바꾸기, 그리고 지금 누가 판단하는지(‘판단: 임시 키워드 규칙’ 또는 ‘판단: Deep Agents’) |
| 내 프로필 | 학위 과정, 학적, 졸업 예정 시기, 전공, 관심 활동 유형, 갈 수 있는 지역, 참여할 수 없는 기간 같은 판단 조건과 선택 입력인 만 나이, 거주 지역, 소속 대학, 관심 주제, 그리고 인사에 쓰는 ‘부르는 이름’. 선택 칸을 비워 두면 그 조건이 있는 공고는 짐작하지 않고 자격 확인 필요로 둡니다(Deep Agents). 부르는 이름은 판단 조건과 따로 저장해 판정기에는 가지 않습니다. 아직 로그인이 없어서 서버 기록과 브라우저에 함께 적어 둡니다 |

화면 문구는 해요체로 씁니다. 주최 측에 보내는 문의 메일 초안만 합니다체입니다. 활동 기록의 ‘판단 과정’에는 Deep Agents 판정기가 장부에 남긴 단계(규칙 확인, 모델 요청, 자료 읽기, 결론, 근거 확인)와 모델 이름, 토큰 수가 나옵니다. 시도마다 LangSmith 기록 ID가 붙어 있어, ‘복사’를 눌러 LangSmith에서 그 판단의 추적을 바로 찾을 수 있습니다. 키워드 규칙으로 판단한 줄에는 ‘임시 키워드 규칙’이라고 나와서, 시뮬레이션과 실제 AI 판단을 구분할 수 있습니다. 화면 색은 팀 색상 가이드를 따르며, 기준은 [docs/디자인_가이드.md](docs/디자인_가이드.md)에 있습니다.

## 디자인 후보

첫 화면을 새로 만들기 위해 준비한 시안 여섯 개입니다. 실제 화면에는 **B 스포트라이트**를 적용했고, 나머지 후보도 비교할 수 있게 남겨 둡니다. D·E·F는 비슷한 서비스(대티즌, 공모전알고, 슥삭)의 쓰는 방식을 하나씩 참고했습니다. PC 화면, 자격이 확인되는 순간의 반짝임, 실제 화면에 넣을 때 바뀌는 부분은 [디자인 후보 문서](docs/디자인_후보.md)에 있습니다.

<table align="center">
<tr>
<td align="center" width="33%"><a href="docs/디자인_후보.md"><img src="docs/design/A-phone.png" width="220" alt="시안 A 오늘의 브리핑 휴대폰 첫 화면"></a><br><b>A · 오늘의 브리핑</b><br><sub>이번 주 결과를 먼저 보여 주는 아침 브리핑</sub></td>
<td align="center" width="33%"><a href="docs/디자인_후보.md"><img src="docs/design/B-phone.png" width="220" alt="시안 B 스포트라이트 휴대폰 첫 화면"></a><br><b>B · 스포트라이트</b> ✦ 적용됨<br><sub>슬로건과 티켓 카드가 주인공인 게시판</sub></td>
<td align="center" width="33%"><a href="docs/디자인_후보.md"><img src="docs/design/C-phone.png" width="220" alt="시안 C Glimy와 대화 휴대폰 첫 화면"></a><br><b>C · Glimy와 대화</b><br><sub>Glimy가 먼저 말을 거는 메신저</sub></td>
</tr>
<tr>
<td align="center" width="33%"><a href="docs/디자인_후보.md#d--glimy에게-묻기"><img src="docs/design/D-phone.png" width="220" alt="시안 D Glimy에게 묻기 휴대폰 첫 화면"></a><br><b>D · Glimy에게 묻기</b><br><sub>입력창 하나로 묻고, 붙여 넣고, 걸러 봄 (대티즌 참고)</sub></td>
<td align="center" width="33%"><a href="docs/디자인_후보.md#e--이번-주-큐레이션"><img src="docs/design/E-phone.png" width="220" alt="시안 E 이번 주 큐레이션 휴대폰 첫 화면"></a><br><b>E · 이번 주 큐레이션</b><br><sub>대표 공고와 판단별 줄로 비교하는 잡지 (공모전알고 참고)</sub></td>
<td align="center" width="33%"><a href="docs/디자인_후보.md#f--내-일정"><img src="docs/design/F-phone.png" width="220" alt="시안 F 내 일정 휴대폰 첫 화면"></a><br><b>F · 내 일정</b><br><sub>마감 달력과 할 일을 챙겨 주는 일정표 (슥삭 참고)</sub></td>
</tr>
</table>

## 써 보기

<p>
<img src="docs/detail.png" width="65%" alt="공고 상세 화면. 왼쪽 호박색 바탕에 자격 확인 필요 표시와 「지원 자격을 확인해 보세요」, 이유, 문의 진행 네 단계(메일 초안 → 승인하고 보내기 → 주최 측 회신 → 다시 판단) 중 메일 초안까지 끝났다는 표시가 있고, 오른쪽 원문에서 판단에 쓴 두 문장에 형광펜이 그어져 있다.">
<img src="docs/mail.png" width="33%" alt="주최 측에 지원 자격을 묻는 메일 초안 화면. 보내기 전에 고칠 수 있고 발송과 회신은 시뮬레이션이라는 안내, 문의 진행 네 단계, 고칠 수 있는 제목과 내용, 발송 승인 단추가 있다.">
</p>

포스터를 누르면 공고 원문이 열리고, 판단에 쓴 문장에 형광펜이 그어져 있습니다. 위 공고는 재학생 대상인데 활동이 졸업한 뒤에 시작합니다. 이럴 때 Glimy는 멋대로 결론 내리지 않고 문의 메일을 써 둡니다. 보낼지 말지는 사용자가 정합니다.

[glint-8l41.onrender.com](https://glint-8l41.onrender.com)에서 이 순서로 눌러 보세요. 한동안 접속이 없었다면 첫 화면이 뜨는 데 1분쯤 걸립니다.

1. 아래쪽 Glimy 활동 기록 칸(휴대폰은 ‘활동 기록’ 탭) 맨 위의 연노란색 상자에서 「예비 창업가 실전 프로그램 3기」의 ‘메일 보기’를 누르고 발송을 승인합니다. 카드의 ‘메일 초안 보기’를 눌러도 같습니다.
2. 맨 아래 시연 줄의 ‘주최 측 회신 받기’를 누릅니다. 카드가 반짝이며 ‘지원 자격이 확인됐어요’로 바뀌고 준비 목록이 생깁니다. 맨 위 건수도 알림 2건, 자격 확인 필요 1건으로 바로 바뀝니다.
3. ‘처음부터 다시 보기’를 누르면 벽이 비고, 공고를 하나씩 받아 볼 수 있습니다.
4. ‘내 프로필’에서 졸업 예정 시기를 바꾸고 ‘저장하고 추천 업데이트’를 눌러 보세요. 마감 전 공고를 새 조건으로 다시 판단합니다. 같은 창의 ‘부르는 이름’을 바꾸면 맨 위 인사가 바뀝니다.
5. 단톡방에서 받은 공고는 맨 위 ‘공고 넣기’(휴대폰은 활동 기록 칸 맨 위)를 눌러 그대로 붙여 넣고, PDF 공고문은 같은 창의 ‘PDF 올리기’를 누르거나 화면에 끌어다 놓아 보세요.
6. 맨 아래 시연 줄의 ‘실제 공고로 보기’를 누르면 권인석 님(30건)과 마란신 님(21건)이 모은 실제 공고 51건으로 바뀝니다. 판단은 아직 임시 키워드 규칙이 해서, 자격 확인 필요 없이 알림과 제외된 공고만 나옵니다.

## 공고 하나가 처리되는 과정

<img src="docs/workflow.png" alt="작동 방식. 소식이 도착하면 원문을 저장하고, 중복을 확인하고, 자격을 판단하고, 근거를 확인한다. 이미 본 공고와 지원할 수 없는 공고는 침묵, 애매한 공고는 보류, 지원할 수 있는 공고는 알림이 된다. 주최 측 회신이 오거나 공고가 정정되거나 프로필을 바꾸면 처음부터 다시 판단한다.">

아쿠아색 칸(자격 판단)만 Agent가 맡고, 나머지는 정해진 규칙대로 움직입니다. 그래서 이미 본 공고에는 모델을 부르지 않습니다. 그림과 아래 기술 설명에서 판단은 알림·보류·침묵(화면에서는 알림·자격 확인 필요·제외된 공고)으로 적습니다.

Deep Agents 판정기는 확인되지 않은 필수 조건을 충족했다고 보지 않습니다. 나이·거주지·소속 대학 요건이 있는데 프로필에 그 값이 없거나, 지원할 때부터 팀이 있어야 하거나, 선착순 자리가 남았는지 알 수 없으면 자격 확인 필요로 두고 무엇을 확인할지 적습니다. 못 가는 기간과 겹치는 공고는 활동 기간 전체가 그 안에 들 때만 제외하고, 일부만 겹치면 자격 확인 필요로 둡니다. 오늘 마감인데 마감 시각이 원문에 없으면 이유를 ‘오늘 마감 · 마감 시간 확인 필요’로 시작합니다. 바뀐 기준과 실험 결과는 [docs/판정기_변경점.md](docs/판정기_변경점.md)에 있습니다.

Agent는 판단할 때 원문의 어느 문장을 봤는지 함께 내야 합니다. 서버는 그 문장이 정말 원문에 있는지 찾아보고, 없으면 한 번 더 시킵니다. 두 번째에도 못 찾으면 결론을 지어내지 않고 ‘확인하지 못했어요’라고 보여 줍니다.

Agent 자리에는 판정기가 두 가지 있습니다. 기본값은 앞뒤 흐름을 먼저 맞추려고 넣은 간단한 키워드 규칙이고, 위 배포 주소도 이것으로 돕니다. LangChain Deep Agents로 만든 판정기(`glint/judge/deep_agent.py`)는 Gemini나 Claude 키를 넣고 `GLINT_JUDGE`로 골라 켭니다. 켜는 방법은 [docs/판정기_실행_가이드.md](docs/판정기_실행_가이드.md), 판정기가 하는 일은 [docs/판정기_구현_명세.md](docs/판정기_구현_명세.md)에 있습니다.

## 서비스 파이프라인

<img src="docs/pipeline.png" alt="서비스 파이프라인. 화면에서 한 행동, 예제 이벤트 재생, 수신함에 붙여 넣은 글, 올린 PDF가 이벤트로 들어온다. 이벤트 접수, 원문 정규화, 같은 활동 찾기, 사전 차단, 자격 판단, 근거 확인을 차례로 거친다. 회신, 프로필 변경, 재시도는 정규화와 중복 확인을 건너 사전 차단으로 간다. 근거가 원문에 없으면 자격 판단을 한 번 더 한다. 바뀐 내용이 없는 공고, 정정 전 글, 제외한 활동, 끈 유형, 지원할 수 없는 공고는 침묵, 애매한 공고는 보류, 지원할 수 있는 공고는 알림이 된다. 결과 확정을 거쳐 화면의 포스터, 알림에서 제외한 공고, Glimy 활동 기록 칸에 나오고, 화면에서 누른 것은 다시 이벤트가 된다. 모든 단계는 SQLite 장부에 기록한다.">

위 그림을 코드 파일 기준으로 펼친 것입니다. 팀의 기술 구현 구조 설계와 기술 구조 조정안의 흐름을 따랐습니다. 흰 상자는 정해진 규칙대로 움직이는 Python 코드, 아쿠아 상자는 Agent입니다.

- **입력**: 어디서 왔든 모두 이벤트 하나가 됩니다. 붙여 넣은 글과 글자가 든 PDF는 화면에서 바로 받고, 사진과 메일로 받은 공고는 예제 이벤트(JSON)로 옮겨 시험합니다. 형식은 `docs/공고_데이터_형식.md`에 있습니다.
- **Agent 자리**: `glint/judge/`에 `judge(ctx, reader, feedback)`를 가진 판정기를 만들고 `GLINT_JUDGE=모듈:build`로 고르면 바로 끼워집니다. 판정기는 장부를 읽기 도구(`read_notice`, `get_profile`, `get_history`, `read_faq`, `read_reply`)로만 봅니다. 근거 확인에 실패하면 그 사유가 `feedback`에 담겨 한 번 더 불립니다.
- **장부**: 모든 단계가 SQLite 장부(`glint/ledger.py`)에 씁니다. 판정 시도마다 모델, 토큰, run_id와 판정기가 수행한 단계(규칙 검사, 모델 요청, 도구 호출, 답)를 남겨 LangSmith 기록과 이을 수 있습니다.

## 내 컴퓨터에서 실행하기

Python 3.11 이상이 필요하고, API 키는 없어도 됩니다.

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m glint web
```

실행한 컴퓨터의 브라우저에서 `localhost:8000`을 엽니다. macOS나 Linux에서는 `python3.11 -m venv .venv`로 만들고, `.venv\Scripts\python` 대신 `.venv/bin/python`을 쓰면 됩니다.

코드를 고쳤다면 아래 명령으로 확인합니다.

```powershell
.venv\Scripts\python -m pytest              # 자동 테스트
.venv\Scripts\python -m glint scenarios     # 시연 시나리오 8개
.venv\Scripts\python -m glint followups     # 문의 초안 내용과 회신·정정 재판단의 다른 갈래 6개 (12번은 회신을 읽어야 해서 키워드 규칙으로는 실패)
.venv\Scripts\python -m glint eval          # 예제 공고의 기대 결과와 비교
.venv\Scripts\python -m glint check-data data\events.sample.jsonl   # 공고 데이터 형식 점검
.venv\Scripts\python -m glint eval --events data\field\events.jsonl --expected data\field\events.expected.jsonl --profile data\field\profile.json   # 실제 공고 30건 (권인석)
.venv\Scripts\python -m glint eval --events data\field\malanxin21.jsonl --expected data\field\malanxin21.expected.jsonl --profile data\field\profile.json   # 실제 공고 21건 (마란신)
```

실제 모델(Gemini, Claude)로 판정기를 돌리는 방법은 [docs/판정기_실행_가이드.md](docs/판정기_실행_가이드.md)에, 화면 색과 로고 기준은 [docs/디자인_가이드.md](docs/디자인_가이드.md)에 있습니다.

다른 공고로 돌려 보려면 환경 변수 `GLINT_EVENTS`와 `GLINT_PROFILE`에 파일 경로를 넣습니다. Render에 새로 올릴 때는 New, Blueprint에서 이 저장소를 고르면 `render.yaml` 설정대로 배포됩니다.

### 배포 주소에서 실제 모델 켜기

지금 배포 주소는 키 없이 키워드 규칙으로 돕니다. 실제 모델을 켜려면 아래 순서로 합니다. 누구의 키를 쓸지는 [#6](https://github.com/HenryPark62/glint/issues/6)에서 정합니다.

1. **키는 Render에 넣습니다.** Render 대시보드에서 서비스, Environment로 가서 아래 값을 넣습니다. GitHub 저장소의 Secrets는 GitHub Actions 안에서만 읽혀서, Render에서 도는 서버에는 전달되지 않습니다. 키를 `render.yaml`이나 다른 파일에 적지 않습니다.
   - `GLINT_JUDGE=glint.judge.deep_agent:build`, `GLINT_MODEL=gemini:<모델 ID>`, `GOOGLE_API_KEY`
   - `GLINT_DAILY_REQUESTS`: 서버 전체의 하루 모델 요청 한도. 기본 200회이고, 다 쓰면 그날은 키워드 규칙이 대신 판단하며 화면 아래쪽에 그렇게 알립니다.
   - LangSmith를 쓰면 `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT=glint`
2. **판정기 패키지를 설치하게 합니다.** `render.yaml`의 `buildCommand`를 `pip install -r requirements-agent.txt`로 바꿔 올립니다.
3. **화면 첫 장부를 미리 판정해 둡니다.** 무료 서버는 잠들었다 깰 때마다 시연 예제와 실제 공고를 처음부터 다시 판정합니다. 키가 있는 컴퓨터에서 아래 명령을 돌려 나온 `data/seed/sample.db`, `data/seed/field.db`를 올리면, 서버는 판정하지 않고 복사만 합니다. 같은 데이터를 같은 판정기로 판정한 장부만 쓰므로, 데이터 파일을 바꾸면 다시 만들어 올립니다.
   ```powershell
   .venv\Scripts\python -m glint --judge glint.judge.deep_agent:build seed
   ```
4. **배포 전용 키를 따로 발급하고**, 제공사 콘솔에서 사용 한도나 예산 알림을 걸어 둡니다. 하루 한도는 서버 디스크에 적어 세는데, 무료 서버는 깰 때 디스크가 비어 0부터 다시 셉니다.

## 코드 구성

| 위치 | 하는 일 |
|---|---|
| `web/` | 화면. `phone.html`은 PC에서 휴대폰 틀로 보는 페이지(`/phone`) |
| `glint/web.py` | 화면에 데이터를 주는 서버. 접속한 사람마다 기록을 따로 둡니다 |
| `glint/pipeline.py` | 위 그림의 전체 흐름 |
| `glint/ledger.py` | 공고 원문, 판단, 사용자 행동을 쌓는 SQLite 기록 |
| `glint/dedup.py`, `normalize.py` | 중복 확인, 원문에서 날짜와 자격 문장 찾기 |
| `glint/judge/` | Agent를 끼우는 자리. 환경 변수 `GLINT_JUDGE`로 고릅니다. `stub.py`는 키워드 규칙, `deep_agent.py`는 Deep Agents 판정기, `limit.py`는 하루 모델 요청 한도 |
| `glint/verify.py` | 근거 확인 |
| `glint/pdf.py` | PDF 공고에서 글 꺼내기 |
| `glint/replay.py` | 예제 공고를 시간 순서대로 흘려보내기 |
| `glint/scenarios.py`, `evaluate.py` | 시연 시나리오와 다른 갈래 점검, 기대 결과와 비교, 공고 데이터 점검 |
| `data/` | 시연 예제 공고와 프로필. `data/field/`에는 권인석 님이 모은 실제 공고 30건(`events.jsonl`, 그중 D01–D20은 개발 세트 `dev20.jsonl`로도 따로 있음), 마란신 님이 모은 실제 공고 21건(`malanxin21.jsonl`)과 기대 결과, 김범구 님 실험용 프로필(`profile.age.json`, `profile.ext.json`)과 게시처마다 마감이 다른 공고(`conflict.jsonl`). 화면의 ‘실제 공고’는 두 묶음을 받은 시각 순서로 합친 51건입니다 |
| `docs/` | 팀에서 쓰는 데이터 형식 문서, 판정기 실행 가이드와 구현 명세, 디자인 가이드, 설명서 자료 초안, README 그림 |

## 아직 못 하는 것

- 공고를 직접 수집하지 않습니다. 예제 공고를 받거나, 원문을 붙여 넣거나, PDF를 올려야 합니다. 시연 예제는 지어낸 공고이고, 실제 공고 51건은 원문 전체가 아니라 제목, 기관, 자격 문구, 마감·일정·장소만 옮긴 것입니다.
- Agent에게 질문할 수는 없습니다. 공고 넣기 창은 공고 글만 받습니다.
- 메일은 실제로 나가지 않고, 주최 측 회신도 미리 준비한 것입니다.
- 로그인이 없습니다. 접속한 브라우저마다 기록을 따로 두고, 부르는 이름은 브라우저에도 적어 둡니다.
- 앱이 아니라 웹 페이지라서 휴대폰 푸시 알림은 없습니다.
- 키워드 규칙이 판단하는 동안은 예제와 비슷한 문장만 알아봅니다. 이 상태의 일치 건수를 성능으로 볼 수는 없습니다.
- 같은 활동이라도 한글 이름과 영어 이름으로 따로 올라오면 다른 공고로 봅니다. 게시처마다 마감일이 다르게 적힌 같은 공고는 지금 정정으로 처리합니다(`conflict.jsonl`, 처리 방식은 아직 정하는 중).
- 그림으로 된 포스터와 스캔한 PDF는 읽지 못합니다. PDF는 글자가 들어 있는 파일만, 앞 20쪽까지 읽습니다.
- 하루 모델 요청 한도는 서버 디스크에 적어 세므로, Render 무료 서버가 잠들었다 깨면 0부터 다시 셉니다. 제공사 콘솔의 사용 한도를 함께 걸어야 합니다. 배포 주소는 지금 키워드 규칙으로 돕니다.

## 글꼴

[Pretendard](https://github.com/orioncactus/pretendard), [Gasoek One](https://github.com/JAMO-TYPEFACE/Gasoek), [Black Han Sans](https://github.com/zesstype/Black-Han-Sans), [Bagel Fat One](https://github.com/JAMO-TYPEFACE/BagelFat)을 썼습니다. 모두 SIL Open Font License 1.1이고 전문은 `web/fonts/`에 있습니다.
