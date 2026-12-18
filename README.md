<div align="center">

<h1><img src="docs/wordmark.png" alt="Glimy" width="300"></h1>

넘치는 공고 속, 내 기회만 반짝. ✦<br>
<sub>Your opportunities, in a new light.</sub>

<br>

<a href="https://glint-8l41.onrender.com"><img src="docs/screenshot.png" width="880" alt="Glimy 첫 화면. 맨 위에 Glimy 글자 로고, 공고 · 제외된 공고 · 활동 기록 메뉴, 공고 넣기와 란신 님 프로필 단추가 있다. 왼쪽에는 큰 글씨 슬로건 「넘치는 공고 속, 내 기회만 반짝. ✦」 아래로 「안녕하세요, 란신 님!」 인사와 「이번 주 공고 11건을 확인했어요.」, 공고 11칸이 3칸으로 걸러지는 그림, 알림 1건 · 자격 확인 필요 2건 · 제외된 공고 8건이 있다. 그 아래 「마감일 캘린더에 모두 넣기 · 3건」 줄과, 처음 온 사람을 위한 「처음이라면 이렇게 둘러보세요」 세 단계(문의 메일 승인하기 → 주최 측 회신 받기 → 내 프로필 바꿔 보기)가 있다. 오른쪽 「이번 주 챙길 공고」 제목 옆에는 「CV로 나와 맞는 공고 보기」 단추가 있고, 티켓 모양 카드 3장이 걸려 있다. 카드마다 포스터 아래쪽에 알림 또는 자격 확인 필요 스티커가 붙어 있고, 절취선 아래에 D-3 같은 남은 날과 마감일, 판단 문장, 이유, 문의 진행 막대, 큰 버튼이 있다. 아래에는 흐린 포스터로 모은 알림에서 제외한 공고 칸과, 맨 위에 주최 측에 보낼 문의가 노란 상자로 놓인 Glimy 활동 기록 칸이 있다."></a>

![Python 3.11](https://img.shields.io/badge/Python-3.11-0B7C78?style=flat-square&logo=python&logoColor=white) ![LangChain Deep Agents](https://img.shields.io/badge/LangChain-Deep_Agents-0B7C78?style=flat-square&logo=langchain&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-0B7C78?style=flat-square&logo=fastapi&logoColor=white) ![SQLite](https://img.shields.io/badge/SQLite-0B7C78?style=flat-square&logo=sqlite&logoColor=white) ![Render](https://img.shields.io/badge/Render-0B7C78?style=flat-square&logo=render&logoColor=white)

**https://glint-8l41.onrender.com**

[Team Glint](#team-glint) &nbsp;·&nbsp; [화면](#화면) &nbsp;·&nbsp; [디자인 후보](#디자인-후보) &nbsp;·&nbsp; [써 보기](#써-보기) &nbsp;·&nbsp; [작동 방식](#공고-하나가-처리되는-과정) &nbsp;·&nbsp; [서비스 파이프라인](#서비스-파이프라인) &nbsp;·&nbsp; [실행하기](#내-컴퓨터에서-실행하기)

</div>

<br>

- **문제**: 학교 공지, 공모전 사이트, 단톡방에 매주 쏟아지는 공고. 막상 열어 보면 대학원생만 되거나, 일정이 겹치거나, 며칠 전에 본 그 공고
- **Glimy가 하는 일**: 공고를 대신 읽고 세 갈래로 정리
  - 지원할 수 있는 공고 → 알림. 티켓 카드로 마감일과 준비 목록 표시
  - 자격이 애매한 공고 → 자격 확인 필요. 주최 측에 보낼 문의 메일 초안 작성
  - 나머지 → 제외된 공고. 조용히 넘기되 이유와 함께 남겨 나중에 다시 열어 볼 수 있음
- **이름**: Glimy(글리미) = GLINT + My. 수많은 공고 속에서 나에게 맞는 기회를 발견하는 순간
- **만든 팀**: 팀 GLINT, 2026 LangChain Personal Agent Hackathon 출품작

## Team Glint

GLINT는 ‘반짝이는 빛’이라는 뜻. 전공과 역량이 다른 다섯 명이 함께 만드는 팀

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
      <sub>성균관대학교<br>대학원 의학과</sub>
    </td>
    <td align="center" valign="top" width="20%">
      <a href="https://github.com/jechoi2026-00"><img src="https://github.com/jechoi2026-00.png?size=240" width="112" alt="최정은"></a><br>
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

## 화면

- **첫 화면**
  - 인사 아래에 이번 주 알림 · 자격 확인 필요 · 제외된 공고 건수
  - 오른쪽 ‘이번 주 챙길 공고’: 티켓 카드, 마감이 가까운 순서
  - 카드마다 남은 날, 판단 이유, 문의 진행 단계
  - 주최 측 답장으로 자격이 확인되면 카드가 한 번 반짝임
- **제외된 공고**: 알림에서 뺀 공고를 아래쪽에 흐리게 모아 둠. 뺀 이유가 적혀 있어 다시 열어 볼 수 있음
  - ‘이건 알려 줬어야 해요’: 어떤 점이 달랐는지 고르고(지원 자격 · 관심 · 일정이나 장소 · 다른 이유) 한마디 남기면 알림으로 옮김
  - 모델을 다시 부르지 않음. 고른 이유는 처리 이력과 활동 기록에 남고, 카드 상세에서 되돌릴 수 있음
  - 프로필 때문에 뺀 공고면 ‘내 프로필’에서 조건을 고치는 길도 함께 안내
- **Glimy 활동 기록**
  - 내가 정해야 할 일(주최 측에 보낼 문의)
  - Glimy가 공고를 언제, 어떻게 처리했는지
  - 줄마다 ‘판단 과정’: Deep Agents가 읽은 자료, 결론까지의 단계, LangSmith 기록 ID
  - 키워드 규칙으로 판단한 줄은 그렇게 표시 → 시뮬레이션과 실제 AI 판단 구분
  - 알린 줄마다 ‘바로 알림’ 또는 ‘묶음 알림’: 마감 3일 이내, 주최 측 회신, 마감 변경, 마감 임박은 바로, 나머지는 매일 오전 9시에 한 번에. ‘알림 받는 방식’ 상자에서 ‘모두 바로’로 바꿀 수 있음
- **공고 넣기**: 단톡방 글이나 메일 붙여 넣기, PDF 올리기
- **내 프로필**
  - 학적, 졸업 예정 시기, 관심 유형, 갈 수 있는 지역, 못 가는 기간
  - 선택 칸: 나이, 거주 지역, 소속 대학, 관심 주제
  - 비어 있는 조건을 요구하는 공고는 짐작하지 않고 ‘자격 확인 필요’로 둠
- **CV로 맞춤 보기** (모델을 부르지 않는 규칙)
  - CV를 붙여 넣거나 PDF로 올리면 학력, 경험, 기술을 읽어 프로필 칸을 제안 → 고른 항목만 프로필에 넣음
  - 전화번호, 이메일, 주소, 생년월일, 이름 줄은 저장 전에 지움. 주소는 시·도만, 생년월일은 만 나이만 읽음
  - 카드에 ‘내 경험과 맞아요’ 표시, ‘이번 주 챙길 공고’를 ‘나와 맞는 순’으로 정렬
  - 공고 상세의 ‘지원서 뼈대’: 공고가 요구하는 것, 문단별 쓸 거리(공고 줄 · 내 CV 줄), 복사 버튼. 문장은 직접 씀
  - CV는 지원 자격 판단(판정기)에 보내지 않음
- **캘린더에 넣기** (모델을 부르지 않음)
  - 공고 상세의 ‘캘린더에 넣기’, 인사 아래 ‘마감일 캘린더에 모두 넣기 · N건’ → 캘린더 파일(.ics)을 받아 열면 휴대폰·PC 캘린더에 들어감
  - 알림과 자격 확인 필요 공고만. 제외된 공고와 마감이 지난 공고는 넣지 않음
  - 마감일은 하루 종일 일정 ‘[마감 18:00] 공고 이름’(원문에 마감 시각이 있으면 함께), 활동 기간은 따로 한 일정
  - 마감 3일 전과 하루 전 오전 9시 알림, 메모에 판단 이유 · 준비 목록 · 주최 · 신청 주소
- **둘러보기**: 처음 열면 인사 아래(휴대폰은 공고 카드 아래) ‘처음이라면 이렇게 둘러보세요’ 세 단계(문의 메일 승인 → 회신 받기 → 프로필 바꾸기). 지금 할 단계만 펼쳐 보이고, 닫으면 맨 아래 시연 줄의 ‘둘러보기’로 다시 열기. 시연 예제에서만 보임
- **시연 조작**: 맨 아래 점선 줄. 지금 누가 판단하는지(임시 키워드 규칙 또는 Deep Agents)도 표시
- **휴대폰**
  - 칸이 한 줄로 이어지고, 아래 탭으로 이동
  - 홈 화면에 추가하면 앱처럼 열림
  - PC에서 [glint-8l41.onrender.com/phone](https://glint-8l41.onrender.com/phone) 접속 → 휴대폰 틀 안에서 눌러 보기, 옆 QR로 휴대폰에서 바로 열기
- **문구와 디자인**: 화면은 해요체, 주최 측 문의 메일만 합니다체. 색과 로고 기준은 [docs/디자인_가이드.md](docs/디자인_가이드.md)

## 디자인 후보

- 첫 화면을 새로 만들며 준비한 시안 6개
- 실제 화면에는 **B 스포트라이트** 적용, 나머지는 비교용으로 보관
- D·E·F: 비슷한 서비스(대티즌, 공모전알고, 슥삭)의 쓰는 방식을 하나씩 참고
- PC 화면, 자격이 확인되는 순간의 반짝임, 실제 화면에 넣을 때 바뀌는 부분: [디자인 후보 문서](docs/디자인_후보.md)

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
<img src="docs/detail.png" width="65%" alt="공고 상세 화면. 왼쪽 호박색 바탕에 자격 확인 필요 표시와 「지원 자격을 확인해 보세요」, 이유, 문의 진행 네 단계(메일 초안 → 승인하고 보내기 → 주최 측 회신 → 다시 판단) 중 메일 초안까지 끝났다는 표시가 있고, 아래에 메일 초안 보기 · 지원서 뼈대 · 캘린더에 넣기 단추가 있다. 오른쪽 원문에서 판단에 쓴 두 문장에 형광펜이 그어져 있다.">
<img src="docs/mail.png" width="33%" alt="주최 측에 지원 자격을 묻는 메일 초안 화면. 보내기 전에 고칠 수 있고 발송과 회신은 시뮬레이션이라는 안내, 문의 진행 네 단계, 고칠 수 있는 제목과 내용, 발송 승인 단추가 있다.">
</p>

- **공고 상세**: 카드를 누르면 공고 원문이 열리고, 판단에 쓴 문장에 형광펜 표시
- **위 공고의 경우**: 재학생 대상인데 활동은 졸업 뒤에 시작 → Glimy가 멋대로 결론 내리지 않고 문의 메일 초안 작성. 보낼지는 사용자가 결정

[glint-8l41.onrender.com](https://glint-8l41.onrender.com)에서 아래 순서로 눌러 보기 (한동안 접속이 없었다면 첫 화면까지 1분쯤 걸림)

- 판단은 실제 Deep Agents(Gemini)가 함. 모델이 판단하는 공고 하나에 10–50초, ‘모두 받기’는 2분쯤
  - 한 사람 하루 모델 요청 40회까지. 넘으면 키워드 규칙이 대신 판단하고 시연 줄에 알림 → [배포 주소의 실제 모델](#배포-주소의-실제-모델)
- 인사 아래 ‘처음이라면 이렇게 둘러보세요’를 따라가면 1–3번을 버튼 하나씩으로 해 볼 수 있음

1. **문의 메일 보내기**: Glimy 활동 기록 칸(휴대폰은 ‘활동 기록’ 탭) 맨 위 연노란색 상자 → 「예비 창업가 실전 프로그램 3기」의 ‘메일 보기’ → 발송 승인
   - 카드의 ‘메일 초안 보기’로도 같은 창이 열림
2. **회신 받기**: 맨 아래 시연 줄의 ‘주최 측 회신 받기’
   - 카드가 반짝이며 ‘지원 자격이 확인됐어요’로 바뀌고 준비 목록이 생김
   - 맨 위 건수도 알림 2건, 자격 확인 필요 1건으로 바로 바뀜
3. **처음부터 다시 보기**: 화면이 비고, 공고를 하나씩 받아 볼 수 있음
4. **프로필 바꾸기**: ‘내 프로필’에서 졸업 예정 시기 변경 → ‘저장하고 추천 업데이트’
   - 마감 전 공고를 새 조건으로 다시 판단
   - 같은 창의 ‘부르는 이름’을 바꾸면 맨 위 인사도 바뀜
5. **공고 넣기**: 맨 위 ‘공고 넣기’(휴대폰은 활동 기록 칸 맨 위)
   - 단톡방에서 받은 공고는 그대로 붙여 넣기
   - PDF 공고문은 같은 창의 ‘PDF 올리기’, 또는 화면에 끌어다 놓기
6. **실제 공고로 보기**: 맨 아래 시연 줄의 ‘실제 공고로 보기’
   - 권인석 님(30건)과 마란신 님(21건)이 모은 실제 공고 51건으로 바뀜
   - 처음 보이는 51건은 키워드 규칙으로 미리 판단해 둔 것. 나이, 거주 지역, 소속 대학, 팀, 선착순, 마감 당일처럼 확인할 조건이 있으면 ‘자격 확인 필요’로 두고 무엇을 확인할지 알려 줌
   - 여기서 프로필을 바꾸면 Deep Agents가 다시 판단 (공고가 많아 한 사람 한도 40회에 금방 닿을 수 있음)
7. **CV로 맞춤 보기**: ‘이번 주 챙길 공고’ 옆 ‘CV로 나와 맞는 공고 보기’ → ‘예시 CV 넣어 보기’ → ‘CV 읽기’
   - 예시 CV는 지어낸 사람의 CV. 연락처 줄이 지워지는 것도 확인 가능
   - 찾은 항목을 골라 프로필에 넣고 ‘저장하고 추천 업데이트’
   - ‘나와 맞는 순’으로 바꾼 뒤 카드 상세의 ‘지원서 뼈대’ 열기 → ‘뼈대 복사’
8. **캘린더에 넣기**: 인사 아래 ‘마감일 캘린더에 모두 넣기’, 또는 카드 상세의 ‘캘린더에 넣기’ → 받은 파일 열기
9. **이건 알려 줬어야 해요**: ‘알림에서 제외한 공고’에서 「가상전자 대학생 서포터즈 7기」 열기 → ‘이건 알려 줬어야 해요’ → 이유 고르고 ‘알림으로 옮기기’
   - 카드가 ‘내가 알림으로 옮겼어요’로 생기고, 상세에 내가 남긴 의견과 ‘알림으로 옮긴 것 되돌리기’

## 공고 하나가 처리되는 과정

<img src="docs/workflow.png" alt="작동 방식. 소식이 도착하면 원문을 저장하고, 중복을 확인하고, 자격을 판단하고, 근거를 확인한다. 이미 본 공고와 지원할 수 없는 공고는 제외된 공고, 애매한 공고는 자격 확인 필요, 지원할 수 있는 공고는 알림이 된다. 주최 측 회신이 오거나 공고가 정정되거나 프로필을 바꾸면 처음부터 다시 판단한다.">

- **AI가 맡는 곳**: 아쿠아색 칸(자격 판단)뿐. 나머지는 정해진 규칙대로 동작 → 이미 본 공고에는 모델을 부르지 않음
- **이름**: 그림은 화면과 같은 이름(알림 · 자격 확인 필요 · 제외된 공고), 코드와 판정기 문서는 NOTIFY · HOLD · SILENT
- **Deep Agents 판정기의 기준**: 확인되지 않은 필수 조건은 충족으로 보지 않음
  - 나이·거주지·소속 대학 요건이 있는데 프로필에 그 값이 없음 → 자격 확인 필요, 무엇을 확인할지 적음
  - 지원할 때부터 팀이 필요함, 선착순 자리가 남았는지 알 수 없음 → 자격 확인 필요
  - 못 가는 기간과 겹침 → 활동 기간 전체가 그 안에 들면 제외, 일부만 겹치면 자격 확인 필요
  - 오늘 마감인데 마감 시각이 원문에 없음 → 이유를 ‘오늘 마감 · 마감 시간 확인 필요’로 시작
  - 바뀐 기준과 실험 결과: [docs/판정기_변경점.md](docs/판정기_변경점.md)
- **근거 확인**
  - 판정기는 판단에 쓴 원문 문장을 함께 냄
  - 서버가 그 문장이 정말 원문에 있는지 확인, 없으면 한 번 더 판단
  - 두 번째도 못 찾으면 결론을 지어내지 않고 ‘확인하지 못했어요’ 표시
- **판정기 두 가지**
  - 키워드 규칙(`glint/judge/stub.py`): 앞뒤 흐름을 먼저 맞추려고 넣은 간단한 규칙. 키 없이 내 컴퓨터에서 돌릴 때의 기본값이고, 배포 주소에서 한도를 다 쓰거나 모델이 답하지 못하면 대신 판단
    - 김범구 님 Deep Agents 판단 기준(12/16)을 정해진 표현으로 옮김: 나이, 거주 지역, 소속 대학, 초·중·고 학생 대상, 팀, 선착순, 마감 당일, 일정 일부 겹침
    - 프로필에 값이 있으면 비교하고, 없으면 짐작하지 않고 물음
    - 장소: 지역 이름이나 주요 시 이름(천안, 수원 등)을 읽어 갈 수 있는 지역 밖이면 제외. ‘부산 등’처럼 여러 곳으로 열려 있거나, ‘추후 공지’처럼 정해지지 않았거나, 건물 이름만 있으면 제외하지 않고 물음(Deep Agents에서는 모델이 판단). 온라인을 고른 사람에게는 비대면·원격·Zoom도 온라인
  - LangChain Deep Agents 판정기(`glint/judge/deep_agent.py`, 김범구): Gemini나 Claude 키를 넣고 `GLINT_JUDGE`로 골라 켬. 배포 주소는 이것으로 동작(12/18부터)
  - 켜는 방법: [docs/판정기_실행_가이드.md](docs/판정기_실행_가이드.md) · 판정기가 하는 일: [docs/판정기_구현_명세.md](docs/판정기_구현_명세.md)
- **처음 보는 공고에서의 성능** (1차 독립 테스트, 12/18, 최정은)
  - 개발 담당자가 보지 않은 테스트 공고 10건을 Deep Agents(`gemini-flash-latest`)로 한 번 돌린 첫 결과
  - 전체 일치 9/10 · 오알림 0/5(제외해야 할 공고를 알림) · 누락 1/5(알리거나 확인을 권해야 할 공고를 제외)
  - 틀린 1건의 유형: 장소가 정해지지 않은 공고를 지역 밖으로 제외. 모델보다 먼저 거르는 키워드 지역 규칙 문제라, 테스트 공고는 열지 않고 유형만 보고 고침(12/18). 9/10은 고치기 전 첫 결과
- **실제 Gemini로 돌린 개발 점검** (김범구, 유료 키)
  - 12/16: 시연 시나리오 8/8, 예제 12/12(오알림 0/8, 누락 0/4), 추가 점검(`followups`) 6/6
  - 실제 공고 30건 30/30(12/17), 추가 21건 20/21(12/18). 틀린 1건(M28)은 기대가 알림인데 자격 확인 필요로 나옴. M28을 고친 뒤 나이 조건이 있는 14건 14/14
  - 12/16 이후 판단 지침을 두 번 고쳐서, 최종 코드로 다시 돌린 결과는 받는 대로 넣음
  - 51건은 판단 지침을 고치는 데 쓴 자료라 처음 보는 공고에서의 성능이 아님
- **배포 주소에서 실제 Deep Agents로 확인** (12/18)
  - 시연 예제 12건 12/12 일치, 회신을 읽고 다시 판단(자격 확인 필요 → 알림), 프로필을 바꿔 8건 다시 판단, 붙여 넣은 공고 판단, ‘판단 과정’ 열기까지 17개 항목 통과, 콘솔 오류 없음
  - 모델이 판단한 공고 하나에 요청 2회, 토큰 약 1만, 10–50초. 시연 예제를 끝까지 따라가는 데 모델 요청 26회
  - 1차 통합 점검의 화면 순서(알림 → 재게시 제외 → 자격 확인 필요와 문의 초안 → 보내지 않기 → 졸업 예정 시기 변경 → 제외 사유)를 한 흐름으로 통과, 모델 요청 14회 → [#3](https://github.com/HenryPark62/glint/issues/3)
- **핵심 실행 기록 5건** (LangSmith 공개 링크, 로그인 없이 열림)
  - 위 화면 순서를 돌릴 때의 기록(12/18 21:12–21:14, 배포 주소, Deep Agents, `gemini-flash-latest`). 화면 ‘판단 과정’의 LangSmith 기록 ID와 같은 ID
  1. [2027 캠퍼스 AI 해커톤 → 알림](https://smith.langchain.com/public/8acddb82-cc9f-495c-b4be-2bfa8f234a06/r)
  2. [예비 창업가 실전 프로그램 3기 → 자격 확인 필요, 문의 초안](https://smith.langchain.com/public/2bb984ed-b9c8-4251-9756-3adeb95203a7/r)
  3. [예비 창업가 실전 프로그램 3기, 졸업 예정 시기를 바꾼 뒤 → 알림](https://smith.langchain.com/public/4fa64d17-c8a3-4794-b723-e648c959914b/r)
  4. [차세대 연구 아이디어 공모전 → 제외 (대학원생만 지원 가능)](https://smith.langchain.com/public/e43a7c41-bf54-499b-8125-e3113c303fff/r)
  5. [구조물 경진대회 → 제외 (건축학 전공자만 지원 가능)](https://smith.langchain.com/public/12fd5f23-95d2-4cf0-aca9-cca738c79be8/r)
  - 추적에는 공고 원문(지어낸 시연 예제), 시연 사용자 프로필, 판단 지침, 모델의 답이 들어 있음

## 서비스 파이프라인

<img src="docs/pipeline.png" alt="서비스 파이프라인. 화면에서 한 행동, 예제 이벤트 재생, 공고 넣기로 붙여 넣은 글, 올린 PDF가 이벤트로 들어온다. 이벤트 접수, 원문 정규화, 같은 활동 찾기, 사전 차단, 자격 판단, 근거 확인을 차례로 거친다. 회신, 프로필 변경, 재시도는 정규화와 중복 확인을 건너 사전 차단으로 간다. 근거가 원문에 없으면 자격 판단을 한 번 더 한다. 바뀐 내용이 없는 공고, 정정 전 글, 제외한 활동, 끈 유형, 지원할 수 없는 공고는 제외된 공고, 애매한 공고는 자격 확인 필요, 지원할 수 있는 공고는 알림이 된다. 결과 확정을 거쳐 화면의 티켓 카드, 제외된 공고, Glimy 활동 기록 칸에 나오고, 화면에서 누른 것은 다시 이벤트가 된다. 모든 단계는 SQLite 장부에 기록한다.">

- 위 그림을 코드 파일 기준으로 펼친 것. 팀의 기술 구현 구조 설계와 기술 구조 조정안의 흐름을 따름
- 흰 상자는 정해진 규칙대로 움직이는 Python 코드, 아쿠아 상자는 AI 판단(Deep Agents)
- **입력**: 어디서 왔든 모두 이벤트 하나로 처리
  - 붙여 넣은 글, 글자가 든 PDF → 화면에서 바로 받음
  - 사진·메일로 받은 공고 → 예제 이벤트(JSON)로 옮겨 시험
  - 형식: `docs/공고_데이터_형식.md`
- **판정기를 끼우는 자리**
  - `glint/judge/`에 `judge(ctx, reader, feedback)`를 가진 판정기를 만들고 `GLINT_JUDGE=모듈:build`로 고르면 바로 끼워짐
  - 판정기는 장부를 읽기 도구(`read_notice`, `get_profile`, `get_history`, `read_faq`, `read_reply`)로만 봄
  - 근거 확인에 실패하면 그 사유를 `feedback`에 담아 한 번 더 부름
- **장부**: 모든 단계를 SQLite 장부(`glint/ledger.py`)에 기록
  - 판정 시도마다 모델, 토큰, run_id, 판정기가 수행한 단계(규칙 검사, 모델 요청, 도구 호출, 답)
  - run_id로 LangSmith 기록과 연결

## 내 컴퓨터에서 실행하기

- 필요한 것: Python 3.11 이상 (API 키는 없어도 됨)

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m glint web
```

- 실행한 컴퓨터의 브라우저에서 `localhost:8000` 열기
- macOS·Linux: `python3.11 -m venv .venv`로 만들고, `.venv\Scripts\python` 대신 `.venv/bin/python` 사용

코드를 고친 뒤 확인하는 명령

```powershell
.venv\Scripts\python -m pytest              # 자동 테스트
.venv\Scripts\python -m glint scenarios     # 시연 시나리오 8개
.venv\Scripts\python -m glint followups     # 문의 초안 내용과 회신·정정 재판단의 다른 갈래 6개 (12번은 회신을 읽어야 해서 키워드 규칙으로는 실패)
.venv\Scripts\python -m glint eval          # 예제 공고의 기대 결과와 비교
.venv\Scripts\python -m glint check-data data\events.sample.jsonl   # 공고 데이터 형식 점검
.venv\Scripts\python -m glint eval --events data\field\events.jsonl --expected data\field\events.expected.jsonl --profile data\field\profile.json   # 실제 공고 30건 (권인석)
.venv\Scripts\python -m glint eval --events data\field\malanxin21.jsonl --expected data\field\malanxin21.expected.jsonl --profile data\field\profile.json   # 실제 공고 21건 (마란신)
```

- 실제 모델(Gemini, Claude)로 판정기 돌리기: [docs/판정기_실행_가이드.md](docs/판정기_실행_가이드.md)
- 화면 색과 로고 기준: [docs/디자인_가이드.md](docs/디자인_가이드.md)
- 다른 공고로 돌려 보기: 환경 변수 `GLINT_EVENTS`, `GLINT_PROFILE`에 파일 경로 지정
- Render에 새로 올리기: New → Blueprint에서 이 저장소 선택 → `render.yaml` 설정대로 배포

### 배포 주소의 실제 모델

- 12/18부터 배포 주소는 **Deep Agents 판정기**(Gemini `gemini-flash-latest`)가 판단
- 설정은 `render.yaml`(Render Blueprint): 판정기 패키지 설치, `GLINT_JUDGE`, `GLINT_MODEL`, 하루 한도
- 키(`GOOGLE_API_KEY`)는 Render 대시보드 → Environment에만 둠. `render.yaml`이나 다른 파일에 적지 않기
  - GitHub 저장소의 Secrets는 GitHub Actions 안에서만 읽힘 → Render 서버에는 전달 안 됨
- **하루 모델 요청 한도** (모델이 판단하는 공고 하나에 보통 2회)
  - 접속자(브라우저) 한 명 40회(`GLINT_VISITOR_REQUESTS`). 시연 예제를 처음부터 끝까지 따라가면 26회쯤
  - 서버 전체 200회(`GLINT_DAILY_REQUESTS`)
  - 넘으면 그 사람 또는 그날 남은 판단은 키워드 규칙이 대신하고 시연 줄에 알림
  - 무료 서버는 쉬었다 깰 때 사용량을 0부터 다시 셈 → 제공사 콘솔의 예산 알림도 함께 걸기
  - 규칙만으로 끝나는 공고(마감, 관심 유형, 일정, 지역)와 이미 본 공고에는 모델을 부르지 않음
- **모델이 답하지 못할 때** (`glint/judge/limit.py`, `glint/pipeline.py`)
  - 요청 한도 초과, 시간 초과, 연결 실패, 서버 오류, 키 문제 → 다시 시도하지 않고 그 공고는 키워드 규칙이 대신 판단
  - 이런 오류 뒤 2분 동안은 모델을 부르지 않음. 시간 초과는 공고 하나에 60초씩 걸려서, 계속 부르면 화면이 몇 분씩 멈춤. 시연 줄에 알림
  - 모델의 답이 형식에 맞지 않는 오류(구조화된 답 없음 등)는 전처럼 한 번 더 시도한 뒤 대신 판단
  - ‘판단 과정’에 모델이 답하지 못한 이유와 ‘키워드 규칙이 대신 판단’ 줄이 남음
  - 답은 했는데 근거를 원문에서 찾지 못한 경우는 대신하지 않고 ‘확인하지 못했어요’ 그대로
  - 명령줄(`glint eval`, `glint scenarios`)은 대신하지 않음 → 성능 숫자에 키워드 규칙이 섞이지 않음
- **첫 화면 장부**
  - 미리 판정해 둔 장부(`data/seed/`)가 아직 없어서 서버가 키워드 규칙으로 채움 → 시연 줄에 「처음 받아 둔 공고는 임시 키워드 규칙이 미리 판단」 표시
  - ‘처음부터 다시 보기’ 뒤 받는 공고, 회신, 프로필 바꾸기, 공고 넣기부터 Deep Agents가 판단
  - 서버가 깰 때마다 모델로 처음부터 판정하면 첫 방문자가 몇 분 기다리고 비용이 들어서 이렇게 함
  - 첫 화면도 Deep Agents로 보이려면 키가 있는 컴퓨터에서 아래 명령 → 나온 `data/seed/sample.db`, `data/seed/field.db`를 올리기. 같은 데이터를 같은 판정기로 판정한 장부만 씀
   ```powershell
   $env:GLINT_MODEL = "gemini:gemini-flash-latest"   # 키는 같은 창에서 $env:GOOGLE_API_KEY 로 직접 넣기
   .venv\Scripts\python -m glint --judge glint.judge.deep_agent:build seed
   ```
- **LangSmith 추적**: 12/18 밤부터 켜져 있음. Render Environment에 `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`
  - 켜져 있으면 ‘판단 과정’의 ID 이름이 ‘LangSmith 기록’. 그 ID로 LangSmith에서 같은 시도를 찾음
  - 꺼져 있으면 ‘실행 ID’로 표시되고 장부에만 남음
  - 켜져 있으면 방문자가 붙여 넣은 공고와 프로필 값도 LangSmith 기록에 남음. CV는 판정기에 보내지 않으므로 남지 않음 → 공고 넣기 창과 내 프로필 창에 한 줄로 안내
  - LangSmith 기록은 팀 계정 안에서만 보임 → 핵심 실행 기록 5건은 공개 링크로 열어 둠(위 ‘핵심 실행 기록 5건’)
- **끄기**: `render.yaml`의 `GLINT_JUDGE` 값을 `stub`으로 바꿔 올리기

## 코드 구성

| 위치 | 하는 일 |
|---|---|
| `web/` | 화면. `phone.html`은 PC에서 휴대폰 틀로 보는 페이지(`/phone`), `cv-sample.txt`는 지어낸 예시 CV |
| `glint/web.py` | 화면에 데이터를 주는 서버. 접속한 사람마다 기록을 따로 둠 |
| `glint/pipeline.py` | 위 그림의 전체 흐름 |
| `glint/ledger.py` | 공고 원문, 판단, 사용자 행동을 쌓는 SQLite 기록 |
| `glint/dedup.py`, `normalize.py` | 중복 확인, 원문에서 날짜와 자격 문장 찾기 |
| `glint/judge/` | 판정기를 끼우는 자리. 환경 변수 `GLINT_JUDGE`로 고름. `stub.py`는 키워드 규칙, `deep_agent.py`는 Deep Agents 판정기, `limit.py`는 하루 모델 요청 한도 |
| `glint/verify.py` | 근거 확인 |
| `glint/pdf.py` | PDF 공고에서 글 꺼내기 |
| `glint/cv.py` | CV 읽기(개인 정보 지우기, 프로필 제안), 공고와 내 경험 짝짓기, 지원서 뼈대. 모델을 부르지 않음 |
| `glint/ics.py` | 마감일과 활동 기간을 캘린더 파일(.ics)로 만들기 |
| `glint/replay.py` | 예제 공고를 시간 순서대로 흘려보내기 |
| `glint/scenarios.py`, `evaluate.py` | 시연 시나리오와 다른 갈래 점검, 기대 결과와 비교, 공고 데이터 점검 |
| `data/` | 시연 예제 공고와 프로필. `data/field/`에는 권인석 님이 모은 실제 공고 30건(`events.jsonl`, 그중 D01–D20은 개발 세트 `dev20.jsonl`로도 따로 있음), 마란신 님이 모은 실제 공고 21건(`malanxin21.jsonl`)과 기대 결과, 김범구 님 실험용 프로필(`profile.age.json`, `profile.ext.json`)과 게시처마다 마감이 다른 공고(`conflict.jsonl`). 화면의 ‘실제 공고’는 두 묶음을 받은 시각 순서로 합친 51건 |
| `docs/` | 팀에서 쓰는 데이터 형식 문서, 판정기 실행 가이드와 구현 명세, 디자인 가이드, 설명서 자료 초안, README 그림 |

## 아직 못 하는 것

- **공고 수집 없음**: 시연 예제 재생, 원문 붙여 넣기, PDF 올리기로만 입력
  - 시연 예제는 지어낸 공고
  - 실제 공고 51건은 원문 전체가 아니라 제목, 기관, 자격 문구, 마감·일정·장소만 옮긴 것
- **Glimy에게 질문 불가**: 공고 넣기 창은 공고 글만 받음
- **메일은 시뮬레이션**: 문의 메일은 실제로 나가지 않고, 주최 측 답장도 미리 준비한 것
- **로그인 없음**
  - 브라우저마다 기록을 따로 둠. 부르는 이름은 브라우저에도 저장
  - 무료 서버가 쉬었다 깨면 기록은 처음 상태로 돌아감
- **푸시 알림 없음**: 앱이 아니라 웹 페이지. 대신 캘린더 파일에 마감 3일 전·하루 전 알림을 넣음. ‘바로 알림 / 묶음 알림’은 보낸다면 어떻게 나눌지 보여 주는 시뮬레이션
- **캘린더 파일은 받은 때의 일정**
  - 나중에 마감이 바뀌면 다시 받아 열어야 함
  - 캘린더 앱에 따라 파일에 넣은 알림 대신 내 기본 알림을 쓸 수 있음
- **같은 공고 묶기는 규칙** (권인석 님 12/17 재현 자료로 고침)
  - 제목이 게시처마다 달라도 주최와 마감일이 같고 제목의 고유한 낱말이 겹치면 한 카드로 묶음. 영어·한글 표기(HAIRSTRO · 헤어스트로)는 소리로 견줌
  - 제목도 마감일도 다르면 확신할 수 없어 따로 두고 ‘비슷한 공고’라고만 알림
  - 붙여 넣은 글과 PDF는 원문의 ‘주최:’ 줄로 주최를 찾음. 그 줄이 없으면 제목이 다른 글은 묶지 못함
  - 게시처마다 마감일이 다르게 적히고 바꿨다는 말(연장, 변경, 정정)이 없으면, 정정으로 보지 않고 더 이른 날짜로 안내(`conflict.jsonl`)
- **지원서 문장은 안 씀**: 지원서 뼈대는 쓸 거리만 짝지어 줌. 모델로 초안 문장을 쓰는 것은 다음 계획
- **CV 읽기는 규칙**
  - CV 형식에 따라 학력이나 경험을 놓칠 수 있음 → 바로 저장하지 않고 제안한 뒤 사용자가 고름
  - ‘내 경험과 맞는 점’은 같은 낱말(주제, 활동 유형)이 나온 곳을 잇는 정도. 경험의 깊이는 보지 않음
- **이미지 읽기(OCR) 없음**: 그림 포스터와 스캔한 PDF는 못 읽음. PDF는 글자가 든 파일만, 앞 20쪽까지
- **성능을 잰 것은 10건뿐**: 처음 보는 공고로 잰 Deep Agents 성능은 1차 독립 테스트 10건(9/10) 하나. 표본이 작음
  - 시연 예제와 실제 공고 51건은 판단 지침과 규칙을 고치는 데 쓴 자료라, 여기서 맞힌 수는 성능이 아님
  - 지역 규칙을 고친 뒤 처음 보는 공고로 다시 재지는 않음
- **최종 코드의 실제 모델 시나리오는 확인 중**: 12/16 코드로는 8/8. 그 뒤 지침과 규칙을 고친 최종 코드로 다시 돌리는 중(김범구) → [#3](https://github.com/HenryPark62/glint/issues/3)
- **키워드 규칙이 판단하는 경우**: 처음 보이는 공고(미리 판정해 둔 장부를 아직 안 올림), 하루 한도를 넘었을 때, 모델이 답하지 못했을 때
  - 키워드 규칙은 정해 둔 표현만 알아봄. 처음 보는 공고에서는 틀릴 수 있음
- **장소는 지역 이름만 읽음**: 시·도와 주요 시 이름(천안, 수원 등)만 지역으로 알아봄. 그 밖의 시·군이나 건물 이름만 있으면 모델에게 넘기고, 키워드 규칙만 쓸 때는 ‘자격 확인 필요’로 남음
- **선착순은 남은 자리를 모름**: 선착순 공고는 지금 접수할 수 있는지 사용자에게 확인하라고 물음
- **실제 모델은 느림**: 모델이 판단하는 공고 하나에 10–50초. ‘모두 받기’는 2분쯤
- **비용은 요청 횟수로만 막음**: 금액 기준 상한은 없음. 하루 한도는 서버 전체 사용량을 서버 디스크, 접속자별 사용량을 메모리에 두므로 무료 서버가 쉬었다 깨면 0부터 다시 셈 → 제공사 콘솔의 예산 알림도 함께 걸어야 함
- **LangSmith 기록은 팀 계정 안에서만 보임**: 심사위원은 공개 링크로 연 기록(핵심 실행 기록 5건)만 볼 수 있음. 추적이 켜져 있어 방문자가 넣은 공고 글과 프로필도 기록에 남음(부르는 이름과 CV 원문은 안 남음)
- **다음 계획**: 지원서 문장 초안, 포스터 읽기, 로그인 등 → [docs/설명서_자료_시스템.md](docs/설명서_자료_시스템.md) 12장

## 글꼴

- [Pretendard](https://github.com/orioncactus/pretendard), [Gasoek One](https://github.com/JAMO-TYPEFACE/Gasoek), [Black Han Sans](https://github.com/zesstype/Black-Han-Sans), [Bagel Fat One](https://github.com/JAMO-TYPEFACE/BagelFat)
- 모두 SIL Open Font License 1.1, 전문은 `web/fonts/`
